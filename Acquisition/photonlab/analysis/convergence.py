import numpy as np
from scipy.stats import t


class SpectralConvergence:

    def __init__(self, relative_tolerance=0.005,
                 absolute_tolerance=0.0,
                 minimum_sweeps=5,
                 coverage_target=0.95,
                 grid_step=0.001):

        if relative_tolerance < 0 or absolute_tolerance < 0:
            raise ValueError("Invalid uncertainty tolerance")

        if minimum_sweeps < 2 or grid_step <= 0:
            raise ValueError("Invalid convergence settings")

        if not 0 < coverage_target <= 1:
            raise ValueError("Invalid coverage target")

        self.relative_tolerance = relative_tolerance
        self.absolute_tolerance = absolute_tolerance
        self.minimum_sweeps = minimum_sweeps
        self.coverage_target = coverage_target
        self.grid_step = grid_step
        self.sweeps = []

    def add(self, wavelength, signal):

        x = np.asarray(wavelength, dtype=float)
        y = np.asarray(signal, dtype=float)

        if x.ndim != 1 or y.ndim != 1 or x.shape != y.shape:
            raise ValueError("Invalid spectrum dimensions")

        valid = np.isfinite(x) & np.isfinite(y)
        x, y = x[valid], y[valid]

        unique, inverse = np.unique(
            x, return_inverse=True
        )

        averaged = (
            np.bincount(inverse, weights=y)
            / np.bincount(inverse)
        )

        if len(unique) < 2:
            raise ValueError("Insufficient wavelength points")

        self.sweeps.append((unique, averaged))

        return self.calculate()

    def calculate(self):

        n = len(self.sweeps)

        if n == 0:
            return {"count": 0, "converged": False}

        lower = max(x[0] for x, y in self.sweeps)
        upper = min(x[-1] for x, y in self.sweeps)

        if upper <= lower:
            raise ValueError("No common wavelength range")

        grid = np.arange(
            lower, upper, self.grid_step
        )

        if len(grid) < 2:
            raise ValueError("Insufficient common grid")

        spectra = np.asarray([
            np.interp(grid, x, y)
            for x, y in self.sweeps
        ])

        mean = np.mean(spectra, axis=0)

        result = {
            "count": n,
            "wavelength": grid,
            "spectra": spectra,
            "mean": mean,
            "converged": False,
            "coverage": None
        }

        if n < 2:
            return result

        sd = np.std(spectra, axis=0, ddof=1)
        sem = sd / np.sqrt(n)
        ci = t.ppf(0.975, n - 1) * sem

        tolerance = np.maximum(
            self.relative_tolerance * np.abs(mean),
            self.absolute_tolerance
        )

        passed = ci <= tolerance
        coverage = float(np.mean(passed))

        result.update({
            "std": sd,
            "sem": sem,
            "ci95": ci,
            "tolerance": tolerance,
            "passed": passed,
            "coverage": coverage,
            "converged": (
                n >= self.minimum_sweeps
                and coverage >= self.coverage_target
            )
        })

        return result

    def clear(self):
        self.sweeps.clear()
