"""Configuration-scoped full-cycle estimates; no instrument access."""
import hashlib
import json
import math
import statistics
from photonlab.local_config import get_config, save_preferences


def timing_signature(snapshot, mode, settle, interval):
    laser = snapshot.get('toptica', {})
    return dict(mode=mode, settling_s=float(settle), logging_s=float(interval),
                simulation=any(v.get('simulation') is True for v in snapshot.values()),
                laser={k: laser.get(k) for k in ('wide-scan:scan-begin','wide-scan:scan-end','wide-scan:speed','wide-scan:duration')})


class CycleEstimator:
    def __init__(self, signature):
        self.signature = signature
        self.key = hashlib.sha256(json.dumps(signature, sort_keys=True).encode()).hexdigest()

    def estimate(self, native_duration):
        records = get_config().get('cycle_timing_v1', {})
        values = records.get(self.key, []) if isinstance(records, dict) else []
        values = [float(v) for v in values if isinstance(v, (int,float)) and math.isfinite(v) and v > 0] if isinstance(values, list) else []
        if values:
            return statistics.median(values[-20:]), 'local successful full-cycle history'
        laser = self.signature['laser']
        try:
            comparable = abs(laser['wide-scan:scan-begin']-1510) < .001 and abs(laser['wide-scan:scan-end']-1630) < .001 and abs(laser['wide-scan:speed']-5) < .05
        except TypeError:
            comparable = False
        if comparable and 'Wide Scan' in self.signature['mode']:
            return 42. + self.signature['settling_s']-3., 'operator full-cycle reference for comparable 1510–1630 nm, 5 nm/s configuration'
        if not isinstance(native_duration, (int,float)) or not math.isfinite(native_duration) or native_duration <= 0:
            return None, 'insufficient timing evidence'
        if 'Wide Scan' in self.signature['mode']:
            return native_duration*1.5 + self.signature['settling_s'] + 5., 'provisional scan + return + preparation/retrieval/finalization allowance; not measured'
        return native_duration + 3., 'recording + provisional finalization allowance'

    def observe(self, seconds, status='complete'):
        if status != 'complete' or not math.isfinite(seconds) or seconds <= 0:
            return
        config = get_config()
        records = config.get('cycle_timing_v1', {})
        records = dict(records) if isinstance(records, dict) else {}
        old = records.get(self.key, [])
        values = [v for v in old if isinstance(v, (int,float)) and math.isfinite(v) and v > 0] if isinstance(old,list) else []
        if len(values) >= 3 and seconds > 3*statistics.median(values):
            return  # retain abnormal outliers outside the normal ETA model
        records[self.key] = (values+[seconds])[-20:]
        save_preferences({'cycle_timing_v1': dict(list(records.items())[-64:])})
