from concurrent.futures import Future
from queue import Queue
from threading import Thread, Lock


class InstrumentWorker:

    def __init__(self, factory):
        self.factory = factory
        self.queue = Queue()
        self.device = None
        self.closed = False
        self.lock = Lock()

        self.thread = Thread(
            target=self._run,
            daemon=True
        )

        self.thread.start()

    def _run(self):
        startup_error = None

        try:
            self.device = self.factory()
        except Exception as exc:
            startup_error = exc

        try:
            while True:
                task = self.queue.get()

                if task is None:
                    break

                future, method, args, kwargs = task

                if not future.set_running_or_notify_cancel():
                    continue

                try:
                    if startup_error is not None:
                        raise RuntimeError(
                            str(startup_error)
                        )

                    result = getattr(
                        self.device, method
                    )(*args, **kwargs)

                    future.set_result(result)

                except Exception as exc:
                    future.set_exception(exc)

        finally:
            if self.device is not None:
                self.device.disconnect()

    def submit(self, method, *args, **kwargs):
        with self.lock:
            if self.closed:
                raise RuntimeError("Worker closed")

            future = Future()

            self.queue.put(
                (future, method, args, kwargs)
            )

            return future

    def call(self, method, *args,
             timeout=30, **kwargs):

        future = self.submit(
            method, *args, **kwargs
        )

        return future.result(timeout=timeout)

    def close(self, timeout=10):
        with self.lock:
            if not self.closed:
                self.closed = True
                self.queue.put(None)

        self.thread.join(timeout)

        return not self.thread.is_alive()
