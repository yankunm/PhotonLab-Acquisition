import os
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
import json
import tempfile
import time
import unittest
from datetime import date, timedelta
from pathlib import Path
from unittest.mock import patch
from PyQt5 import QtCore, QtWidgets, QtGui
from photonlab import local_config
from photonlab.gui.main_window import MainWindow
from photonlab.gui.controller import ApplicationController
from photonlab.instruments.simulated import simulated_registry


APP = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
APP.setStyle('Fusion')


class GuiTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.config_dir = self.root / 'config'
        self.config_dir.mkdir()
        self.config = self.config_dir / 'acquisition.json'
        self.config.write_text(json.dumps({'data_root': str(self.root / 'data'), 'toptica_address': 'TEST-ONLY'}))
        self.patches = [patch.object(local_config, 'CONFIG_PATH', self.config),
                        patch.object(local_config, 'CONFIG_DIR', self.config_dir)]
        for item in self.patches:
            item.start()
            self.addCleanup(item.stop)
        self.window = MainWindow()
        self.controller = ApplicationController(self.window)
        self.window.controller = self.controller
        self.controller.registry = simulated_registry()
        self.controller.timer.stop()
        self.addCleanup(self.cleanup)

    def cleanup(self):
        self.controller.stop()
        self.controller.abort()
        self.wait(lambda: not self.controller.running, 5)
        for worker in self.controller.workers.values():
            worker.close()
        for timer in (self.controller.timer, self.controller.history_timer, self.window.path_timer,
                      self.window.clock_timer, self.window.preferences):
            timer.stop()
        if hasattr(self.window, 'completion_dialog'):
            self.window.completion_dialog.close()
        self.window.close()
        self.window.deleteLater()
        APP.processEvents()

    def wait(self, condition, timeout=5):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            APP.processEvents()
            if condition():
                return True
            time.sleep(.005)
        return False

    def connect(self, names=('toptica', 'thorlabs')):
        for name in names:
            self.controller.connect_device(name)
        self.assertTrue(self.wait(lambda: not self.controller.pending))
        self.assertTrue(set(names) <= self.controller.connected)

    def destination(self):
        self.window.experiment.setText('SIMULATION')
        self.window.subcategory.setText('explicit-X')
        self.window.measurement.setText('sample')

    def authorize(self):
        self.window.confirmation_snapshot = {n: self.controller.workers[n].call('read_settings')
                                             for n in self.controller.selected_devices()}
        self.window.confirmation_date = date.today()
        self.window.confirmation_folder = self.window.folder.text()
        self.window.supervised.setChecked(True)

    def test_startup_and_modes(self):
        self.assertEqual(self.window.tabs.count(), 2)
        self.assertFalse(self.window.start_button.isEnabled())
        for index in range(self.window.mode.count()):
            self.window.mode.setCurrentIndex(index)
            self.assertFalse(self.window.start_button.isEnabled())

    def test_destination_required(self):
        self.connect()
        self.assertFalse(self.window.start_button.isEnabled())
        self.destination()
        self.assertTrue(self.window.start_button.isEnabled())
        self.window.measurement.clear()
        self.assertFalse(self.window.start_button.isEnabled())

    def test_invalid_paths(self):
        self.destination()
        for value in ['..', '../escape', 'CON', 'x:y', 'x.', 'NUL.txt', 'a\\b']:
            self.window.measurement.setText(value)
            self.assertFalse(self.window.folder.text(), value)
        self.assertFalse((self.root / 'data').exists())

    def test_date_rollover_refresh(self):
        self.destination()
        tomorrow = date.today() + timedelta(days=1)
        with patch('photonlab.gui.main_window.date') as mocked:
            mocked.today.return_value = tomorrow
            self.window.refresh_output_date()
        self.assertIn(tomorrow.isoformat(), self.window.folder.text())

    def test_date_rollover_during_confirmation_rejected(self):
        self.connect()
        self.destination()
        self.authorize()
        self.window.confirmation_date = date.today() - timedelta(days=1)
        self.controller.start()
        self.assertFalse(self.controller.running)
        self.assertFalse((self.root / 'data').exists())

    def test_monitor_without_destination(self):
        self.connect(('thorlabs',))
        self.window.mode.setCurrentText('Monitor Only')
        self.assertTrue(self.window.start_button.isEnabled())
        self.window.confirm_start()
        self.assertTrue(self.wait(lambda: 'µW' in self.window.monitor_readout.text()))
        self.assertFalse((self.root / 'data').exists())
        self.controller.stop()
        self.assertTrue(self.wait(lambda: not self.controller.running))
        self.assertFalse((self.root / 'data').exists())

    def test_all_recording_modes_simulated(self):
        self.connect()
        self.destination()
        self.window.repetitions.setValue(1)
        self.window.settle.setValue(0)
        self.window.duration.setValue(1)
        self.window.snapshot_interval.setValue(.1)
        for mode in ['TOPTICA Wide Scan', 'Combined Wide Scan', 'TOPTICA Signal Display',
                     'Combined Signal Display', 'Thorlabs only']:
            with self.subTest(mode=mode):
                self.window.mode.setCurrentText(mode)
                self.window.measurement.setText(mode.replace(' ', '-'))
                self.authorize()
                self.controller.start()
                self.assertTrue(self.wait(lambda: not self.controller.running and not self.controller.pending, 10))
                records = list(Path(self.window.folder.text()).glob('*_metadata.json'))
                self.assertEqual(len(records), 1)
                self.assertEqual(json.loads(records[0].read_text())['status'], 'complete')
                self.assertIn('Series', self.window.message.text())
                self.window.completion_dialog.close()

    def test_confirmation_cancel_default_no_scan(self):
        self.connect()
        self.destination()
        self.authorize()
        self.window._preflight_ready = True
        captured = []
        self.window.start_requested.connect(lambda: captured.append(True))
        def reject():
            dialog = APP.activeModalWidget()
            defaults = [b for b in dialog.findChildren(QtWidgets.QPushButton) if b.isDefault()]
            self.assertEqual([b.text() for b in defaults], ['Cancel'])
            dialog.reject()
        QtCore.QTimer.singleShot(20, reject)
        self.window.confirm_start()
        self.assertFalse(captured)
        self.assertFalse(self.window.supervised.isChecked())
        self.assertFalse((self.root / 'data').exists())

    def test_pending_communication_blocks_start(self):
        self.connect()
        self.destination()
        self.controller.pending.add('toptica')
        self.controller.update_ready()
        self.assertFalse(self.window.start_button.isEnabled())
        self.controller.start()
        self.assertFalse(self.controller.running)
        self.controller.pending.clear()

    def test_settings_changed_after_confirmation_no_files(self):
        self.connect()
        self.destination()
        self.authorize()
        self.controller.workers['toptica'].device.settings['wide-scan:speed'] = 8
        self.controller.start()
        self.assertTrue(self.wait(lambda: not self.controller.running))
        self.assertFalse((self.root / 'data').exists())
        self.assertIn('failed', self.window.message.text())

    def test_preferences_merge(self):
        self.destination()
        self.window.persist_destination()
        config = json.loads(self.config.read_text())
        self.assertEqual(config['toptica_address'], 'TEST-ONLY')
        self.assertEqual(config['experiment'], 'SIMULATION')
        self.assertEqual(config['subcategory'], 'explicit-X')
        other = MainWindow()
        self.assertEqual(other.experiment.text(), 'SIMULATION')
        other.close()
        other.deleteLater()

    def test_axes_no_duplicate_units_or_prefix(self):
        initial = self.window.spectrum.getAxis('bottom')
        self.assertEqual(initial.labelUnitPrefix, '')
        self.assertEqual(initial.autoSIPrefixScale, 1.)
        for mode in ['TOPTICA Signal Display', 'TOPTICA Wide Scan']:
            self.window.mode.setCurrentText(mode)
        axis = self.window.spectrum.getAxis('bottom')
        axis.setRange(1510, 1630)
        self.assertEqual(axis.labelText, 'Actual wavelength')
        self.assertEqual(axis.labelUnits, 'nm')
        self.assertEqual(axis.labelUnitPrefix, '')
        self.assertFalse(axis.autoSIPrefix)
        self.assertEqual(axis.autoSIPrefixScale, 1.)

    def test_ci_fill_bounds_and_paths(self):
        import numpy as np
        import pyqtgraph as pg
        from photonlab.analysis.convergence import SpectralConvergence
        self.window.show()
        self.window.tabs.setCurrentIndex(1)
        APP.processEvents()
        analysis = SpectralConvergence()
        for value in [1., 1.01, .99, 1., 1.]:
            result = analysis.add([1510., 1510.5, 1511.], [value] * 3)
        self.window.handle_v3_event('statistics', {'result': result, 'history': analysis.history()})
        APP.processEvents()
        plot = self.window.stats_spectrum
        fills = [item for item in plot.getPlotItem().items if isinstance(item, pg.FillBetweenItem)]
        self.assertEqual(len(fills), 1)
        self.assertFalse(fills[0].path().isEmpty())
        self.assertGreater(plot.getViewBox().childrenBounds()[0][0], 1500.)

    def test_wheel_does_not_change_parameters(self):
        box = self.window.repetitions
        previous = box.value()
        event = QtGui.QWheelEvent(QtCore.QPointF(5, 5), QtCore.QPointF(5, 5),
                                 QtCore.QPoint(0, 0), QtCore.QPoint(0, 120),
                                 QtCore.Qt.NoButton, QtCore.Qt.NoModifier,
                                 QtCore.Qt.NoScrollPhase, False)
        box.wheelEvent(event)
        self.assertEqual(box.value(), previous)

    def test_connection_status_persists_while_running(self):
        self.connect()
        self.window.set_running(True)
        self.assertIn('Connected', self.window.connection_summary.text())
        self.assertTrue(self.window.panels['toptica'].isEnabled())
        self.assertFalse(self.window.panels['toptica'].disconnect_button.isEnabled())
        self.window.set_running(False)

    def test_completion_outcomes(self):
        from photonlab.acquisition.progress import SeriesProgress
        self.destination()
        for outcome in ['successful', 'nonconverged', 'gracefully stopped', 'aborted', 'failed']:
            self.window.completion_popup(outcome, SeriesProgress(3).snapshot(), 'N/A')
            self.assertIn(outcome, self.window.completion_dialog.findChild(QtWidgets.QLabel).text())
            self.window.completion_dialog.close()

    def test_async_preflight_acceptance(self):
        self.connect()
        self.destination()
        self.window.repetitions.setValue(1)
        self.window.settle.setValue(0)
        with patch.object(QtWidgets.QDialog, 'exec_', return_value=QtWidgets.QDialog.Accepted):
            self.window.confirm_start()
            self.assertTrue(self.wait(lambda: self.controller.running))
            self.assertTrue(self.wait(lambda: not self.controller.running and not self.controller.pending))
        self.assertEqual(self.window.completed_new, 1)
        self.assertFalse(self.window.supervised.isChecked())

    def test_async_preflight_cancel(self):
        self.connect()
        self.destination()
        with patch.object(QtWidgets.QDialog, 'exec_', return_value=QtWidgets.QDialog.Rejected):
            self.window.confirm_start()
            self.assertTrue(self.wait(lambda: not self.controller.confirming))
        self.assertFalse(self.controller.running)
        self.assertFalse((self.root / 'data').exists())

    def test_preflight_context_changes_rejected(self):
        self.connect()
        self.destination()
        self.window.confirm_start()
        self.window.repetitions.setValue(3)
        self.assertTrue(self.wait(lambda: not self.controller.confirming))
        self.assertFalse(self.controller.running)
        self.assertIn('changed', self.window.message.text())

    def test_historical_loaded_before_next_new_sweep(self):
        self.connect(('toptica',))
        self.window.mode.setCurrentText('TOPTICA Wide Scan')
        self.destination()
        self.window.repetitions.setValue(1)
        self.window.settle.setValue(0)
        self.authorize()
        self.controller.start()
        self.assertTrue(self.wait(lambda: not self.controller.running and not self.controller.pending))
        self.window.completion_dialog.close()
        self.authorize()
        self.controller.start()
        self.assertTrue(self.wait(lambda: self.window.history_count == 1))
        self.assertTrue(self.wait(lambda: not self.controller.running and not self.controller.pending))
        self.assertEqual(self.window.last_statistics[0]['count'], 2)
        self.assertEqual(self.window.history_count, 1)
        self.assertEqual(self.window.completed_new, 1)

    def test_clean_shutdown_closes_workers(self):
        from main import PhotonLabWindow
        self.connect()
        self.controller.history_timer.stop()
        event = QtGui.QCloseEvent()
        PhotonLabWindow.closeEvent(self.window, event)
        self.assertTrue(self.wait(lambda: all(not worker.thread.is_alive() for worker in self.controller.workers.values())))
        self.assertFalse(self.controller.timer.isActive())
        self.assertTrue(all(not worker.thread.is_alive() for worker in self.controller.workers.values()))

    def test_shutdown_blocks_pending_operations(self):
        from main import PhotonLabWindow
        for state in ('running', 'pending', 'confirming'):
            with self.subTest(state=state), patch.object(QtWidgets.QMessageBox, 'warning'):
                previous = getattr(self.controller, state)
                setattr(self.controller, state, {'toptica'} if state == 'pending' else True)
                event = QtGui.QCloseEvent()
                PhotonLabWindow.closeEvent(self.window, event)
                self.assertFalse(event.isAccepted())
                setattr(self.controller, state, previous)
