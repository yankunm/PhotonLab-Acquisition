"""Timed GUI/worker monitoring soak plus repeated finalized simulated scans."""
import os
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
import argparse
import ctypes
import gc
import json
import tempfile
import threading
import time
from pathlib import Path
from unittest.mock import patch
from PyQt5 import QtWidgets, QtGui
from PyQt5.QtTest import QTest
from photonlab import local_config
from photonlab.gui.main_window import MainWindow
from photonlab.gui.controller import ApplicationController
from photonlab.instruments.simulated import simulated_registry
from tests.benchmark_workloads import rss_mib


def handles():
    count = ctypes.c_ulong()
    return count.value if not ctypes.windll.kernel32.GetProcessHandleCount(ctypes.c_void_p(-1), ctypes.byref(count)) else count.value


def run(output, seconds):
    output.mkdir(parents=True, exist_ok=True)
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    QtGui.QFontDatabase.addApplicationFont('C:/Windows/Fonts/segoeui.ttf')
    before_threads = threading.active_count()
    with tempfile.TemporaryDirectory(prefix='photonlab-soak-') as temporary:
        root = Path(temporary)
        local_config.CONFIG_DIR, local_config.CONFIG_PATH = root, root / 'config.json'
        local_config.CONFIG_PATH.write_text(json.dumps({'data_root': str(root / 'synthetic-data')}))
        window = MainWindow()
        controller = ApplicationController(window)
        window.controller = controller
        controller.registry = simulated_registry()
        controller.timer.stop()
        def wait(predicate, timeout=10):
            deadline = time.monotonic() + timeout
            while time.monotonic() < deadline:
                QTest.qWait(5)
                if predicate():
                    return
            raise TimeoutError('Simulation did not reach expected state')
        for name in ('toptica', 'thorlabs'):
            controller.connect_device(name)
        wait(lambda: not controller.pending)
        window.mode.setCurrentText('Monitor Only')
        window.show()
        window.confirm_start()
        controller.monitor_period = .02  # stress the software above the normal GUI minimum refresh rate
        start, measurements = time.monotonic(), []
        last = start - 5
        while time.monotonic() - start < seconds:
            QTest.qWait(5)
            now = time.monotonic()
            if now - last >= 5:
                measurements.append(dict(elapsed_s=now - start, rss_mib=rss_mib(), handles=handles(),
                    python_threads=threading.active_count(), scope_curves=len(window.spectrum.listDataItems()),
                    power_buffer=len(window.power_times), pending_live_events=len(window.bridge._live)))
                last = now
        controller.stop()
        wait(lambda: not controller.running and not controller.pending)
        assert not (root / 'synthetic-data').exists(), 'Monitor Only created an experimental directory'
        commands = [call for worker in controller.workers.values() for call in worker.device.calls]
        assert not any(isinstance(call, tuple) or call in ('start_scan', 'stop_scan') for call in commands)
        assert max(item['scope_curves'] for item in measurements) <= 2
        assert max(item['pending_live_events'] for item in measurements) <= 5
        window.mode.setCurrentText('Combined Wide Scan')
        window.experiment.setText('SIMULATION')
        window.subcategory.setText('SOAK-ONLY')
        window.measurement.setText('Twenty finalized scans')
        window.repetitions.setValue(20)
        window.settle.setValue(0)
        start_scans = time.monotonic()
        with patch.object(QtWidgets.QDialog, 'exec_', return_value=QtWidgets.QDialog.Accepted):
            window.confirm_start()
            wait(lambda: controller.running)
            wait(lambda: not controller.running and not controller.pending, timeout=40)
        records = [json.loads(path.read_text()) for path in (root / 'synthetic-data').glob('**/*_metadata.json')]
        assert len(records) == 20 and all(record['status'] == 'complete' for record in records)
        scan_time = time.monotonic() - start_scans
        for worker in controller.workers.values():
            assert worker.close()
        for timer in (controller.timer, controller.history_timer, window.path_timer, window.clock_timer, window.preferences):
            timer.stop()
        if getattr(window, 'completion_dialog', None):
            window.completion_dialog.close()
        window.close()
        window.deleteLater()
        QTest.qWait(50)
        gc.collect()
        after_threads = threading.active_count()
        assert after_threads == before_threads, (before_threads, after_threads)
        result = dict(monitor_seconds=seconds, monitoring_period_s=.02, samples=measurements,
            monitor_calls=len(commands), no_monitor_writes_scans_or_experimental_files=True,
            finalized_combined_scans=20, scan_series_seconds=scan_time,
            python_threads_before=before_threads, python_threads_after=after_threads,
            final_handles=handles(), note='Finite synthetic soak, not a proof against all long-term leaks or real-device faults. RSS includes Qt caches and simulation command logging. All data used temporary directories.')
        (output / 'SOAK.json').write_text(json.dumps(result, indent=2), encoding='utf-8')
        lines = ['# Simulated endurance test', '', f'Monitoring: {seconds:g} seconds at a requested 20 ms software interval, with both simulated instruments.',
                 f"Recorded {len(commands)} simulated read/diagnostic calls. No scan, setting write, zeroing or experimental directory/file was created by Monitor Only.",
                 f'Twenty combined simulated scans finalized successfully in {scan_time:.2f} s.',
                 f'Python threads: {before_threads} before → {after_threads} after all workers closed.', '',
                 '| Elapsed s | RSS MiB | Process handles | Scope curves | Pending live events |', '|---:|---:|---:|---:|---:|']
        lines += [f"| {item['elapsed_s']:.1f} | {item['rss_mib']:.1f} | {item['handles']} | {item['scope_curves']} | {item['pending_live_events']} |" for item in measurements]
        lines += ['', result['note']]
        (output / 'SOAK.md').write_text('\n'.join(lines) + '\n', encoding='utf-8')
        print(json.dumps({key: value for key, value in result.items() if key != 'samples'}))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('output', type=Path)
    parser.add_argument('--seconds', type=float, default=60.)
    arguments = parser.parse_args()
    run(arguments.output, arguments.seconds)
