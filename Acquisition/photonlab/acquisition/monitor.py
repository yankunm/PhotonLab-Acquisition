"""Read-only monitoring, pause/resume and independent instrument failure handling."""
import math
import time


def monitor(workers, stopped, interval, publish, paused=None):
    active = dict(workers)
    while not stopped.is_set():
        if paused is not None and paused.is_set():
            stopped.wait(.05)
            continue
        started = time.monotonic()
        for name, worker in list(active.items()):
            if stopped.is_set() or paused is not None and paused.is_set():
                break
            try:
                sample = worker.call('read', timeout=10)
                publish('monitor_sample', {'instrument': name, 'data': sample, 'received_monotonic': time.monotonic()})
            except Exception as exc:
                active.pop(name)
                publish('monitor_error', {'instrument': name, 'error': str(exc)})
                if not active:
                    raise ConnectionError('No monitoring instruments remain: ' + str(exc)) from exc
                continue
            if name == 'toptica':
                try:
                    trace = worker.call('read_signal_display', timeout=10)
                    publish('monitor_scope', {'trace': trace})
                except Exception as exc:
                    publish('monitor_scope_unavailable', {'error': str(exc)})
                    if getattr(worker, 'faulted', False):
                        active.pop(name)
                        publish('monitor_error', {'instrument': name, 'error': str(exc)})
                        if not active:
                            raise ConnectionError('Monitor transport quarantined') from exc
        period = interval() if callable(interval) else interval
        if not isinstance(period, (int, float)) or not math.isfinite(period) or period <= 0:
            raise ValueError('Invalid monitoring interval')
        stopped.wait(max(0, period - (time.monotonic() - started)))
