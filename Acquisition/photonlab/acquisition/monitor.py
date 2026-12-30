"""Read-only monitoring through serialized instrument workers."""
import time


def monitor(workers, stopped, interval, publish):
    while not stopped.is_set():
        started = time.monotonic()
        for name, worker in workers.items():
            if stopped.is_set():
                break
            sample = worker.call('read', timeout=10)
            publish('monitor_sample', {'instrument': name, 'data': sample})
            if name == 'toptica':
                trace = worker.call('read_signal_display', timeout=10)
                publish('monitor_scope', {'trace': trace})
        stopped.wait(max(0, interval - (time.monotonic() - started)))
