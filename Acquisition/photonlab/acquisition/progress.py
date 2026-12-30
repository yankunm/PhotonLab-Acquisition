import time


def hms(seconds):
    if seconds is None:
        return 'unknown'
    seconds = max(0, int(round(seconds)))
    return f'{seconds // 3600:02d}:{seconds // 60 % 60:02d}:{seconds % 60:02d}'


class SeriesProgress:
    def __init__(self, requested, initial_cycle=None, clock=time.monotonic):
        self.clock, self.requested, self.initial_cycle = clock, requested, initial_cycle
        self.started = self.last = clock()
        self.cycles, self.completed, self.status = [], 0, 'running'
        self.phase = 'Preparation / settings verification'
        self.device_remaining = None

    def finalized(self, status):
        now = self.clock()
        if status == 'complete':
            self.cycles.append(now - self.last)
        self.last = now
        if status == 'complete':
            self.completed += 1
        else:
            self.status = status

    def snapshot(self):
        elapsed = self.clock() - self.started
        cycle = sum(self.cycles) / len(self.cycles) if self.cycles else self.initial_cycle
        remaining = None if cycle is None else max(0, cycle * (self.requested - self.completed)
                                                    - (self.clock() - self.last))
        if cycle and self.device_remaining is not None and self.completed < self.requested:
            # Controller timing is a lower bound: add a provisional full-cycle tail for retrieval and finalization.
            remaining = max(remaining, self.device_remaining + .2*cycle + max(0,self.requested-self.completed-1)*cycle)
        overrun = bool(cycle and self.completed < self.requested and self.clock()-self.last > cycle)
        if overrun:
            remaining = None
        return dict(phase=self.phase, overrun=overrun, requested=self.requested, completed=self.completed, elapsed=elapsed,
                    remaining=remaining, estimated_total=None if remaining is None else elapsed + remaining,
                    status=self.status)
