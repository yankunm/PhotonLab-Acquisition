"""Native-reference alignment and stable pointwise repeatability statistics.

Nonfinite/duplicate/mixed-direction input rejects the whole sweep; all evaluated
wavelengths therefore have the same explicit valid count. No smoothing is used.
"""
import math
import numpy as np
from scipy.stats import t


class SpectralConvergence:
    def __init__(self, relative_tolerance=.005, absolute_tolerance=0.,
                 minimum_sweeps=5, coverage_target=.95, grid_step=None, roi=None):
        values = [relative_tolerance, absolute_tolerance, minimum_sweeps, coverage_target]
        if not all(np.isfinite(v) for v in values):
            raise ValueError('Nonfinite settings')
        if relative_tolerance < 0 or absolute_tolerance < 0 or minimum_sweeps < 2:
            raise ValueError('Invalid uncertainty settings')
        if int(minimum_sweeps) != minimum_sweeps or not 0 < coverage_target <= 1:
            raise ValueError('Invalid minimum/coverage')
        if grid_step is not None and (not np.isfinite(grid_step) or grid_step <= 0):
            raise ValueError('Invalid grid step')
        if roi is not None and (len(roi) != 2 or not np.all(np.isfinite(roi)) or roi[0] >= roi[1]):
            raise ValueError('Invalid ROI')
        self.relative_tolerance, self.absolute_tolerance = relative_tolerance, absolute_tolerance
        self.minimum_sweeps, self.coverage_target = minimum_sweeps, coverage_target
        self.grid_step, self.roi = grid_step, roi
        self.sweeps, self._spacing = [], []
        self._reset_cache()

    def _reset_cache(self):
        self._grid, self._result, self._options = None, None, None
        self._aligned, self._coverages = [], []
        self._state = None

    @staticmethod
    def _validate(wavelength, signal):
        x, y = np.asarray(wavelength, dtype=float), np.asarray(signal, dtype=float)
        if x.ndim != 1 or x.shape != y.shape or len(x) < 2:
            raise ValueError('Invalid spectrum dimensions')
        if not np.all(np.isfinite(x)) or not np.all(np.isfinite(y)):
            raise ValueError('Nonfinite spectrum; entire sweep excluded')
        if np.all(np.diff(x) < 0):
            x, y = x[::-1], y[::-1]
        if not np.all(np.diff(x) > 0):
            raise ValueError('Nonmonotonic/duplicate wavelengths; no duplicate averaging is inferred')
        if np.max(np.diff(x)) > 4 * np.median(np.diff(x)):
            raise ValueError('Large native wavelength gap; interpolation across missing coverage is not inferred')
        x, y = x.copy(), y.copy()
        x.flags.writeable = y.flags.writeable = False
        return x, y

    def add(self, wavelength, signal):
        return self.extend([(wavelength, signal)])

    def extend(self, sweeps):
        """Validate a batch and align once, rather than reprocessing every prefix."""
        validated = [self._validate(x, y) for x, y in sweeps]
        previous = len(self.sweeps)
        self.sweeps.extend(validated)
        self._spacing.extend(float(np.median(np.diff(x))) for x, _ in validated)
        try:
            return self.calculate()
        except Exception:
            del self.sweeps[previous:]
            del self._spacing[previous:]
            self._reset_cache()
            raise

    def _common_grid(self):
        lower, upper = max(x[0] for x, _ in self.sweeps), min(x[-1] for x, _ in self.sweeps)
        if self.roi is not None:
            if self.roi[0] < lower or self.roi[1] > upper:
                raise ValueError('ROI outside common measured range')
            lower, upper = self.roi
        if upper <= lower:
            raise ValueError('No common measured wavelength range')
        # Retain actual measured points from the coarsest median-spacing sweep.
        # Identical grids remain bit-for-bit unchanged, including narrow resonances.
        reference = max(range(len(self.sweeps)), key=lambda i: (self._spacing[i], -len(self.sweeps[i][0])))
        x = self.sweeps[reference][0]
        grid = x[(x >= lower) & (x <= upper)]
        step = self._spacing[reference]
        if self.grid_step is not None and self.grid_step > step:
            positions = np.arange(lower, upper, self.grid_step)
            indexes = np.searchsorted(grid, positions)
            grid = grid[np.unique(indexes[indexes < len(grid)])]
            step = self.grid_step
        if len(grid) < 2 or len(grid) > 2000000:
            raise ValueError('Insufficient or excessive common grid')
        return grid, step

    def _accumulate(self, rows, reset=False):
        if reset or self._state is None:
            size = len(self._grid)
            self._state = (np.zeros(size), np.zeros(size), np.zeros(size), 0)
            self._coverages = []
        mean, m2, scale, count = self._state
        for row in rows:
            count += 1
            new_scale = np.maximum(scale, np.abs(row))
            ratio = np.divide(scale, new_scale, out=np.ones_like(scale), where=new_scale > 0)
            mean *= ratio
            m2 *= ratio * ratio
            normalized = np.divide(row, new_scale, out=np.zeros_like(row), where=new_scale > 0)
            delta = normalized - mean
            mean += delta / count
            m2 += delta * (normalized - mean)
            scale = new_scale
            if count >= 2:
                ci_normalized = t.ppf(.975, count - 1) * np.sqrt(np.maximum(m2, 0) / (count - 1) / count)
                tolerance_normalized = np.maximum(self.relative_tolerance * np.abs(mean),
                    np.divide(self.absolute_tolerance, scale, out=np.full_like(scale, np.inf), where=scale > 0))
                self._coverages.append(float(np.mean(ci_normalized <= tolerance_normalized)))
        self._state = mean, m2, scale, count

    def calculate(self):
        n = len(self.sweeps)
        if not n:
            return dict(count=0, converged=False, coverage=None, additional_estimate=None)
        grid, step = self._common_grid()
        options = (self.relative_tolerance, self.absolute_tolerance, self.minimum_sweeps, self.coverage_target)
        changed = self._grid is None or not np.array_equal(grid, self._grid)
        if changed:
            self._grid, self._aligned, self._state = grid, [], None
        old_count = len(self._aligned)
        for x, y in self.sweeps[old_count:]:
            if np.array_equal(x, grid):
                aligned = y
            else:
                magnitude = float(np.max(np.abs(y)))
                aligned = np.interp(grid, x, y / magnitude) * magnitude if magnitude else np.zeros_like(grid)
                aligned.flags.writeable = False
            self._aligned.append(aligned)
        if not changed and old_count == n and options == self._options and self._result is not None:
            return self._result
        if changed or options != self._options or self._state is None:
            self._accumulate(self._aligned, reset=True)
        else:
            self._accumulate(self._aligned[old_count:])
        self._options = options
        normalized_mean, m2, scale, _ = self._state
        mean = normalized_mean * scale
        result = dict(count=n, wavelength=grid, spectra=tuple(self._aligned), native_sweeps=tuple(self.sweeps),
                      mean=mean, valid_count=np.full(len(grid), n, dtype=np.int32),
                      converged=False, coverage=None, additional_estimate=None, grid_step_nm=step,
                      grid_policy='actual points of coarsest median-spacing sweep within common range; no extrapolation')
        if n >= 2:
            sd_normalized = np.sqrt(np.maximum(m2, 0) / (n - 1))
            sd = sd_normalized * scale
            sem = (sd_normalized / np.sqrt(n)) * scale
            ci = (t.ppf(.975, n - 1) * sd_normalized / np.sqrt(n)) * scale
            if not np.all(np.isfinite(sd)) or not np.all(np.isfinite(ci)):
                raise ValueError('Uncertainty exceeds representable numeric range')
            tolerance = np.maximum(self.relative_tolerance * np.abs(mean), self.absolute_tolerance)
            passed = ci <= tolerance
            with np.errstate(over='ignore', divide='ignore', invalid='ignore'):
                relative = np.divide(ci, np.abs(mean), out=np.full_like(ci, np.nan), where=np.abs(mean) > 0)
                ratio = np.divide(sd, tolerance, out=np.full_like(sd, np.inf), where=tolerance > 0)
            ratio[(sd == 0) & (tolerance == 0)] = 0
            coverage = float(np.mean(passed))
            result.update(std=sd, sem=sem, ci95=ci, relative_ci95=relative, tolerance=tolerance,
                          passed=passed, coverage=coverage,
                          converged=n >= self.minimum_sweeps and coverage >= self.coverage_target)
            rank = int(math.ceil(self.coverage_target * len(sd))) - 1
            critical = float(np.partition(ratio, rank)[rank])
            low, high = max(n, int(self.minimum_sweeps)), 1000000
            if np.isfinite(critical) and t.ppf(.975, high - 1) * critical / np.sqrt(high) <= 1:
                while low < high:
                    mid = (low + high) // 2
                    if t.ppf(.975, mid - 1) * critical / np.sqrt(mid) <= 1:
                        high = mid
                    else:
                        low = mid + 1
                result['additional_estimate'] = max(0, low - n)
        self._result = result
        return result

    def history(self):
        self.calculate()
        return list(range(2, len(self.sweeps) + 1)), list(self._coverages)

    def clear(self):
        self.sweeps.clear()
        self._spacing.clear()
        self._reset_cache()
