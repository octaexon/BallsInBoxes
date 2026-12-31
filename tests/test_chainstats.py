''' tests for bibtools.chainstats: autocorrelation times and errors

    checked against AR(1) processes x_t = phi * x_{t-1} + noise, whose
    integrated autocorrelation time is exactly (1 + phi) / (1 - phi)
'''

import logging
import math
import os
import sys
import unittest

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))

from bibtools.chainstats import (autocorrelation, integrated_autocorrelation_time, mean_with_error)


def ar1(phi, length, chains = None, seed = 0):
    ''' AR(1) series, started in equilibrium; shape (length,) or (chains, length) '''
    rng = np.random.default_rng(seed)
    shape = (length,) if chains is None else (chains, length)
    noise = rng.standard_normal(shape)
    x = np.empty(shape)
    x[..., 0] = noise[..., 0] / math.sqrt(1 - phi ** 2)
    for t in range(1, length):
        x[..., t] = phi * x[..., t - 1] + noise[..., t]
    return x


class TestAutocorrelationTime(unittest.TestCase):

    def setUp(self):
        logging.disable(logging.WARNING)

    def tearDown(self):
        logging.disable(logging.NOTSET)

    def test_independent_samples(self):
        x = np.random.default_rng(1).standard_normal(100000)
        self.assertAlmostEqual(integrated_autocorrelation_time(x), 1.0, delta = 0.1)

    def test_ar1(self):
        for phi in (0.5, 0.8, 0.95):
            with self.subTest(phi = phi):
                exact = (1 + phi) / (1 - phi)
                tau = integrated_autocorrelation_time(ar1(phi, 400000, seed = 2))
                self.assertAlmostEqual(tau / exact, 1.0, delta = 0.1)

    def test_autocorrelation_of_ar1(self):
        rho = autocorrelation(ar1(0.8, 400000, seed = 3))
        self.assertEqual(rho[0], 1.0)
        for t in (1, 2, 5):
            self.assertAlmostEqual(rho[t], 0.8 ** t, delta = 0.02)

    def test_constant_series(self):
        x = np.full(1000, 3.0)
        self.assertEqual(integrated_autocorrelation_time(x), 1.0)
        self.assertEqual(mean_with_error(x), (3.0, 0.0, 1.0))

    def test_too_few_samples(self):
        mean, error, tau = mean_with_error([2.0])
        self.assertEqual(mean, 2.0)
        self.assertTrue(math.isnan(error) and math.isnan(tau))


class TestErrorCalibration(unittest.TestCase):
    ''' the reported error must match the actual spread of the mean '''

    def setUp(self):
        logging.disable(logging.WARNING)

    def tearDown(self):
        logging.disable(logging.NOTSET)

    def check_calibrated(self, phi):
        chains = ar1(phi, 5000, chains = 400, seed = 4)
        results = [mean_with_error(chain) for chain in chains]
        actual_spread  = np.std([mean for (mean, error, tau) in results], ddof = 1)
        reported_error = np.mean([error for (mean, error, tau) in results])
        self.assertAlmostEqual(reported_error / actual_spread, 1.0, delta = 0.12)

    def test_independent(self):
        self.check_calibrated(0.0)

    def test_correlated(self):
        # tau = 9: the naive error, ignoring correlation, would be 3x too small
        self.check_calibrated(0.8)

    def test_naive_error_would_be_wrong(self):
        chain = ar1(0.8, 5000, seed = 5)
        naive = np.std(chain, ddof = 1) / math.sqrt(len(chain))
        mean, error, tau = mean_with_error(chain)
        self.assertGreater(error / naive, 2.5)


if __name__ == '__main__':
    unittest.main()
