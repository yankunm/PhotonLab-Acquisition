"""Pointwise repeatability statistics, not total measurement uncertainty."""
import math
import numpy as np
from scipy.stats import t


class SpectralConvergence:
    def __init__(self, relative_tolerance=.005, absolute_tolerance=0.,
                 minimum_sweeps=5, coverage_target=.95, grid_step=None, roi=None):
        if not all(np.isfinite(v) for v in [relative_tolerance, absolute_tolerance, minimum_sweeps, coverage_target]):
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
        self.grid_step, self.roi, self.sweeps = grid_step, roi, []

    def add(self, wavelength, signal):
        x, y = np.asarray(wavelength, dtype=float), np.asarray(signal, dtype=float)
        if x.ndim != 1 or x.shape != y.shape or len(x) < 2:
            raise ValueError('Invalid spectrum dimensions')
        if not np.all(np.isfinite(x)) or not np.all(np.isfinite(y)):
            raise ValueError('Nonfinite spectrum')
        if np.all(np.diff(x) < 0):
            x, y = x[::-1], y[::-1]
        if not np.all(np.diff(x) > 0):
            raise ValueError('Nonmonotonic/duplicate wavelengths')
        self.sweeps.append((x.copy(), y.copy()))
        try:
            return self.calculate()
        except Exception:
            self.sweeps.pop()
            raise

    def calculate(self):
        n = len(self.sweeps)
        if not n:
            return dict(count=0, converged=False, coverage=None, additional_estimate=None)
        lower, upper = max(x[0] for x, _ in self.sweeps), min(x[-1] for x, _ in self.sweeps)
        if self.roi is not None:
            if self.roi[0] < lower or self.roi[1] > upper:
                raise ValueError('ROI outside common measured range')
            lower, upper = self.roi
        step = max(float(np.max(np.diff(x))) for x, _ in self.sweeps)
        step = max(step, self.grid_step or step)
        count = int(np.floor((upper - lower) / step + 1e-9)) + 1
        if count < 2 or count > 1000000:
            raise ValueError('Insufficient or excessive common grid')
        grid = lower + np.arange(count) * step
        grid = grid[grid <= upper]
        spectra = np.asarray([np.interp(grid, x, y) for x, y in self.sweeps])
        mean = spectra.mean(axis=0)
        result = dict(count=n, wavelength=grid, spectra=spectra, mean=mean,
                      converged=False, coverage=None, additional_estimate=None, grid_step_nm=step)
        if n < 2:
            return result
        sd = np.std(spectra, axis=0, ddof=1)
        sem = sd / np.sqrt(n)
        ci = t.ppf(.975, n - 1) * sem
        tolerance = np.maximum(self.relative_tolerance * np.abs(mean), self.absolute_tolerance)
        passed = ci <= tolerance
        coverage = float(np.mean(passed))
        relative = np.divide(ci, np.abs(mean), out=np.full_like(ci, np.nan), where=np.abs(mean) > 0)
        result.update(std=sd, sem=sem, ci95=ci, relative_ci95=relative,
                      tolerance=tolerance, passed=passed, coverage=coverage,
                      converged=n >= self.minimum_sweeps and coverage >= self.coverage_target)
        ratio = np.divide(sd, tolerance, out=np.full_like(sd, np.inf), where=tolerance > 0)
        ratio[(sd == 0) & (tolerance == 0)] = 0
        rank = int(math.ceil(self.coverage_target * len(sd))) - 1
        critical = float(np.sort(ratio)[rank])
        low, high = max(n, int(self.minimum_sweeps)), 1000000
        if np.isfinite(critical) and t.ppf(.975, high - 1) * critical / np.sqrt(high) <= 1:
            while low < high:
                mid = (low + high) // 2
                if t.ppf(.975, mid - 1) * critical / np.sqrt(mid) <= 1:
                    high = mid
                else:
                    low = mid + 1
            result['additional_estimate'] = max(0, low - n)
        return result

    def history(self):
        """Prefix coverage re-evaluated on the final common grid."""
        result = self.calculate()
        if result['count'] < 2:
            return [], []
        spectra, counts, coverage = result['spectra'], [], []
        for n in range(2, len(spectra) + 1):
            mean = spectra[:n].mean(axis=0)
            ci = t.ppf(.975, n - 1) * spectra[:n].std(axis=0, ddof=1) / np.sqrt(n)
            tol = np.maximum(self.relative_tolerance * np.abs(mean), self.absolute_tolerance)
            counts.append(n)
            coverage.append(float(np.mean(ci <= tol)))
        return counts, coverage

    def clear(self):
        self.sweeps.clear()
