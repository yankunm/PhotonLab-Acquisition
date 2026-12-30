import time
from pathlib import Path
from photonlab.local_config import get_config
from threading import Thread, Event

from PyQt5 import QtCore

from photonlab.instruments.registry import default_registry
from photonlab.acquisition.worker import InstrumentWorker
from photonlab.acquisition.coordinator import AcquisitionCoordinator
from photonlab.acquisition.recorder import ContinuousRecorder
from photonlab.acquisition.signal_display import SignalDisplayRecorder
from photonlab.storage.dataset import DatasetStore
from photonlab.analysis.convergence import SpectralConvergence
from photonlab.storage.history import compatibility, discover, spectrum, stable_settings, file_hash
from photonlab.acquisition.monitor import monitor
from photonlab.acquisition.progress import SeriesProgress
from datetime import date
import json


class ApplicationController(QtCore.QObject):

    completed = QtCore.pyqtSignal(str, str, object)

    def __init__(self, window):
        super().__init__()

        self.window = window
        self.registry = default_registry()
        self.workers = {}
        self.connected = set()
        self.pending = set()
        self.confirming = False
        self.history_key = None
        self.shutting_down = False
        self.history_frozen = False

        self.running = False
        self.coordinator = None
        self.stop_event = Event()
        self.abort_event = Event()

        window.connect_requested.connect(self.connect_device)
        window.disconnect_requested.connect(self.disconnect_device)
        window.refresh_requested.connect(self.refresh_device)
        window.start_requested.connect(self.start)
        window.stop_requested.connect(self.stop)
        window.abort_requested.connect(self.abort)
        window.preflight_requested.connect(self.preflight)

        window.mode.currentIndexChanged.connect(self.update_ready)
        window.folder.textChanged.connect(self.destination_changed)
        self.history_timer = QtCore.QTimer(self)
        self.history_timer.setSingleShot(True)
        self.history_timer.timeout.connect(self.refresh_history)
        for widget in (window.relative_threshold, window.absolute_threshold, window.coverage_threshold,
                       window.minimum_sweeps, window.roi_low, window.roi_high):
            widget.valueChanged.connect(self.destination_changed)
        window.roi_enabled.toggled.connect(self.destination_changed)
        window.mode.currentIndexChanged.connect(self.destination_changed)

        self.completed.connect(self.handle_completed)

        self.timer = QtCore.QTimer(self)
        self.timer.timeout.connect(self.refresh_all)
        self.timer.start(1500)

        self.update_ready()

    def background(self, action, name, function):

        def task():
            try:
                result = function()
                if not self.shutting_down:
                    self.completed.emit(action, name, result)
            except Exception as exc:
                if not self.shutting_down:
                    self.completed.emit(action + '_error', name, str(exc))

        Thread(target=task, daemon=True).start()

    def connect_device(self, name):
        if self.running or self.confirming or name in self.pending:
            return

        if name not in self.workers:
            self.workers[name] = InstrumentWorker(
                lambda: self.registry.create(name)
            )

        self.pending.add(name)
        self.update_ready()
        self.window.panels[name].status.setText("Connecting...")

        self.background(
            "connect", name,
            lambda: self.workers[name].call("connect")
        )

    def disconnect_device(self, name):
        if self.running or self.confirming or name in self.pending:
            return

        if name not in self.workers:
            return

        self.pending.add(name)
        self.update_ready()
        self.background(
            "disconnect", name,
            lambda: self.workers[name].call("disconnect")
        )

    def refresh_device(self, name):
        if self.running or self.confirming or name in self.pending:
            return

        if name not in self.connected:
            return

        self.pending.add(name)
        self.update_ready()
        self.background(
            "refresh", name,
            lambda: self.workers[name].call("read_settings")
        )

    def refresh_all(self):
        if self.confirming:
            return
        for name in list(self.connected):
            self.refresh_device(name)

    def selected_devices(self):
        mode = self.window.mode.currentText()
        if mode == 'Monitor Only':
            return set(self.connected)

        if mode in ("Combined Wide Scan", "Combined Signal Display"):
            return {"toptica", "thorlabs"}

        if mode in ("TOPTICA Wide Scan", "TOPTICA Signal Display"):
            return {"toptica"}

        return {"thorlabs"}

    def update_ready(self, *args):
        ready = (
            not self.running
            and not self.pending
            and not self.confirming
            and bool(self.selected_devices())
            and self.selected_devices() <= self.connected
            and (self.window.mode.currentText() == 'Monitor Only' or bool(self.window.folder.text()))
        )

        self.window.start_button.setEnabled(ready)
        self.window.connection_summary.setText(' | '.join(
            f"{name.upper()}: {'Connected' if name in self.connected else 'Disconnected'}"
            for name in ('toptica', 'thorlabs')))
        if not self.running and self.window.message.text() == 'Disconnected':
            self.window.message.setText('Ready' if self.connected else 'Connect instruments to begin')

    def destination_changed(self, *args):
        self.update_ready()
        if not self.running:
            self.history_key = None
            self.history_frozen = False
            self.history_timer.start(350)

    def history_request(self):
        window = self.window
        if 'Wide Scan' not in window.mode.currentText() or not window.folder.text():
            return None
        devices = self.selected_devices()
        if not devices <= self.connected:
            return None
        actual = {name: window.actual_settings[name] for name in devices if name in window.actual_settings}
        expected = compatibility(actual, window.classification())
        return window.folder.text(), expected, window.convergence_options()

    def refresh_history(self):
        if self.running or self.confirming or self.history_frozen:
            return
        try:
            request = self.history_request()
        except (ValueError, KeyError) as exc:
            self.window.stats_summary.setText(str(exc))
            request = None
        key = json.dumps(request, sort_keys=True)
        if key == self.history_key:
            return
        self.history_key = key
        if request is None:
            self.window.handle_v3_event('history', {'count': 0, 'excluded': []})
            self.window.handle_v3_event('statistics', {'result': SpectralConvergence().calculate(), 'history': ([], [])})
            return
        def load():
            folder, expected, options = request
            accepted, excluded = discover(folder, expected)
            analysis = SpectralConvergence(**options)
            usable = []
            for item in accepted:
                try:
                    analysis.add(item['x'], item['y'])
                    usable.append(item)
                except ValueError as exc:
                    excluded.append({'path': Path(item['path']).name, 'reason': str(exc)})
            return key, usable, excluded, analysis.calculate(), analysis.history()
        self.background('history', '', load)

    def preflight(self):
        if self.running or self.pending or self.confirming:
            return
        self.window.update_output_folder()
        if not self.window.folder.text() or not self.selected_devices() <= self.connected:
            self.window.show_error('Choose a valid destination and connect required instruments')
            return
        self.confirming = True
        self.history_timer.stop()
        self.update_ready()
        devices = self.selected_devices()
        self.preflight_context = self.confirmation_context()
        folder, classification = self.window.folder.text(), self.window.classification()
        wide, options = 'Wide Scan' in self.window.mode.currentText(), self.window.convergence_options()
        def prepare():
            snapshot = {name: self.workers[name].call('read_settings') for name in devices}
            expected, warning = None, ''
            if wide:
                try:
                    expected = compatibility(snapshot, classification)
                except ValueError as exc:
                    warning = 'Historical integration disabled: ' + str(exc)
            accepted, excluded = discover(folder, expected) if wide else ([], [])
            analysis, usable = SpectralConvergence(**options), []
            for item in accepted:
                try:
                    analysis.add(item['x'], item['y'])
                    usable.append(item)
                except ValueError as exc:
                    excluded.append({'path': Path(item['path']).name, 'reason': str(exc)})
            return snapshot, folder, classification, usable, excluded, analysis.calculate(), analysis.history(), warning
        self.background('preflight', '', prepare)

    def confirmation_context(self):
        window = self.window
        return (window.mode.currentText(), window.repetitions.value(), window.interval.value(),
                window.duration.value(), window.snapshot_interval.value(), window.tolerance.value(),
                window.settle.value(), window.timeout.value(), json.dumps(window.convergence_options(), sort_keys=True))

    def handle_completed(self, action, name, result):

        self.pending.discard(name)
        if action == 'history':
            key, accepted, excluded, statistics, history = result
            if key == self.history_key and not self.running:
                self.window.handle_v3_event('history', {'count': len(accepted), 'excluded': excluded})
                self.window.handle_v3_event('statistics', {'result': statistics, 'history': history})
            return
        if action == 'history_error':
            self.window.show_error('Historical review failed: ' + str(result))
            return
        if action.startswith('preflight'):
            try:
                if action.endswith('_error'):
                    self.window.show_error(result)
                    return
                snapshot, folder, classification, accepted, excluded, statistics, history, warning = result
                self.window.compatibility_warning = warning
                self.window.update_output_folder()
                if (folder != self.window.folder.text() or classification != self.window.classification()
                        or self.preflight_context != self.confirmation_context()):
                    self.window.show_error('Destination changed during instrument refresh. Start again.')
                    return
                self.window.handle_v3_event('history', {'count': len(accepted), 'excluded': excluded})
                self.window.handle_v3_event('statistics', {'result': statistics, 'history': history})
                self.window.actual_settings.update(snapshot)
                self.window.confirmation_snapshot = snapshot
                self.window.confirmation_date = date.today()
                self.window.confirmation_folder = self.window.folder.text()
                self.window.completed_new = 0
                self.window._preflight_ready = True
                self.window.confirm_start()
            finally:
                self.confirming = False
                self.update_ready()
            return

        if action == "series_done":
            self.running = False
            self.coordinator = None
            self.window.set_running(False)
            self.finish_series()
            self.refresh_all()

        elif action == "series_done_error":
            self.running = False
            self.coordinator = None
            self.window.set_running(False)
            self.window.show_error(result)
            self.finish_series(failed=True)
            self.refresh_all()

        elif action.endswith("_error"):
            self.connected.discard(name)
            panel = self.window.panels[name]
            panel.set_connected(False)
            panel.show_error(result)

        elif action in ("connect", "refresh"):
            self.connected.add(name)
            panel = self.window.panels[name]
            panel.set_connected(True)
            panel.update_settings(result)
            self.window.actual_settings[name] = result
            self.history_timer.start(350)

        elif action == "disconnect":
            self.connected.discard(name)
            self.window.panels[name].set_connected(False)

        self.update_ready()

    def finish_series(self, failed=False):
        if self.window.mode.currentText() == 'Monitor Only':
            self.window.message.setText('Monitoring failed' if failed else 'Monitoring stopped — no files saved')
            return
        progress = self.window.series_progress
        if not progress:
            return
        state = progress.snapshot()
        stats = self.window.last_statistics[0] if self.window.last_statistics else {}
        coverage = stats.get('coverage')
        status = ('failed' if failed or progress.status == 'failed' else
                  'aborted' if self.abort_event.is_set() or progress.status == 'aborted' else
                  'gracefully stopped' if state['completed'] < state['requested'] and self.stop_event.is_set() else
                  'failed' if state['completed'] < state['requested'] else
                  'nonconverged' if 'Wide Scan' in self.window.mode.currentText() and not stats.get('converged') else
                  'successful')
        self.window.update_timing()
        self.window.completed_new = state['completed']
        self.window.series_progress = None
        self.history_key = None
        self.window.message.setText('Series ' + status)
        self.window.completion_popup(status, state, 'N/A' if coverage is None else f'{coverage:.2%}')

    def start(self):
        if self.running or self.pending:
            return

        devices = self.selected_devices()
        if not devices:
            return

        if not devices <= self.connected:
            self.window.show_error("Connect required instruments")
            return

        supervised = self.window.supervised.isChecked()
        monitoring = self.window.mode.currentText() == 'Monitor Only'

        if monitoring:
            self.running = True
            self.stop_event.clear()
            self.abort_event.clear()
            self.window.set_running(True)
            self.window.monitor_readout.setText('Optical power: unavailable')
            self.window._monitor_current = 'unavailable'
            self.window._monitor_wavelength = 'unavailable'
            self.window.monitor_channels.setText('Signal Display: unavailable')
            self.window.spectrum.clear()
            self.window.power_times.clear()
            self.window.power_values.clear()
            self.window.power_curve.setData([], [])
            workers = {name: self.workers[name] for name in devices}
            interval = self.window.monitor_interval.value()
            self.background('series_done', '', lambda: monitor(workers, self.stop_event, interval, self.window.bridge.publish))
            return

        if "toptica" in devices and not supervised:
            self.window.show_error(
                "Physical lab supervision required"
            )
            return

        folder = Path(self.window.folder.text()).resolve()
        if (not self.window.folder.text() or self.window.confirmation_date != date.today()
                or self.window.confirmation_folder != self.window.folder.text()):
            self.window.show_error('Destination/date changed; confirm acquisition again')
            return
        root = (
            Path(get_config()["data_root"])
        ).resolve()

        if root not in folder.parents:
            self.window.show_error(
                "Choose a measurement subfolder inside Data"
            )
            return

        settings = {
            "mode": self.window.mode.currentText(),
            "snapshot_interval": self.window.snapshot_interval.value(),
            "repetitions": self.window.repetitions.value(),
            "interval": self.window.interval.value(),
            "duration": self.window.duration.value(),
            "tolerance": self.window.tolerance.value(),
            "settling_seconds": self.window.settle.value(),
            "settling_timeout": self.window.timeout.value(),
            "supervised": supervised
        }

        workers = {
            name: self.workers[name]
            for name in devices
        }
        options = self.window.convergence_options()
        confirmed = self.window.confirmation_snapshot
        classification = self.window.classification()
        initial = confirmed.get('toptica', {}).get('wide-scan:duration') if 'Wide Scan' in settings['mode'] else settings['duration']
        initial = initial + settings['settling_seconds'] if isinstance(initial, (int, float)) else None
        self.window.series_progress = SeriesProgress(settings['repetitions'], initial)
        self.window.completed_new = 0

        self.running = True
        self.history_frozen = True
        self.window.last_error = ''
        self.stop_event.clear()
        self.abort_event.clear()

        self.window.spectrum.clear()
        self.window.power_times.clear()
        self.window.power_values.clear()
        self.window.power_curve.setData([], [])

        self.window.set_running(True)

        def run():
            actual = {name: worker.call('read_settings') for name, worker in workers.items()}
            if stable_settings(actual) != stable_settings(confirmed):
                raise RuntimeError('Instrument settings changed since confirmation. Review and start again.')
            expected = None
            if 'Wide Scan' in settings['mode']:
                try:
                    expected = compatibility(actual, classification)
                except ValueError as exc:
                    self.window.bridge.error('Historical integration disabled: ' + str(exc))
            analysis = SpectralConvergence(**options)
            if expected and options['roi'] is not None:
                low, high = sorted((actual['toptica']['wide-scan:scan-begin'], actual['toptica']['wide-scan:scan-end']))
                if options['roi'][0] < low or options['roi'][1] > high:
                    raise ValueError('ROI must be inside the actual scan range')
            accepted, excluded = discover(folder, expected) if 'Wide Scan' in settings['mode'] else ([], [])
            usable = []
            for item in accepted:
                try:
                    analysis.add(item['x'], item['y'])
                    usable.append(item)
                except ValueError as exc:
                    excluded.append({'path': Path(item['path']).name, 'reason': str(exc)})
            seen = {item['hash'] for item in usable}
            self.window.bridge.publish('history', {'count': len(usable), 'excluded': excluded})
            self.window.bridge.publish('statistics', {'result': analysis.calculate(), 'history': analysis.history()})
            store = DatasetStore(folder)

            def event(name, details):

                self.window.bridge.publish(name, details)

                if name == "sweep_saved":
                    try:
                        digest = file_hash(store.path(details['acquisition_id'], 'TOPTICA_WideScan'))
                        if digest in seen:
                            self.window.bridge.error('Duplicate native content excluded from convergence')
                            return
                        x, y = spectrum(details['trace'])
                        result = analysis.add(x, y)
                        seen.add(digest)
                        self.window.bridge.publish('statistics', {'result': result, 'history': analysis.history()})
                    except ValueError as exc:
                        self.window.bridge.error(str(exc))
                    return
            if "Signal Display" in settings["mode"]:

                self.run_signal_display(
                    workers, store, settings, event
                )

            elif "toptica" in workers:

                self.coordinator = AcquisitionCoordinator(
                    workers, store, on_event=event, compatibility=expected
                )

                if self.stop_event.is_set():
                    self.coordinator.request_stop()

                if self.abort_event.is_set():
                    self.coordinator.request_abort()

                self.coordinator.run_wide_scan(
                    repetitions=settings["repetitions"],
                    interval=settings["interval"],
                    tolerance=settings["tolerance"],
                    settling_seconds=settings["settling_seconds"],
                    settling_timeout=settings["settling_timeout"],
                    supervised=settings["supervised"]
                )

            else:
                self.run_power_only(
                    workers["thorlabs"], store, settings, event
                )

        self.background("series_done", "", run)

    def run_signal_display(self, workers, store, settings, event):

        for i in range(settings["repetitions"]):

            if self.stop_event.is_set():
                break

            before = {
                name: worker.call("read_settings")
                for name, worker in workers.items()
            }

            number = store.reserve({
                "mode": "signal_display",
                "repetition": i + 1,
                "settings_before": before,
                "snapshot_interval_s":
                    settings["snapshot_interval"],
                "requested_duration_s":
                    settings["duration"]
            })

            detector = None
            result = {}
            status = "failed"

            try:
                event("sweep_started", {
                    "repetition": i + 1,
                    "total": settings["repetitions"]
                })

                if "thorlabs" in workers:

                    detector = ContinuousRecorder(
                        workers["thorlabs"],
                        store,
                        number,
                        "thorlabs_Digital",
                        interval=settings["interval"],
                        on_sample=lambda row: event(
                            "sample",
                            {
                                "instrument": "thorlabs",
                                "data": row
                            }
                        )
                    )

                    detector.start()

                scope = SignalDisplayRecorder(
                    workers["toptica"],
                    store,
                    number,
                    interval=settings["snapshot_interval"],
                    on_event=event
                )

                result["scope"] = scope.run(
                    duration=settings["duration"],
                    cancelled=lambda: (
                        self.abort_event.is_set()
                        or bool(detector and detector.error)
                    )
                )

                if detector and detector.error:
                    raise RuntimeError(detector.error)

                if self.abort_event.is_set():
                    status = "aborted"

                elif result["scope"]["snapshot_count"] == 0:
                    raise RuntimeError("No scope snapshots recorded")

                else:
                    status = "complete"

            except Exception as exc:
                status = "failed"
                result["error"] = str(exc)

            finally:

                if detector is not None:
                    try:
                        result["thorlabs"] = detector.stop()

                        if result["thorlabs"]["error"]:
                            status = "failed"

                    except Exception as exc:
                        status = "failed"
                        result["detector_error"] = str(exc)

                try:
                    result["settings_after"] = {
                        name: worker.call("read_settings")
                        for name, worker in workers.items()
                    }
                    if stable_settings(result['settings_after']) != stable_settings(before):
                        raise RuntimeError('Instrument settings changed during Signal Display recording')

                except Exception as exc:
                    status = "failed"
                    result["settings_error"] = str(exc)

                store.finalize(number, status, result)

                event("sweep_finished", {
                    "acquisition_id": number,
                    "status": status,
                    "result": result
                })

            if status != "complete":
                break

        event("series_finished", {})

    def run_power_only(self, worker, store, settings, event):

        for i in range(settings["repetitions"]):

            if self.stop_event.is_set():
                break

            before = worker.call('read_settings')
            number = store.reserve({
                "mode": "power_only",
                "settings_before": before
            })

            recorder = ContinuousRecorder(
                worker, store, number, "thorlabs_Digital",
                interval=settings["interval"],
                on_sample=lambda row: event(
                    "sample", {"instrument": "thorlabs", "data": row}
                )
            )

            result = {}
            status = "failed"

            try:
                event("sweep_started", {
                    "repetition": i + 1,
                    "total": settings["repetitions"]
                })

                recorder.start()
                started = time.monotonic()

                while time.monotonic() - started < settings["duration"]:

                    if self.abort_event.is_set():
                        raise InterruptedError("Aborted")

                    if recorder.error:
                        raise RuntimeError(recorder.error)

                    time.sleep(0.1)

                status = "complete"

            except InterruptedError as exc:
                status = "aborted"
                result["error"] = str(exc)

            except Exception as exc:
                result["error"] = str(exc)

            finally:
                try:
                    result["recorder"] = recorder.stop()
                    result["settings_after"] = worker.call("read_settings")
                    if stable_settings({'thorlabs': result['settings_after']}) != stable_settings({'thorlabs': before}):
                        raise RuntimeError('Meter settings changed during recording')

                    if result["recorder"]["error"]:
                        status = "failed"

                except Exception as exc:
                    result["cleanup_error"] = str(exc)
                    status = "failed"

                store.finalize(number, status, result)

                event("sweep_finished", {
                    "acquisition_id": number,
                    "status": status,
                    "result": result
                })

            if status != "complete":
                break

    def stop(self):
        self.stop_event.set()

        if self.coordinator:
            self.coordinator.request_stop()

    def abort(self):
        self.abort_event.set()
        self.stop_event.set()

        if self.coordinator:
            self.coordinator.request_abort()
