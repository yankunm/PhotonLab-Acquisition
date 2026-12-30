import time
from threading import Event

from .recorder import ContinuousRecorder
from .settling import wait_until_stable


class AcquisitionCoordinator:

    def __init__(self, workers, store, on_event=None):
        self.workers = workers
        self.store = store
        self.on_event = on_event

        self.stop_requested = Event()
        self.abort_requested = Event()

    def emit(self, event, **details):
        if self.on_event:
            self.on_event(event, details)

    def request_stop(self):
        self.stop_requested.set()

    def request_abort(self):
        self.abort_requested.set()
        self.stop_requested.set()

    def snapshot(self):
        return {
            name: worker.call("read_settings")
            for name, worker in self.workers.items()
        }

    def settle(self, target, tolerance, duration, timeout):
        laser = self.workers["toptica"]

        self.emit("settling", target=target)

        return wait_until_stable(
            read_value=lambda: laser.call(
                "read", timeout=5
            )["wavelength_actual_nm"],
            target=target,
            tolerance=tolerance,
            stable_seconds=duration,
            timeout=timeout,
            cancelled=lambda: self.stop_requested.is_set(),
            on_update=lambda state: self.emit(
                "settling_update", **state
            )
        )

    def run_wide_scan(
        self,
        repetitions=1,
        interval=0.1,
        tolerance=0.005,
        settling_seconds=3,
        settling_timeout=60,
        supervised=False
    ):
        if not supervised:
            raise RuntimeError(
                "Physical operator supervision required"
            )

        if repetitions < 1:
            raise ValueError("Invalid repetitions")

        laser = self.workers["toptica"]

        for index in range(repetitions):

            if self.stop_requested.is_set():
                break

            initial = laser.call("scan_status")

            target = float(initial["scan-begin"])

            try:
                self.settle(
                    target,
                    tolerance,
                    settling_seconds,
                    settling_timeout
                )
            except InterruptedError:
                break

            if self.stop_requested.is_set():
                break

            before = self.snapshot()

            number = self.store.reserve({
                "mode": "wide_scan",
                "repetition": index + 1,
                "requested_repetitions": repetitions,
                "settings_before": before
            })

            recorders = {}
            result = {}
            status = "failed"
            scan_attempted = False
            scan_finished = False

            try:
                self.emit(
                    "sweep_started",
                    acquisition_id=number,
                    repetition=index + 1,
                    total=repetitions
                )

                for name, worker in self.workers.items():

                    if name == "toptica":
                        continue

                    recorder = ContinuousRecorder(
                        worker,
                        self.store,
                        number,
                        name + "_Digital",
                        interval=interval,
                        on_sample=lambda row, n=name:
                            self.emit(
                                "sample",
                                instrument=n,
                                data=row
                            )
                    )

                    recorders[name] = recorder
                    recorder.start()

                if self.abort_requested.is_set():
                    raise InterruptedError("Aborted")

                scan_attempted = True
                result["scan_command_time"] = time.time()

                laser.call(
                    "start_scan",
                    supervised=True,
                    timeout=10
                )

                seen_active = False
                started = time.monotonic()

                timeout = max(
                    30,
                    float(initial["duration"]) * 2 + 15
                )

                while True:

                    if self.abort_requested.is_set():
                        raise InterruptedError("Aborted")

                    for recorder in recorders.values():
                        if recorder.error:
                            raise RuntimeError(
                                recorder.error
                            )

                    if time.monotonic() - started > timeout:
                        raise TimeoutError("Scan timed out")

                    state = laser.call(
                        "scan_status", timeout=5
                    )

                    self.emit("scan_progress", **state)

                    idle = (
                        state["state-txt"].strip().lower()
                        == "disabled"
                    )

                    if not idle:
                        seen_active = True

                    if idle and seen_active:
                        scan_finished = True
                        result["scan_finished_time"] = (
                            time.time()
                        )
                        break

                    if idle and not seen_active:
                        if time.monotonic() - started > 5:
                            raise RuntimeError(
                                "Scan activation not observed"
                            )

                    time.sleep(0.2)

                for name, recorder in recorders.items():
                    result[name] = recorder.stop()

                    if result[name]["error"]:
                        raise RuntimeError(
                            result[name]["error"]
                        )

                trace = laser.call(
                    "read_wide_scan", timeout=60
                )

                path = self.store.save_trace(
                    number,
                    "TOPTICA_WideScan",
                    trace
                )

                result["native_file"] = path.name
                result["native_samples"] = len(
                    trace["data"]["x"]
                )

                result["settings_after"] = self.snapshot()

                status = (
                    "aborted"
                    if self.abort_requested.is_set()
                    else "complete"
                )

                self.emit(
                    "sweep_saved",
                    acquisition_id=number,
                    trace=trace
                )

            except InterruptedError as exc:
                status = "aborted"
                result["error"] = str(exc)

            except Exception as exc:
                status = "failed"
                result["error"] = str(exc)

            finally:

                if scan_attempted and not scan_finished:
                    try:
                        laser.call("stop_scan", timeout=5)
                    except Exception as exc:
                        result["stop_error"] = str(exc)

                for name, recorder in recorders.items():
                    try:
                        result[name] = recorder.stop()

                        if result[name]["error"]:
                            status = "failed"

                    except Exception as exc:
                        status = "failed"
                        result[name + "_error"] = str(exc)

                self.store.finalize(
                    number,
                    status,
                    result
                )

                self.emit(
                    "sweep_finished",
                    acquisition_id=number,
                    status=status,
                    result=result
                )

            if status != "complete":
                break

        self.emit("series_finished")
