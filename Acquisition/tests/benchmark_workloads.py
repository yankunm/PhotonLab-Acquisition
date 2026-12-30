"""Reproducible software benchmarks; synthetic spectra and no hardware factories."""
import os
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
import argparse
import ctypes
import gc
import importlib.util
import json
import platform
import tempfile
import threading
import time
import tracemalloc
from pathlib import Path
import numpy as np
from PyQt5 import QtCore, QtGui, QtWidgets
from PyQt5.QtTest import QTest
from photonlab.analysis.convergence import SpectralConvergence
from photonlab.gui.main_window import MainWindow
from photonlab import local_config


def rss_mib():
    class Counters(ctypes.Structure):
        _fields_ = [('cb', ctypes.c_ulong), ('faults', ctypes.c_ulong)] + [
            (name, ctypes.c_size_t) for name in ('peak', 'working', 'paged_peak', 'paged',
                                               'nonpaged_peak', 'nonpaged', 'pagefile', 'pagefile_peak', 'private')]
    counters = Counters()
    counters.cb = ctypes.sizeof(counters)
    ok = ctypes.windll.psapi.GetProcessMemoryInfo(ctypes.c_void_p(-1), ctypes.byref(counters), counters.cb)
    return counters.working / 2 ** 20 if ok else None


def run(output, baseline=None):
    output.mkdir(parents=True, exist_ok=True)
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    QtGui.QFontDatabase.addApplicationFont('C:/Windows/Fonts/segoeui.ttf')
    with tempfile.TemporaryDirectory() as temporary:
        local_config.CONFIG_DIR, local_config.CONFIG_PATH = Path(temporary), Path(temporary) / 'config.json'
        window = MainWindow()
        window.resize(1450, 950)
        window.show()
        window.tabs.setCurrentIndex(1)
        QTest.qWait(50)
        rng = np.random.default_rng(123)
        x = np.linspace(1510., 1630., 120000)
        base = .5 + .03 * np.sin(np.linspace(0, 2000 * np.pi, len(x)))
        base[59999] += 2.  # one-sample high-Q feature
        base[:1000] *= 1e-9
        sweeps = [(x, base + rng.normal(0, .0001, len(x))) for _ in range(100)]
        rows = []
        for count in (1, 5, 10, 20, 50, 100):
            gc.collect()
            gaps, tick = [], [time.perf_counter()]
            timer = QtCore.QTimer()
            def heartbeat():
                now = time.perf_counter()
                gaps.append(now - tick[0])
                tick[0] = now
            timer.timeout.connect(heartbeat)
            timer.start(10)
            result_holder = {}
            def calculate():
                tracemalloc.start()
                start = time.perf_counter()
                analysis = SpectralConvergence()
                result = analysis.extend(sweeps[:count])
                history = analysis.history()
                result_holder.update(result=result, history=history,
                    analysis_s=time.perf_counter() - start, traced_peak_mib=tracemalloc.get_traced_memory()[1] / 2 ** 20)
                tracemalloc.stop()
            thread = threading.Thread(target=calculate)
            thread.start()
            while thread.is_alive():
                QTest.qWait(5)
            thread.join()
            analysis_gaps = list(gaps)
            gaps.clear()
            tick[0] = time.perf_counter()
            start = time.perf_counter()
            window.handle_v3_event('statistics', result_holder)
            while getattr(window, 'rendering_statistics', False):
                QTest.qWait(5)
            QTest.qWait(50)
            render = time.perf_counter() - start
            timer.stop()
            result = result_holder['result']
            assert len(result['wavelength']) == 120000
            assert result['mean'][59999] > 2.
            rows.append(dict(sweeps=count, native_samples=120000, analysis_s=result_holder['analysis_s'],
                analysis_traced_peak_mib_excluding_input=result_holder['traced_peak_mib'],
                gui_render_and_paint_s=render, gui_heartbeat_max_gap_during_analysis_s=max(analysis_gaps, default=0.),
                gui_heartbeat_max_gap_during_render_s=max(gaps, default=0.), rss_mib=rss_mib(),
                plot_items=len(window.stats_spectrum.getPlotItem().items), high_q_peak_preserved=True))
            print(json.dumps(rows[-1]), flush=True)
            result_holder.clear()
            window.last_statistics = None
            window.stats_spectrum.clear()
            gc.collect()
        previous_report = output / "PERFORMANCE.json"
        baseline_rows = json.loads(previous_report.read_text(encoding="utf-8" )).get("v03_sequential_baseline", []) if previous_report.exists() and not baseline else []
        if baseline:
            spec = importlib.util.spec_from_file_location('baseline_convergence', baseline)
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            for count in (1, 5, 10, 20, 50, 100):
                start = time.perf_counter()
                analysis = module.SpectralConvergence()
                for native in sweeps[:count]:
                    analysis.add(*native)
                analysis.history()
                baseline_rows.append(dict(sweeps=count, sequential_add_and_final_history_s=time.perf_counter() - start))
                del analysis
                gc.collect()
        data = dict(python=platform.python_version(), numpy=np.__version__, platform=platform.system(),
                    note='One run on this computer, not a hardware/latency guarantee. Traced memory excludes pre-generated inputs; RSS includes interpreter, Qt and retained allocator pages. Rendering shows up to 100 native extrema envelopes; statistics use full common measured grid.',
                    workloads=rows, v03_sequential_baseline=baseline_rows)
        (output / 'PERFORMANCE.json').write_text(json.dumps(data, indent=2), encoding='utf-8')
        lines = ['# v0.4 performance benchmark', '', data['note'], '',
                 '| Sweeps × 120k | Analysis + history (s) | Traced peak MiB | GUI render + paint (s) | Max GUI gap during analysis (s) | RSS MiB |',
                 '|---:|---:|---:|---:|---:|---:|']
        lines += [f"| {r['sweeps']} | {r['analysis_s']:.3f} | {r['analysis_traced_peak_mib_excluding_input']:.1f} | {r['gui_render_and_paint_s']:.3f} | {r['gui_heartbeat_max_gap_during_analysis_s']:.3f} | {r['rss_mib']:.1f} |" for r in rows]
        lines += ['', 'All native 120,000-point grids and one-sample resonance peaks were retained. No smoothing or statistical downsampling was applied. Display-only envelopes preserve extrema at their actual wavelengths, including partial tail bins; zoom recomputes from native data.', '',
                  'Measured foreground rendering can briefly block input; numerical analysis runs in a background thread. See JSON for render heartbeat gaps and baseline timings. These are measured limits, not a claim of zero latency.']
        if baseline_rows:
            lines += ['', '## Previous implementation baseline', '', 'Sequential addition plus final coverage history, without Qt rendering or tracing:']
            lines += [f"- {r['sweeps']} sweeps: {r['sequential_add_and_final_history_s']:.3f} s" for r in baseline_rows]
            lines += ['', 'Baseline sequential timings and new batch timings reflect their respective historical-loading APIs; they are not identical microbenchmarks.']
        (output / 'PERFORMANCE.md').write_text('\n'.join(lines) + '\n', encoding='utf-8')
        for timer in (window.path_timer, window.clock_timer, window.preferences):
            timer.stop()
        window.close()
        window.deleteLater()
        QTest.qWait(10)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('output', type=Path)
    parser.add_argument('--baseline', type=Path)
    arguments = parser.parse_args()
    run(arguments.output, arguments.baseline)
