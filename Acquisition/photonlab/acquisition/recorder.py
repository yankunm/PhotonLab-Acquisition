import csv
import time
import os
from threading import Thread, Event


class ContinuousRecorder:

    def __init__(
        self,
        worker,
        store,
        acquisition_id,
        name,
        interval=0.1,
        on_sample=None
    ):
        if interval <= 0:
            raise ValueError("Invalid logging interval")

        self.worker = worker
        self.store = store
        self.acquisition_id = acquisition_id
        self.name = name
        self.interval = interval
        self.on_sample = on_sample

        self.stop_event = Event()
        self.ready = Event()
        self.thread = None
        self.samples = 0
        self.error = None
        self.started_at = None
        self.finished_at = None

    def start(self):
        if self.thread is not None:
            raise RuntimeError("Recorder already started")

        self.thread = Thread(
            target=self._run,
            daemon=True
        )

        self.thread.start()

        if not self.ready.wait(15):
            self.stop_event.set()
            raise TimeoutError("Recorder startup timed out")

        if self.error:
            raise RuntimeError(self.error)

    def _run(self):
        self.started_at = time.time()
        origin = time.monotonic()

        try:
            with self.store.open_log(
                self.acquisition_id,
                self.name
            ) as file:

                writer = None
                next_sample = origin

                while not self.stop_event.is_set():
                    before = time.monotonic()
                    sample = self.worker.call(
                        "read", timeout=10
                    )
                    after = time.monotonic()

                    row = {
                        "sample": self.samples + 1,
                        "elapsed_s": before - origin,
                        "read_duration_s": after - before,
                        "unix_timestamp": time.time(),
                        **sample
                    }

                    if writer is None:
                        writer = csv.DictWriter(
                            file,
                            fieldnames=list(row)
                        )
                        writer.writeheader()

                    writer.writerow(row)
                    file.flush()

                    self.samples += 1
                    self.ready.set()

                    if self.on_sample:
                        self.on_sample(row)

                    next_sample += self.interval

                    if next_sample < time.monotonic():
                        next_sample = time.monotonic()

                    self.stop_event.wait(
                        max(
                            0,
                            next_sample - time.monotonic()
                        )
                    )

                file.flush()
                os.fsync(file.fileno())

        except Exception as exc:
            self.error = str(exc)

        finally:
            self.finished_at = time.time()
            self.ready.set()

    def stop(self, timeout=15):
        self.stop_event.set()

        if self.thread is not None:
            self.thread.join(timeout)

            if self.thread.is_alive():
                raise TimeoutError(
                    "Recorder did not stop"
                )

        return {
            "samples": self.samples,
            "started_at": self.started_at,
            "finished_at": self.finished_at,
            "error": self.error
        }
