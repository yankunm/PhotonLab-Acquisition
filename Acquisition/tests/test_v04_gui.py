import sys
import time
import unittest
from unittest.mock import patch
from PyQt5 import QtCore, QtWidgets
import tests.test_gui as harness_module
from photonlab.gui.settings_dialog import SettingsDialog
from photonlab.gui.bridge import EventBridge


class RefinedGuiTests(unittest.TestCase):
    def setUp(self):
        self.harness = harness_module.GuiTests(methodName='runTest')
        self.harness.setUp()
        self.addCleanup(self.harness.doCleanups)
        for name in ('window', 'controller', 'root', 'config', 'wait', 'connect', 'destination', 'authorize'):
            setattr(self, name, getattr(self.harness, name))
        self.gui_errors = []
        old_hook = sys.excepthook
        sys.excepthook = lambda kind, value, tb: self.gui_errors.append(f'{kind.__name__}: {value}')
        self.addCleanup(lambda: setattr(sys, 'excepthook', old_hook))
        self.addCleanup(lambda: self.assertEqual(self.gui_errors, [], 'Unhandled Qt callback exception'))

    def test_edit_cancel_and_deliberate_apply(self):
        self.connect(('thorlabs',))
        device = self.controller.workers['thorlabs'].device
        with patch.object(SettingsDialog, 'exec_', return_value=QtWidgets.QDialog.Rejected):
            self.controller.edit_device('thorlabs')
            self.assertTrue(self.wait(lambda: not self.controller.editing))
        self.assertFalse(any(isinstance(call, tuple) for call in device.calls))
        with patch.object(SettingsDialog, 'exec_', return_value=QtWidgets.QDialog.Accepted), patch.object(SettingsDialog, 'proposed', return_value={'averaging_count': 7}):
            self.controller.edit_device('thorlabs')
            self.assertTrue(self.wait(lambda: not self.controller.editing and not self.controller.pending))
        self.assertEqual(device.settings['averaging_count'], 7)
        self.assertIn('verified', self.window.message.text())

    def test_editor_blocked_while_acquiring_or_pending(self):
        self.connect(('thorlabs',))
        for field in ('running', 'confirming', 'editing'):
            setattr(self.controller, field, True)
            self.controller.edit_device('thorlabs')
            self.assertNotIn('thorlabs', self.controller.pending)
            setattr(self.controller, field, False)

    def test_monitor_pause_staleness_and_live_interval(self):
        self.connect(('thorlabs',))
        self.window.mode.setCurrentText('Monitor Only')
        self.window.confirm_start()
        self.assertTrue(self.wait(lambda: 'thorlabs' in self.window.monitor_last_seen))
        self.controller.toggle_monitor_pause()
        self.assertTrue(self.controller.monitor_paused.is_set())
        self.assertIn('Paused', self.window.monitor_quality.text())
        self.assertTrue(self.window.monitor_interval.isEnabled())
        self.window.monitor_interval.setValue(.2)
        self.assertEqual(self.controller.monitor_period, .2)
        self.controller.toggle_monitor_pause()
        self.assertFalse(self.controller.monitor_paused.is_set())
        self.window.monitor_last_seen['thorlabs'] = time.monotonic() - 50
        self.window.update_monitor_freshness()
        self.assertIn('STALE', self.window.monitor_quality.text())
        self.controller.stop()
        self.assertTrue(self.wait(lambda: not self.controller.running and not self.controller.pending))
        self.assertFalse((self.root / 'data').exists())

    def test_live_scope_plot_object_count_is_bounded(self):
        from photonlab.instruments.simulated import SimulatedInstrument
        self.window.mode.setCurrentText('Monitor Only')
        trace = SimulatedInstrument('toptica').read_signal_display()
        for _ in range(500):
            self.window.handle_v3_event('monitor_scope', {'trace': trace})
        self.assertEqual(len(self.window.spectrum.listDataItems()), 1)

    def test_live_event_backlog_coalesces_and_finalization_is_not_dropped(self):
        bridge = EventBridge()
        received = []
        bridge.event_received.connect(lambda name, value: received.append((name, value)))
        for i in range(10000):
            bridge.publish('sample', {'instrument': 'test', 'data': i})
        self.assertEqual(len(bridge._live), 1)
        bridge.publish('sweep_finished', {'status': 'complete'})
        harness_module.APP.processEvents()
        self.assertEqual(len([r for r in received if r[0] == 'sample']), 1)
        self.assertIn(('sweep_finished', {'status': 'complete'}), received)

    def test_rapid_start_does_not_duplicate_series(self):
        self.connect(('toptica',))
        self.window.mode.setCurrentText('TOPTICA Wide Scan')
        self.destination()
        self.window.settle.setValue(0)
        self.window.repetitions.setValue(1)
        self.authorize()
        for _ in range(20):
            self.controller.start()
        self.assertTrue(self.wait(lambda: not self.controller.running and not self.controller.pending))
        self.assertEqual(len(list((self.root / 'data').glob('**/*_metadata.json'))), 1)

    def test_invalid_configuration_is_not_overwritten(self):
        from photonlab import local_config
        self.config.write_text('not JSON')
        before = self.config.read_bytes()
        with self.assertRaises(ValueError):
            local_config.save_preferences({'experiment': 'do not apply'})
        self.assertEqual(self.config.read_bytes(), before)

    def test_graph_export_is_disabled_in_monitor(self):
        self.window.mode.setCurrentText('Monitor Only')
        with patch.object(QtWidgets.QFileDialog, 'getSaveFileName', side_effect=AssertionError('Monitor attempted to save')):
            self.window.export_graph(self.window.spectrum)
        self.assertIn('never saves', self.window.message.text())

    def test_graph_export_writes_selected_png(self):
        from PyQt5.QtGui import QImage
        output = self.root / 'graph.png'
        self.window.spectrum.plot([1510., 1511., 1512.], [1., 2., 1.])
        with patch.object(QtWidgets.QFileDialog, 'getSaveFileName', return_value=(str(output), 'PNG')):
            self.window.export_graph(self.window.spectrum)
        self.assertTrue(output.is_file())
        image = QImage(str(output))
        self.assertFalse(image.isNull())
        self.assertEqual(image.width(), 1800)

    def test_keyboard_tab_navigation_and_connected_ready_status(self):
        from PyQt5.QtTest import QTest
        self.connect()
        self.assertEqual(self.window.message.text(), 'Ready')
        self.window.show()
        harness_module.APP.setActiveWindow(self.window)
        harness_module.APP.processEvents()
        self.window.experiment.setFocus()
        QTest.keyClick(self.window.experiment, QtCore.Qt.Key_Tab)
        self.assertIs(harness_module.APP.focusWidget(), self.window.subcategory)

    def test_small_screen_size_remains_requested_and_actions_reachable(self):
        self.window.resize(1024, 768)
        self.window.show()
        harness_module.APP.processEvents()
        self.assertEqual((self.window.width(), self.window.height()), (1024, 768))
        self.assertTrue(self.window.start_button.isVisible())
        self.assertTrue(self.window.abort_button.isVisible())
        self.window.tabs.setCurrentIndex(1)
        harness_module.APP.processEvents()
        self.assertEqual((self.window.width(), self.window.height()), (1024, 768))

    def test_cancellation_during_initialization_does_not_create_data(self):
        import threading
        self.connect(('toptica',))
        self.window.mode.setCurrentText('TOPTICA Wide Scan')
        self.destination()
        self.authorize()
        device = self.controller.workers['toptica'].device
        original = device.read_settings
        gate = threading.Event()
        device.read_settings = lambda: (gate.wait(2), original())[1]
        self.controller.start()
        self.controller.stop()
        gate.set()
        self.assertTrue(self.wait(lambda: not self.controller.running and not self.controller.pending))
        self.assertNotIn('start_scan', device.calls)
        self.assertFalse((self.root / 'data').exists())

    def test_shutdown_waits_without_blocking_gui_for_active_read(self):
        import threading
        from main import PhotonLabWindow
        from photonlab.gui.controller import ApplicationController
        from photonlab.instruments.simulated import simulated_registry
        other = PhotonLabWindow()
        controller = ApplicationController(other)
        other.controller = controller
        controller.registry = simulated_registry()
        controller.timer.stop()
        controller.connect_device('thorlabs')
        self.assertTrue(self.wait(lambda: not controller.pending))
        gate, entered = threading.Event(), threading.Event()
        device = controller.workers['thorlabs'].device
        def read():
            entered.set()
            gate.wait(2)
            return {}
        device.read = read
        controller.workers['thorlabs'].submit('read')
        self.assertTrue(entered.wait(1))
        other.show()
        start = time.monotonic()
        other.close()
        self.assertLess(time.monotonic() - start, .15)
        self.assertTrue(other.isVisible())
        gate.set()
        self.assertTrue(self.wait(lambda: not other.isVisible()))
        self.assertTrue(all(not worker.thread.is_alive() for worker in controller.workers.values()))
        other.deleteLater()
