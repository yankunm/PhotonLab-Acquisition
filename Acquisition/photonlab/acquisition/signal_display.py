import time


import math


class SignalDisplayRecorder:

    def __init__(
        self,
        worker,
        store,
        acquisition_id,
        interval=1.0,
        on_event=None
    ):
        if not math.isfinite(interval) or interval <= 0:
            raise ValueError("Invalid snapshot interval")

        self.worker = worker
        self.store = store
        self.acquisition_id = acquisition_id
        self.interval = interval
        self.on_event = on_event

    def run(self, duration, cancelled=None):

        if not math.isfinite(duration) or duration <= 0:
            raise ValueError("Invalid recording duration")

        started = time.monotonic()
        count = 0
        snapshots = []

        while time.monotonic() - started < duration:

            if cancelled and cancelled():
                break

            before = time.time()

            trace = self.worker.call(
                "read_signal_display",
                timeout=10
            )

            after = time.time()
            count += 1

            path = self.store.save_trace(
                self.acquisition_id,
                f"TOPTICA_SignalDisplay_{count:04d}",
                trace
            )

            snapshot = {
                "index": count,
                "filename": path.name,
                "read_started_at": before,
                "read_finished_at": after,
                "samples": len(trace["data"]["x"])
            }

            snapshots.append(snapshot)

            if self.on_event:
                self.on_event(
                    "signal_display",
                    {
                        "trace": trace,
                        "snapshot": snapshot,
                        "elapsed_s": time.monotonic() - started,
                        "duration_s": duration
                    }
                )

            next_read = (
                started + count * self.interval
            )

            while time.monotonic() < next_read:

                if cancelled and cancelled():
                    break

                if time.monotonic() - started >= duration:
                    break

                time.sleep(0.05)

        return {
            "snapshot_count": count,
            "snapshots": snapshots,
            "elapsed_s": time.monotonic() - started,
            "cancelled": bool(cancelled and cancelled()),
            "data_type": "rolling_snapshots",
            "continuous_time_axis": False
        }
