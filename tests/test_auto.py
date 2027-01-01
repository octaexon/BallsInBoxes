''' tests for automatic burn-in and sample counts, and parallel simulation

    tests running the simulator read its path from $BIB_EXEC (tests/run_tests
    sets it) and are skipped otherwise.
'''

import csv
import glob
import importlib.machinery
import importlib.util
import logging
import os
import sys
import unittest

import numpy as np

TESTS = os.path.dirname(os.path.abspath(__file__))
ROOT  = os.path.join(TESTS, '..')
sys.path.insert(0, ROOT)
sys.path.insert(0, TESTS)

import bibtools.io as bibio
from bibtools.autoburn import plan
from test_pipeline     import Pipeline, TempDirTest, needs_exec


def load_script(name):
    ''' imports one of the extensionless driver scripts as a module '''
    loader = importlib.machinery.SourceFileLoader(name + '_script', os.path.join(ROOT, name))
    spec   = importlib.util.spec_from_loader(loader.name, loader)
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module


def constant_tau(tau):
    return lambda samples, start : tau


class TestPlan(unittest.TestCase):
    ''' the planning rule, with the autocorrelation time supplied '''

    chain = np.ones((1000, 4))

    def test_burn_in_long_enough_already(self):
        p = plan(self.chain, burn = 200, batch = 100, tau_of = constant_tau(5.0))
        # 20 tau = 100 <= burn: nothing discarded; 100 tau = 500 samples needed
        self.assertEqual((p.discard, p.needed, p.retained, p.done), (0, 500, 1000, True))

    def test_discards_to_reach_burn_in(self):
        p = plan(self.chain, burn = 30, batch = 100, tau_of = constant_tau(5.0))
        # burn-in must reach 20 tau = 100 periods: discard 70 samples
        self.assertEqual((p.discard, p.needed, p.done), (70, 70 + 500, True))

    def test_batch_is_a_minimum(self):
        p = plan(self.chain, burn = 200, batch = 800, tau_of = constant_tau(5.0))
        self.assertEqual(p.needed, 800)

    def test_needs_more_samples(self):
        p = plan(self.chain, burn = 0, batch = 100, tau_of = constant_tau(40.0))
        # discard 800, then 4000 more
        self.assertEqual((p.discard, p.needed, p.done), (800, 4800, False))

    def test_tau_measured_after_discard(self):
        # the transient at the start inflates tau until it is discarded
        tau_of = lambda samples, start : 10.0 if start < 100 else 4.0
        p = plan(self.chain, burn = 0, batch = 100, tau_of = tau_of)
        self.assertEqual((p.discard, p.tau, p.needed), (200, 4.0, 200 + 400))

    def test_burn_in_longer_than_chain(self):
        p = plan(self.chain, burn = 0, batch = 100, tau_of = constant_tau(100.0))
        self.assertFalse(p.done)
        self.assertEqual(p.discard, 1000)
        self.assertEqual(p.retained, 0)

    def test_too_short_to_measure(self):
        p = plan(np.ones((2, 4)), burn = 0, batch = 100)
        self.assertEqual((p.needed, p.done), (100, False))

    def test_independent_samples(self):
        # real autocorrelation times: independent random configurations
        rng = np.random.default_rng(1)
        chain = np.array([rng.multinomial(196, [0.25] * 4) + 1 for _ in range(2000)])
        p = plan(chain, burn = 100, batch = 200)
        self.assertLess(p.tau, 1.5)
        self.assertEqual((p.discard, p.needed, p.done), (0, 200, True))


class TestGrouping(unittest.TestCase):

    def setUp(self):
        self.simulator = load_script('simulator')

    def test_rows_sharing_a_chain_stay_together_in_order(self):
        row = {'volume': '200', 'time': '10', 'period': '20', 'burn': '50',
               'x': '0.5', 'y': '0.5', 'batch': '400'}
        contents = [row,
                    dict(row, y = '1.0'),
                    dict(row, burn = '100'),      # same chain as row 1: reuses its burn-in
                    dict(row, volume = 'lots'),   # unreadable
                    dict(row, batch = '800')]     # same chain as row 1
        groups = [[number for (number, _) in group] for group in self.simulator.group_rows(contents)]
        self.assertEqual(groups, [[1, 3, 5], [2], [4]])


class TestJobsOption(unittest.TestCase):

    def test_default_is_one_per_processor(self):
        self.assertEqual(bibio.parse_command_line([], jobs = True)[2], os.cpu_count() or 1)

    def test_explicit(self):
        self.assertEqual(bibio.parse_command_line(['--jobs', '3'], jobs = True)[2], 3)
        self.assertEqual(bibio.parse_command_line(['--jobs', '0'], jobs = True)[2], os.cpu_count() or 1)

    def test_invalid(self):
        logging.disable(logging.CRITICAL)
        try:
            for bad in (['--jobs', '-1'], ['--jobs', 'many']):
                with self.assertRaises(bibio.CommandLineError):
                    bibio.parse_command_line(bad, jobs = True)
            # only the simulator takes --jobs
            with self.assertRaises(bibio.CommandLineError):
                bibio.parse_command_line(['--jobs', '2'])
        finally:
            logging.disable(logging.NOTSET)


