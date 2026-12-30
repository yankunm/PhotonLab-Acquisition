"""Evidence-bearing interfaces. No default calibration or accuracy is invented."""
from dataclasses import dataclass
import math
import numpy as np


@dataclass(frozen=True)
class UncertaintyComponent:
    name: str
    standard_uncertainty: float
    unit: str
    evidence: str
    correlation_group: str = ''

    def __post_init__(self):
        if not self.evidence or not math.isfinite(self.standard_uncertainty) or self.standard_uncertainty < 0:
            raise ValueError('An uncertainty component requires finite nonnegative uncertainty and evidence')


@dataclass(frozen=True)
class VoltageCalibration:
    calibration_id: str
    watts_per_volt: float
    offset_volts: float
    standard_uncertainty_watts_per_volt: float
    evidence: str
    wavelength_range_nm: tuple

    def convert(self, voltage, wavelength_nm):
        if not self.calibration_id or not self.evidence:
            raise ValueError('Calibration evidence and identifier are required')
        if not all(math.isfinite(v) for v in (self.watts_per_volt, self.offset_volts, self.standard_uncertainty_watts_per_volt)) or self.standard_uncertainty_watts_per_volt < 0:
            raise ValueError('Invalid calibration values')
        x, y = np.asarray(wavelength_nm, dtype=float), np.asarray(voltage, dtype=float)
        if x.shape != y.shape or not np.all(np.isfinite(x)) or not np.all(np.isfinite(y)):
            raise ValueError('Invalid measured arrays')
        low, high = self.wavelength_range_nm
        if not math.isfinite(low) or not math.isfinite(high) or low >= high or np.any(x < low) or np.any(x > high):
            raise ValueError('Measurements outside calibration wavelength range')
        return (y - self.offset_volts) * self.watts_per_volt


def observed_motion_intervals(observations, scan_begin, scan_end):
    """Host-bracketed motion hints only; never trim original digital measurements.

    These intervals do not establish detector integration times, clock offset,
    hardware synchronization, or definitive forward-scan membership.
    """
    direction = 1 if scan_end > scan_begin else -1
    intervals = []
    for previous, current in zip(observations, observations[1:]):
        a = previous.get('status', {}).get('value-act')
        b = current.get('status', {}).get('value-act')
        if not all(isinstance(v, (float, int)) and math.isfinite(v) for v in (a, b)):
            hint = 'unknown'
        else:
            delta = (b - a) * direction
            hint = 'forward-trending' if delta > 0 else 'return-trending' if delta < 0 else 'stationary'
        intervals.append(dict(start_unix_s=previous['read_started_unix_s'],
                              end_unix_s=current['read_finished_unix_s'], hint=hint,
                              interpretation='host-observed trend; not a validated digital-data crop'))
    return intervals
