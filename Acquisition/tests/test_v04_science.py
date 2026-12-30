"""Independent numerical references do not call scipy.stats or numpy.std."""
import math
import statistics
import unittest
import numpy as np
from photonlab.analysis.convergence import SpectralConvergence
from photonlab.gui.plotting import peak_envelope


def reference_t_quantile(df, probability=.975):
    coefficient = math.gamma((df + 1) / 2) / (math.sqrt(df * math.pi) * math.gamma(df / 2))
    def cdf(x):
        n = 4096
        h = x / n
        def density(t):
            return coefficient * (1 + t * t / df) ** (-(df + 1) / 2)
        integral = density(0) + density(x)
        integral += 4 * math.fsum(density(i * h) for i in range(1, n, 2))
        integral += 2 * math.fsum(density(i * h) for i in range(2, n, 2))
        return .5 + integral * h / 3
    low, high = 0., 20.
    for _ in range(40):
        mid = (low + high) / 2
        if cdf(mid) < probability:
            low = mid
        else:
            high = mid
    return (low + high) / 2


class IndependentScienceTests(unittest.TestCase):
    def test_student_interval_independent_integration_and_statistics(self):
        values = [2., 3., 5., 7., 11.]
        analysis = SpectralConvergence()
        result = analysis.extend([([1510., 1511.], [value, value * 2]) for value in values])
        mean, sd = statistics.mean(values), statistics.stdev(values)
        critical = reference_t_quantile(4)
        self.assertAlmostEqual(critical, 2.7764451051977987, places=9)
        self.assertAlmostEqual(result['mean'][0], mean, places=13)
        self.assertAlmostEqual(result['std'][0], sd, places=13)
        self.assertAlmostEqual(result['ci95'][0], critical * sd / math.sqrt(5), places=9)
        np.testing.assert_array_equal(result['valid_count'], 5)

    def test_native_grid_preserves_one_sample_high_q_peak(self):
        x = np.linspace(1510., 1630., 120000)
        y = np.zeros_like(x)
        y[59999] = 100.
        analysis = SpectralConvergence()
        result = analysis.extend([(x, y) for _ in range(5)])
        np.testing.assert_array_equal(result['wavelength'], x)
        np.testing.assert_array_equal(result['mean'], y)
        self.assertEqual(np.argmax(result['mean']), 59999)

    def test_large_and_small_signals_remain_finite(self):
        for scale in (1e-280, 1e280):
            values = [scale * value for value in (1., 1.1, .9, 1.2, .8)]
            result = SpectralConvergence().extend([([1, 2], [value] * 2) for value in values])
            self.assertTrue(np.all(np.isfinite(result['std'])))
            self.assertAlmostEqual(result['std'][0] / scale, statistics.stdev([1., 1.1, .9, 1.2, .8]), places=13)

    def test_outlier_reduces_coverage(self):
        analysis = SpectralConvergence(minimum_sweeps=5)
        result = analysis.extend([([1, 2, 3], [1., 1., 1.]) for _ in range(5)])
        self.assertEqual(result['coverage'], 1)
        result = analysis.add([1, 2, 3], [1., 100., 1.])
        self.assertAlmostEqual(result['coverage'], 2 / 3)
        self.assertFalse(result['converged'])

    def test_batch_and_incremental_statistics_agree(self):
        rng = np.random.default_rng(4)
        x = np.linspace(1, 2, 400)
        sweeps = [(x, rng.normal(1, .02, len(x))) for _ in range(20)]
        batch, incremental = SpectralConvergence(), SpectralConvergence()
        a = batch.extend(sweeps)
        for spectrum in sweeps:
            b = incremental.add(*spectrum)
        for key in ('mean', 'std', 'sem', 'ci95', 'relative_ci95'):
            np.testing.assert_allclose(a[key], b[key], rtol=1e-13)
        self.assertEqual(batch.history(), incremental.history())

    def test_changed_reference_grid_recomputes_prefixes(self):
        a = SpectralConvergence()
        a.add([1, 2, 3, 4], [1., 2., 3., 4.])
        a.add([1, 2, 3, 4], [1.01, 2.01, 3.01, 4.01])
        result = a.add([1.5, 3.5, 5.5], [1.5, 3.5, 5.5])
        np.testing.assert_array_equal(result['wavelength'], [1.5, 3.5])
        self.assertEqual(len(a.history()[0]), 2)

    def test_invalid_batch_rolls_back_and_cache_remains_usable(self):
        a = SpectralConvergence()
        a.add([1, 2], [1, 2])
        with self.assertRaises(ValueError):
            a.extend([([3, 4], [1, 2])])
        self.assertEqual(a.calculate()['count'], 1)
        self.assertEqual(a.add([1, 2], [1, 2])['count'], 2)

    def test_peak_envelope_retains_extrema_wavelengths_and_last_partial_bin(self):
        x = np.linspace(1510, 1630, 120003)
        y = np.zeros_like(x)
        y[55555], y[-2], y[23456] = 100., 200., -300.
        dx, dy = peak_envelope(x, y, max_points=2000)
        for index in (55555, len(x) - 2, 23456):
            self.assertIn(x[index], dx)
            self.assertEqual(dy[np.flatnonzero(dx == x[index])[0]], y[index])
        self.assertEqual(dx[-1], x[-1])
        self.assertLessEqual(len(dx), 2004)

    def test_no_extrapolation_sparse_or_disjoint(self):
        a = SpectralConvergence()
        a.add([1, 2, 3], [1, 2, 3])
        with self.assertRaises(ValueError):
            a.add([2.9, 5.], [1, 2])
        with self.assertRaises(ValueError):
            a.add([10., 20.], [1, 2])

    def test_large_missing_native_gap_is_not_interpolated(self):
        with self.assertRaisesRegex(ValueError, 'gap'):
            SpectralConvergence().add([1., 2., 3., 9., 10.], [1., 2., 3., 9., 10.])
