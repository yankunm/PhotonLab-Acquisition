import unittest
import numpy as np
from scipy.stats import t
from photonlab.analysis.convergence import SpectralConvergence


class StatisticsTests(unittest.TestCase):
    def test_empty_and_single(self):
        a = SpectralConvergence()
        self.assertEqual(a.calculate()['count'], 0)
        self.assertIsNone(a.add([1, 2, 3], [2, 3, 4])['coverage'])

    def test_known_student_t(self):
        a = SpectralConvergence()
        for value in [1, 2, 3, 4, 5]:
            r = a.add([1, 2, 3], [value] * 3)
        np.testing.assert_allclose(r['mean'], 3)
        np.testing.assert_allclose(r['std'], np.sqrt(2.5))
        np.testing.assert_allclose(r['sem'], np.sqrt(.5))
        np.testing.assert_allclose(r['ci95'], t.ppf(.975, 4) * np.sqrt(.5))
        self.assertFalse(r['converged'])

    def test_identical_minimum(self):
        a = SpectralConvergence()
        for _ in range(4):
            r = a.add([1, 2, 3], [1, 1, 1])
            self.assertFalse(r['converged'])
        self.assertTrue(a.add([1, 2, 3], [1, 1, 1])['converged'])

    def test_zero_relative_undefined_absolute_works(self):
        a = SpectralConvergence(absolute_tolerance=.01, minimum_sweeps=2)
        a.add([1, 2], [.001, .001])
        r = a.add([1, 2], [-.001, -.001])
        self.assertTrue(np.all(np.isnan(r['relative_ci95'])))
        self.assertFalse(r['converged'])  # df=1 interval > .01
        a.absolute_tolerance = .02
        self.assertTrue(a.calculate()['converged'])

    def test_common_grid_no_extrapolation(self):
        a = SpectralConvergence()
        a.add([1, 2, 3, 4], [2, 4, 6, 8])
        r = a.add([1.5, 2.5, 3.5, 4.5], [3, 5, 7, 9])
        self.assertGreaterEqual(r['wavelength'][0], 1.5)
        self.assertLessEqual(r['wavelength'][-1], 4)
        np.testing.assert_allclose(r['mean'], 2 * r['wavelength'])

    def test_coarsest_grid(self):
        a = SpectralConvergence(grid_step=.01)
        a.add([1, 2, 3], [1, 2, 3])
        r = a.add([1, 1.5, 2, 2.5, 3], [1, 1.5, 2, 2.5, 3])
        self.assertEqual(r['grid_step_nm'], 1)

    def test_invalid_inputs_transactional(self):
        a = SpectralConvergence()
        a.add([1, 2], [1, 2])
        for x, y in [([1, 1], [2, 3]), ([1, 2], [1, np.nan]),
                     ([1, 3, 2], [1, 2, 3]), ([4, 5], [1, 2]), ([1], [2])]:
            with self.subTest(x=x), self.assertRaises(ValueError):
                a.add(x, y)
            self.assertEqual(len(a.sweeps), 1)

    def test_descending(self):
        a = SpectralConvergence()
        np.testing.assert_array_equal(a.add([3, 2, 1], [3, 2, 1])['mean'], [1, 2, 3])

    def test_roi(self):
        a = SpectralConvergence(roi=(2, 3))
        r = a.add([1, 2, 3, 4], [1, 2, 3, 4])
        np.testing.assert_array_equal(r['wavelength'], [2, 3])
        with self.assertRaises(ValueError):
            SpectralConvergence(roi=(0, 3)).add([1, 2, 3], [1, 2, 3])

    def test_invalid_options(self):
        for options in [dict(relative_tolerance=-1), dict(absolute_tolerance=float('nan')),
                        dict(coverage_target=0), dict(minimum_sweeps=1), dict(grid_step=0),
                        dict(roi=(3, 2)), dict(minimum_sweeps=2.5)]:
            with self.subTest(options=options), self.assertRaises(ValueError):
                SpectralConvergence(**options)

    def test_coverage_and_nonmonotonic_history(self):
        a = SpectralConvergence(minimum_sweeps=2)
        for value in [1, 1, 1, 10]:
            a.add([1, 2, 3], [value] * 3)
        counts, coverage = a.history()
        self.assertEqual(counts, [2, 3, 4])
        self.assertEqual(coverage[:2], [1., 1.])
        self.assertEqual(coverage[-1], 0.)

    def test_estimate_stationary(self):
        a = SpectralConvergence(relative_tolerance=.1, minimum_sweeps=5)
        for value in [.9, 1., 1.1, 1., 1.]:
            r = a.add([1, 2], [value] * 2)
        extra = r['additional_estimate']
        total = r['count'] + extra
        ci = t.ppf(.975, total - 1) * r['std'] / np.sqrt(total)
        self.assertTrue(np.all(ci <= .1))

    def test_no_estimate_for_zero_mean_noise(self):
        a = SpectralConvergence()
        a.add([1, 2], [1, 1])
        self.assertIsNone(a.add([1, 2], [-1, -1])['additional_estimate'])
