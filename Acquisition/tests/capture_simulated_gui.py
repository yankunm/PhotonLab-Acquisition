"""Render synthetic screenshots; does not instantiate physical instruments."""
import os
os.environ['QT_QPA_PLATFORM'] = 'offscreen'
import ast
import sys
import tempfile
from pathlib import Path
import numpy as np
from PyQt5 import QtCore, QtWidgets
from PyQt5.QtGui import QFontDatabase, QFont
from PyQt5.QtTest import QTest
import pyqtgraph as pg
from photonlab import local_config
from photonlab.gui.main_window import MainWindow
from photonlab.instruments.simulated import SimulatedInstrument
from photonlab.analysis.convergence import SpectralConvergence
from photonlab.acquisition.progress import SeriesProgress


def capture(destination):
    destination.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as root:
        local_config.CONFIG_DIR = Path(root)
        local_config.CONFIG_PATH = Path(root) / 'acquisition.json'
        QtWidgets.QApplication.setAttribute(QtCore.Qt.AA_EnableHighDpiScaling, True)
        QtWidgets.QApplication.setAttribute(QtCore.Qt.AA_UseHighDpiPixmaps, True)
        app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        for filename in ('segoeui.ttf', 'segoeuib.ttf', 'segoeuil.ttf'):
            font_path = Path(os.environ.get('WINDIR', 'C:/Windows')) / 'Fonts' / filename
            if font_path.exists():
                QFontDatabase.addApplicationFont(str(font_path))
        app.setFont(QFont('Segoe UI', 9))
        app.setStyle('Fusion')
        tree = ast.parse((Path(__file__).parents[1] / 'main.py').read_text(encoding='utf-8-sig'))
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and isinstance(node.value, str) and 'QWidget {' in node.value:
                app.setStyleSheet(node.value)
                break
        window = MainWindow()
        requested = os.environ.get('PHOTONLAB_SCREENSHOT_SIZE', '1500x1060').split('x')
        window.resize(int(requested[0]), int(requested[1]))
        window.setWindowTitle('PhotonLab Acquisition v0.5-dev — SIMULATION / SYNTHETIC DATA — hardware validation required')
        window.data_root = Path('D:/PhotonLab-Demo')
        window.experiment.setText('Synthetic demonstration')
        window.subcategory.setText('Explicit X classification')
        window.measurement.setText('Demonstration only')
        for name, panel in window.panels.items():
            panel.set_connected(True)
            panel.update_settings(SimulatedInstrument(name).read_settings())
        window.connection_summary.setText('TOPTICA: Connected (SIMULATED) | THORLABS: Connected (SIMULATED)')
        window.message.setText('SIMULATION — synthetic data only; no hardware operation or validation')
        rng = np.random.default_rng(42)
        x = np.linspace(1510, 1511, 201)
        mean = .35 + .3 * np.exp(-((x - 1510.52) / .12) ** 2)
        analysis = SpectralConvergence()
        for i in range(8):
            y = mean + rng.normal(0, .004, len(x)) + .001 * np.sin((x - 1510) * 40 + i)
            result = analysis.add(x, y)
            window.spectrum.plot(x, y, pen=pg.mkPen(100, 160, 230, 90))
        window.spectrum.plot(result['wavelength'], result['mean'], pen=pg.mkPen('#50c878', width=3))
        t = np.linspace(0, 55, 500)
        window.power_curve.setData(t, .00025 + .00001 * np.sin(t / 4) + rng.normal(0, .000001, len(t)))
        window.spectrum.enableAutoRange()
        window.power_plot.enableAutoRange()
        window.handle_v3_event('history', {'count': 3, 'excluded': [
            {'path': 'legacy_metadata.json', 'reason': 'missing/ambiguous provenance or incompatible settings'},
            {'path': 'duplicate_metadata.json', 'reason': 'duplicate native content'}]})
        window.handle_v3_event('statistics', {'result': result, 'history': analysis.history()})
        window.series_progress = SeriesProgress(10, 8, clock=lambda: 55.)
        window.series_progress.started = 0.
        window.series_progress.last = 48.
        window.series_progress.cycles = [8., 10., 9., 11., 10.]
        window.series_progress.completed = 5
        window.progress.setValue(65)
        window.progress.setFormat('Current sweep: %p% — SIMULATED')
        window.update_counts()
        window.update_timing()
        window.set_running(True)
        window.show()
        QTest.qWait(200)
        window.spectrum.autoRange()
        window.power_plot.autoRange()
        QTest.qWait(100)
        window.grab().save(str(destination / 'acquisition-simulated.png'))
        window.tabs.setCurrentIndex(1)
        QTest.qWait(200)
        for plot in (window.stats_spectrum, window.relative_plot, window.coverage_plot):
            plot.autoRange()
        QTest.qWait(100)
        window.grab().save(str(destination / 'convergence-simulated.png'))
        window.tabs.setCurrentIndex(0)
        window.set_running(False)
        window.confirmation_snapshot = {'toptica': SimulatedInstrument('toptica').read_settings()}
        window.confirmation_date = __import__('datetime').date.today()
        window.confirmation_folder = window.folder.text()
        window._preflight_ready = True
        def snapshot_dialog():
            dialog = app.activeModalWidget()
            if dialog is not None:
                dialog.grab().save(str(destination / 'start-confirmation-simulated.png'))
                dialog.reject()
        QtCore.QTimer.singleShot(100, snapshot_dialog)
        window.confirm_start()
        window.completion_popup('nonconverged (SIMULATION)', dict(window.series_progress.snapshot(), requested=5), f"{result['coverage']:.2%}")
        QTest.qWait(100)
        window.completion_dialog.grab().save(str(destination / 'completion-simulated.png'))
        window.completion_dialog.close()
        window.series_progress = None
        window.mode.setCurrentText('Monitor Only')
        for name in ('toptica', 'thorlabs'):
            device = SimulatedInstrument(name)
            window.handle_v3_event('monitor_sample', {'instrument': name, 'data': device.read()})
        window.handle_v3_event('monitor_scope', {'trace': SimulatedInstrument('toptica').read_signal_display()})
        from types import SimpleNamespace
        from threading import Event
        window.controller = SimpleNamespace(running=True, connected={'toptica', 'thorlabs'}, monitor_paused=Event())
        window.set_running(True)
        window.update_monitor_freshness()
        window.message.setText('SIMULATION — Monitor Only performs reads; no experimental files are saved')
        QTest.qWait(100)
        window.grab().save(str(destination / 'monitor-simulated.png'))
        from photonlab.gui.settings_dialog import SettingsDialog
        editor = SettingsDialog(SimulatedInstrument('toptica').settings_capabilities(), window)
        editor.setWindowTitle('SIMULATION — proposed instrument settings; no writes')
        selected, edit, _ = editor.fields['ctl:wavelength-set']
        selected.setChecked(True)
        edit.setValue(1510.5)
        editor.show()
        QTest.qWait(100)
        editor.grab().save(str(destination / 'instrument-settings-simulated.png'))
        editor.reject()
        import json
        (destination / 'layout-metrics.json').write_text(json.dumps(dict(requested_size=requested, actual_size=[window.width(), window.height()], device_pixel_ratio=window.devicePixelRatioF(), top_scroll_height=window.top_scroll.height()), indent=2))
        window.mode.setCurrentText('Combined Wide Scan')
        # Emulate the chosen available desktop geometry in this offscreen renderer.
        class PreviewScreen:
            def availableGeometry(self): return QtCore.QRect(0, 0, int(requested[0]), int(requested[1]))
        window.advanced_dialog.screen = lambda: PreviewScreen()
        window.advanced_dialog.open_review()
        QTest.qWait(100)
        window.advanced_dialog.grab().save(str(destination / 'advanced-settings-overlay-simulated.png'))
        window.advanced_dialog.reject()
        for name, panel in window.panels.items():
            panel.screen = lambda: PreviewScreen()
            panel.toggle_details(True)
            QTest.qWait(100)
            panel.settings_window.grab().save(str(destination / (name + '-actual-settings-overlay-simulated.png')))
            panel.settings_window.reject()
        window.close()
        print('Saved simulated GUI views and three floating settings overlays')


if __name__ == '__main__':
    capture(Path(sys.argv[1]).resolve())
