''' tests for bibtools.analysis: the analysis of a chain and its file '''

import math
import os
import sys
import unittest

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from helpers import ROW, TempDirTest
from bibtools.analysis import analyse, number, read_analysis, write_analysis
from bibtools.config   import Config


def chain(count = 500, seed = 1):
    ''' random configurations of 4 slices sharing a volume of 40 '''
    rng = np.random.default_rng(seed)
    return np.array([rng.multinomial(36, [0.25] * 4) + 1 for _ in range(count)])


class TestAnalyse(unittest.TestCase):

    def test_observables(self):
        samples = np.array([[1, 2, 3, 4], [4, 3, 2, 1]])
        a = analyse(samples)
        self.assertAlmostEqual(a['gamma'][0], 0.0)              # smallest slice is 1
        self.assertAlmostEqual(a['sigma'][0], 30 / 100)         # (1 + 4 + 9 + 16) / 10^2
        self.assertAlmostEqual(a['delta'][0], 1 - 6 / 20)       # (1 + 1 + 1 + 3) / (2 * 10)

    def test_average_profiles(self):
        # these were computed after a return statement, so never written
        samples = chain()
        a = analyse(samples)
        self.assertEqual(len(a['avg_data']), 4)
        np.testing.assert_allclose(a['avg_data'], samples.mean(axis = 0))
        self.assertEqual(len(a['avg_centred_data']), 4)
        self.assertAlmostEqual(sum(a['avg_centred_data']), 40.0)

    def test_burn_and_discarded(self):
        a = analyse(chain(), burn = 100, discarded = 7)
        self.assertGreater(a['burn_taus'][0], 50)
        self.assertEqual((a['discarded'], a['samples_used']), ([7], [500]))
        a = analyse(chain())
        self.assertEqual((a['burn_taus'], a['discarded']), ([], []))


class TestFile(TempDirTest):

    def test_round_trip(self):
        config = Config.from_row(dict(ROW, rng_seed = '3', auto = '1'))
        a = analyse(chain(), burn = 100, discarded = 0)
        path = os.path.join(self.tmp, 'S_400.csv')
        write_analysis(path, config, a)
        read = read_analysis(path)

        self.assertEqual(read['volume'], ['200'])
        self.assertEqual(read['rng_seed'], ['3'])
        self.assertEqual(read['auto'], ['1'])
        self.assertEqual(read['max_batch'], [])
        for name in ('gamma', 'sigma', 'delta', 'gamma_error', 'sigma_tau', 'delta_drift', 'burn_taus'):
            self.assertEqual(number(read, name), a[name][0], name)
        self.assertEqual([float(v) for v in read['avg_data']], a['avg_data'])

    def test_number(self):
        self.assertIsNone(number({}, 'gamma'))
        self.assertIsNone(number({'gamma': []}, 'gamma'))
        self.assertEqual(number({'gamma': ['0.25']}, 'gamma'), 0.25)
        self.assertTrue(math.isnan(number({'burn_taus': ['nan']}, 'burn_taus')))


if __name__ == '__main__':
    unittest.main()