# a slow system, started far from equilibrium: 1 period of burn-in is far too
# short, and 200 samples far too few for its autocorrelation time
SLOW = {'volume': '2000', 'time': '20', 'period': '200', 'burn': '1',
        'x': '0.5', 'y': '1.0', 'batch': '200', 'rng_seed': '3', 'auto': '1'}


@needs_exec
class TestAutomaticBurnIn(TempDirTest):

    def setUp(self):
        super().setUp()
        self.pipeline = Pipeline(self.tmp)
        self.project_path = self.project('p')

    def run_script(self, script, rows, *options):
        result = self.pipeline.run(script, self.project_path, rows, *options)
        self.assertEqual(result.returncode, 0, script + ':\n' + result.stderr.decode())
        self.assertNotIn(b'Traceback', result.stderr)
        return result.stderr.decode()

    def analysis(self, row):
        directory = Pipeline.data_dir(self.project_path, row).replace(os.sep + 'data' + os.sep,
                                                                      os.sep + 'analyses' + os.sep)
        return bibio.read_analysis_csv(os.path.join(directory, 'S_{}.csv'.format(row['batch'])))

    def test_extends_chain_until_reliable(self):
        self.run_script('simulator', [SLOW])
        chain_length = len(Pipeline.samples(self.project_path, SLOW).splitlines())
        self.assertGreater(chain_length, 1000)

        analyser_log = self.run_script('analyser', [SLOW])
        self.assertNotIn('not equilibrated', analyser_log)
        self.assertNotIn('unreliable', analyser_log)

        analysis = self.analysis(SLOW)
        discarded = int(analysis['discarded'][0])
        used      = int(analysis['samples_used'][0])
        self.assertGreater(discarded, 0)
        self.assertEqual(discarded + used, chain_length)
        self.assertGreaterEqual(float(analysis['burn_taus'][0]), 20.0)

        self.run_script('plotphase', [SLOW])
        with open(glob.glob(os.path.join(self.project_path, 'plots', '*.csv'))[0]) as f:
            self.assertNotEqual(next(csv.DictReader(f))['phase'], 'uncertain')

    def test_complete_chain_is_not_extended(self):
        self.run_script('simulator', [SLOW])
        runs = len(Pipeline.seeds(self.project_path, SLOW))
        self.run_script('simulator', [SLOW])
        self.assertEqual(len(Pipeline.seeds(self.project_path, SLOW)), runs)

    def test_max_batch_caps_the_chain(self):
        row = dict(SLOW, max_batch = '300')
        log = self.run_script('simulator', [row])
        self.assertIn('stopping at max_batch = 300', log)
        self.assertEqual(len(Pipeline.samples(self.project_path, row).splitlines()), 300)

        # the burn-in alone needs more than 300 samples: nothing reliable is
        # left to analyse, and the analyser says so
        result = self.pipeline.run('analyser', self.project_path, [row])
        self.assertEqual(result.returncode, 1)
        self.assertNotIn(b'Traceback', result.stderr)
        self.assertIn(b'short of the', result.stderr)
        self.assertIn(b'insufficient samples after discarding', result.stderr)

    def test_without_auto_unchanged(self):
        row = dict(SLOW)
        del row['auto']
        self.run_script('simulator', [row])
        self.assertEqual(len(Pipeline.samples(self.project_path, row).splitlines()), 200)
        self.assertIn('not equilibrated', self.run_script('analyser', [row]))


@needs_exec
class TestParallel(TempDirTest):

    rows = [dict(SLOW, y = y, batch = '300', auto = '0', burn = '100') for y in ('0.0', '1.0', '2.0', '3.0')] + \
           [dict(SLOW, y = '0.0', batch = '300', auto = '0', burn = '200')]    # reuses row 1's burn-in

    def test_same_data_whatever_the_number_of_jobs(self):
        pipeline = Pipeline(self.tmp)
        outputs = []
        for jobs in ('1', '4'):
            project = self.project('jobs_' + jobs)
            result = pipeline.run('simulator', project, self.rows, '--jobs', jobs)
            self.assertEqual(result.returncode, 0, result.stderr.decode())
            self.assertIn('5 configurations in 4 chains, {} at a time'.format(jobs).encode(), result.stderr)
            outputs.append([Pipeline.samples(project, row) for row in self.rows])
        self.assertTrue(all(outputs[0]))
        self.assertEqual(outputs[0], outputs[1])

    def test_invalid_jobs(self):
        result = Pipeline(self.tmp).run('simulator', self.project('p'), self.rows, '--jobs', 'many')
        self.assertEqual(result.returncode, 2)


if __name__ == '__main__':
    unittest.main()
