from concurrent.futures import Future
from queue import Queue
from concurrent.futures import TimeoutError as FutureTimeout
from threading import Thread, Lock
import time


def uncertain_communication(error):
    seen = set()
    while error is not None and id(error) not in seen:
        seen.add(id(error))
        documented_sdk_timeout = any(cls.__name__ == 'DeviceTimeoutError' and cls.__module__.startswith('toptica.lasersdk')
                                     for cls in type(error).__mro__)
        if isinstance(error, (TimeoutError, ConnectionError)) or documented_sdk_timeout or getattr(error, 'communication_uncertain', False):
            return True
        error = error.__cause__ or error.__context__
    return False


class InstrumentWorker:

    def __init__(self, factory):
        self.factory = factory
        self.queue = Queue()
        self.device = None
        self.closed = False
        self.faulted = False
        self.fault_reason = ''
        self.close_error = None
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

                deadline = getattr(future, 'deadline', None)
                if deadline is not None and time.monotonic() >= deadline and method not in ('stop_scan', 'disconnect'):
                    with self.lock:
                        self.faulted = True
                        self.fault_reason = f'{method} expired in the queue; execution was cancelled'
                    future.cancel()
                    continue

                if self.faulted and method not in ('stop_scan', 'disconnect'):
                    future.cancel()
                    continue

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

                    if deadline is not None and time.monotonic() >= deadline:
                        with self.lock:
                            self.faulted = True
                            self.fault_reason = f'{method} returned after its deadline; reconnect required'

                    future.set_result(result)

                except Exception as exc:
                    if uncertain_communication(exc):
                        with self.lock:
                            self.faulted = True
                            self.fault_reason = f'{method} failed with uncertain communication or application state; reconnect required'
                    future.set_exception(exc)

        finally:
            if self.device is not None:
                try:
                    self.device.disconnect()
                except Exception as exc:
                    self.close_error = str(exc)

    def submit(self, method, *args, **kwargs):
        return self._submit(method, args, kwargs, None)

    def _submit(self, method, args, kwargs, timeout):
        with self.lock:
            if self.closed:
                raise RuntimeError("Worker closed")
            if self.faulted and method not in ('stop_scan', 'disconnect'):
                raise RuntimeError('Worker quarantined after uncertain communication; disconnect/reconnect after the old session closes. ' + self.fault_reason)

            future = Future()
            future.deadline = None if timeout is None else time.monotonic() + timeout

            self.queue.put(
                (future, method, args, kwargs)
            )

            return future

    def call(self, method, *args,
             timeout=30, **kwargs):

        future = self._submit(method, args, kwargs, timeout)

        try:
            return future.result(timeout=timeout)
        except FutureTimeout:
            with self.lock:
                self.faulted = True
                self.fault_reason = f'{method} timed out; execution state is uncertain'
                future.cancel()
            raise TimeoutError(self.fault_reason)

    def close(self, timeout=10):
        with self.lock:
            if not self.closed:
                self.closed = True
                self.queue.put(None)

        self.thread.join(timeout)

        return not self.thread.is_alive() and self.close_error is None
