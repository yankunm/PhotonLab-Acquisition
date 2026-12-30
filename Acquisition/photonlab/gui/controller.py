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


class ApplicationController(QtCore.QObject):

    completed = QtCore.pyqtSignal(str, str, object)

    def __init__(self, window):
        super().__init__()

        self.window = window
        self.registry = default_registry()
        self.workers = {}
        self.connected = set()
        self.pending = set()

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

        window.mode.currentIndexChanged.connect(self.update_ready)

        self.completed.connect(self.handle_completed)

        self.timer = QtCore.QTimer(self)
        self.timer.timeout.connect(self.refresh_all)
        self.timer.start(1500)

        self.update_ready()

    def background(self, action, name, function):

        def task():
            try:
                result = function()
                self.completed.emit(action, name, result)
            except Exception as exc:
                self.completed.emit(
                    action + "_error", name, str(exc)
                )

        Thread(target=task, daemon=True).start()

    def connect_device(self, name):
        if self.running or name in self.pending:
            return

        if name not in self.workers:
            self.workers[name] = InstrumentWorker(
                lambda: self.registry.create(name)
            )

        self.pending.add(name)
        self.window.panels[name].status.setText("Connecting...")

        self.background(
            "connect", name,
            lambda: self.workers[name].call("connect")
        )

    def disconnect_device(self, name):
        if self.running or name in self.pending:
            return

        if name not in self.workers:
            return

        self.pending.add(name)

        self.background(
            "disconnect", name,
            lambda: self.workers[name].call("disconnect")
        )

    def refresh_device(self, name):
        if self.running or name in self.pending:
            return

        if name not in self.connected:
            return

        self.pending.add(name)

        self.background(
            "refresh", name,
            lambda: self.workers[name].call("read_settings")
        )

    def refresh_all(self):
        for name in list(self.connected):
            self.refresh_device(name)

    def selected_devices(self):
        mode = self.window.mode.currentText()

        if mode in ("Combined Wide Scan", "Combined Signal Display"):
            return {"toptica", "thorlabs"}

        if mode in ("TOPTICA Wide Scan", "TOPTICA Signal Display"):
            return {"toptica"}

        return {"thorlabs"}

    def update_ready(self, *args):
        ready = (
            not self.running
            and not self.pending
            and self.selected_devices() <= self.connected
        )

        self.window.start_button.setEnabled(ready)

    def handle_completed(self, action, name, result):

        self.pending.discard(name)

        if action == "series_done":
            self.running = False
            self.coordinator = None
            self.window.set_running(False)
            self.refresh_all()

        elif action == "series_done_error":
            self.running = False
            self.coordinator = None
            self.window.set_running(False)
            self.window.show_error(result)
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

        elif action == "disconnect":
            self.connected.discard(name)
            self.window.panels[name].set_connected(False)

        self.update_ready()

    def start(self):
        if self.running or self.pending:
            return

        devices = self.selected_devices()

        if not devices <= self.connected:
            self.window.show_error("Connect required instruments")
            return

        supervised = self.window.supervised.isChecked()

        if "toptica" in devices and not supervised:
            self.window.show_error(
                "Physical lab supervision required"
            )
            return

        folder = Path(self.window.folder.text()).resolve()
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

        self.running = True
        self.stop_event.clear()
        self.abort_event.clear()

        self.window.spectrum.clear()
        self.window.power_times.clear()
        self.window.power_values.clear()
        self.window.power_curve.setData([], [])

        self.window.set_running(True)

        def run():

            store = DatasetStore(folder)
            analysis = SpectralConvergence()

            def event(name, details):

                self.window.bridge.publish(name, details)

                if name == "sweep_saved":
                    trace = details["trace"]

                    x = next(
                        (k for k, ch in trace["channels"].items()
                         if ch["name"] == "CTL Wavelength"),
                        None
                    )

                    y = next(
                        (k for k, ch in trace["channels"].items()
                         if ch["name"] == "Fine In 1"),
                        None
                    )

                    if x is not None and y is not None:
                        try:
                            result = analysis.add(
                                trace["data"][x],
                                trace["data"][y]
                            )

                            coverage = result["coverage"]

                            value = (
                                "N/A" if coverage is None
                                else f"{coverage:.2%}"
                            )

                            self.window.bridge.publish(
                                "convergence",
                                {"message":
                                 f"Sweeps: {result['count']} | "
                                 f"Coverage: {value} | "
                                 f"Converged: {result['converged']}"}
                            )

                        except Exception as exc:
                            self.window.bridge.error(str(exc))

            if "Signal Display" in settings["mode"]:

                self.run_signal_display(
                    workers, store, settings, event
                )

            elif "toptica" in workers:

                self.coordinator = AcquisitionCoordinator(
                    workers, store, on_event=event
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

            number = store.reserve({
                "mode": "power_only",
                "settings_before": worker.call("read_settings")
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
