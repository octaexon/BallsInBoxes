''' tests for bibtools.starts and the start column: chains begun in a phase '''

import os
import sys
import unittest

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from helpers import ROW, TempDirTest, data_dir, needs_exec, samples, seeds
from bibtools.analysis import observable_samples
from bibtools.config   import Config, ConfigError
from bibtools.simulate import run_seed
from bibtools.starts   import STARTS, share, start_volumes


def volumes(start, **changes):
    return start_volumes(Config.from_row(dict(ROW, start = start, **changes)))


class TestVolumes(unittest.TestCase):

    def test_random_has_none(self):
        self.assertIsNone(start_volumes(Config.from_row(ROW)))
        self.assertIsNone(volumes('random'))

    def test_every_start_is_valid(self):
        # what bib3d --start requires: one volume per slice, each at least
        # the minimum, summing to the volume
        for start in STARTS[1:]:
            for changes in ({}, {'time': '11'}, {'minimum_volume': '3'}, {'volume': '4000', 'time': '80'}):
                with self.subTest(start = start, **changes):
                    config = Config.from_row(dict(ROW, start = start, **changes))
                    v = start_volumes(config)
                    self.assertEqual(len(v), config.time)
                    self.assertEqual(sum(v), config.volume)
                    self.assertGreaterEqual(min(v), config.minimum_volume)

    def test_localized(self):
        self.assertEqual(volumes('localized'), [191] + [1] * 9)

    def test_droplet(self):
        # T = 80 as in Fig. 5: 10 neighbouring slices share the volume
        v = volumes('droplet', volume = '4000', time = '80')
        self.assertEqual(v, [393] * 10 + [1] * 70)
        self.assertEqual(volumes('droplet'), [96, 96] + [1] * 8)

    def test_antiferro(self):
        self.assertEqual(volumes('antiferro'), [39, 1] * 5)
        # an odd number of slices: the last, beside the first, is small
        v = volumes('antiferro', time = '11')
        self.assertEqual(v, [39, 1, 39, 1, 39, 1, 39, 1, 38, 1, 1])

    def test_share(self):
        self.assertEqual(share(7, 3), [3, 2, 2])
        self.assertEqual(share(6, 3), [2, 2, 2])

    def test_starts_are_in_their_phases(self):
        # the per-sample statistics bibtools.phases classifies by
        def stats(start):
            gamma, sigma, delta = observable_samples(np.array([volumes(start, volume = '4000', time = '80')]))
            return gamma[0], sigma[0], 1 - delta[0]
        gamma, sigma, delta = stats('localized')
        self.assertGreater(sigma, 0.9)
        gamma, sigma, delta = stats('antiferro')
        self.assertLess(sigma, 0.2)
        self.assertLess(delta, 0.05)
        gamma, sigma, delta = stats('droplet')
        self.assertAlmostEqual(sigma, 0.1, delta = 0.01)
        self.assertGreater(delta, 0.8)
        # none has a slice above the minimum everywhere: gamma = 1 - 1/min = 0
        for start in STARTS[1:]:
            self.assertEqual(stats(start)[0], 1.0)


class TestConfig(unittest.TestCase):

    def test_default_is_random(self):
        self.assertEqual(Config.from_row(ROW).start, 'random')
        self.assertEqual(Config.from_row(dict(ROW, start = '')).start, 'random')

    def test_unknown_start(self):
        with self.assertRaisesRegex(ConfigError, 'start must be one of random, localized, droplet, antiferro'):
            Config.from_row(dict(ROW, start = 'ordered'))

    def test_random_names_and_seeds_unchanged(self):
        config = Config.from_row(dict(ROW, start = 'random', rng_seed = '42'))
        self.assertEqual(config.directory('data'), os.path.join('data', 'V_200_T_10_P_20_B_50', 'X_0.5_Y_0.5'))
        self.assertEqual(config.chain_identity(), 'V_200|T_10|P_20|B_50|X_0.5|Y_0.5')
        self.assertEqual(run_seed(config, 1), 5542715641893218011)

    def test_other_starts_have_their_own_chains(self):
        config = Config.from_row(dict(ROW, start = 'droplet', rng_seed = '42'))
        self.assertEqual(config.directory('data'),
                         os.path.join('data', 'V_200_T_10_P_20_B_50', 'X_0.5_Y_0.5_start_droplet'))
        self.assertEqual(config.chain_identity(), 'V_200|T_10|P_20|B_50|X_0.5|Y_0.5|start_droplet')
        keys = {Config.from_row(dict(ROW, start = start)).chain_key() for start in STARTS}
        self.assertEqual(len(keys), len(STARTS))
        seeds = {run_seed(Config.from_row(dict(ROW, start = start, rng_seed = '42')), 1) for start in STARTS}
        self.assertEqual(len(seeds), len(STARTS))


@needs_exec
class TestSimulate(TempDirTest):

    def test_chains_begin_at_their_starts(self):
        # one move of burn-in: the first sample is still next to its start
        rows = [dict(ROW, start = start, burn = '1', period = '1', batch = '5', rng_seed = '3') for start in STARTS]
        project = self.project('p')
        result = self.run_command('simulate', project, rows)
        self.assertEqual(result.returncode, 0, result.stderr.decode())

        first = {}
        for row in rows:
            lines = samples(project, row).splitlines()
            self.assertEqual(len(lines), 5)
            first[row['start']] = [int(v) for v in lines[0].split(',')[1:]]
            self.assertEqual([r['first_sample_id'] for r in seeds(project, row)], ['1', '2'])

        for start in STARTS[1:]:
            expected = start_volumes(Config.from_row(rows[STARTS.index(start)]))
            # one move shifts one unit of volume between two slices
            self.assertLessEqual(np.abs(np.array(first[start]) - expected).sum(), 2, start)
        self.assertEqual(len({data_dir(project, row) for row in rows}), len(STARTS))

    def test_analyse_each_start(self):
        rows = [dict(ROW, start = start, batch = '50', rng_seed = '3') for start in STARTS]
        project = self.project('p')
        for command in ('simulate', 'analyse'):
            result = self.run_command(command, project, rows)
            self.assertEqual(result.returncode, 0, result.stderr.decode())
        for row in rows:
            path = Config.from_row(row).analysis_file(os.path.join(project, 'analyses'))
            self.assertTrue(os.path.isfile(path), path)


if __name__ == '__main__':
    unittest.main()
