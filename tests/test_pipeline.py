''' tests for seeds, analysis errors and plots, through the real pipeline

    tests running the simulator read its path from $BIB_EXEC (tests/run_tests
    sets it) and are skipped otherwise.
'''

import csv
import glob
import logging
import math
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
sys.path.insert(0, ROOT)

import bibtools.io as bibio
from bibtools.analysis      import Analysis
from bibtools.configuration import Configuration
from bibtools.defaults      import (GAMMA, GAMMA_ERROR, X, Y, SEEDS_FILE)
from bibtools.exponent      import Exponent

BIB_EXEC = os.environ.get('BIB_EXEC')
needs_exec = unittest.skipUnless(BIB_EXEC and os.path.isfile(BIB_EXEC),
                                 'BIB_EXEC not set: simulator not built')

ROW = {'volume': '200', 'time': '10', 'period': '20', 'burn': '50',
       'x': '0.5', 'y': '0.5', 'batch': '400'}

SCRIPTS = ('simulator', 'analyser', 'plotphase', 'plotexponent')


class Pipeline:
    ''' a private copy of the program, so bin/bib3d is the test build '''

    def __init__(self, root):
        self.root = root
        self.prog = os.path.join(root, 'prog')
        os.mkdir(self.prog)
        for script in SCRIPTS:
            shutil.copy(os.path.join(ROOT, script), self.prog)
        os.symlink(os.path.join(ROOT, 'bibtools'), os.path.join(self.prog, 'bibtools'))
        os.mkdir(os.path.join(self.prog, 'bin'))
        os.symlink(os.path.abspath(BIB_EXEC), os.path.join(self.prog, 'bin', 'bib3d'))

    def run(self, script, project, rows, *options):
        config = os.path.join(self.root, 'config.csv')
        with open(config, 'w', newline = '') as f:
            wtr = csv.DictWriter(f, fieldnames = list(rows[0].keys()))
            wtr.writeheader()
            wtr.writerows(rows)
        env = dict(os.environ, MPLBACKEND = 'Agg')
        return subprocess.run([sys.executable, os.path.join(self.prog, script),
                               '--project', project, '--config', config] + list(options),
                              stdout = subprocess.PIPE, stderr = subprocess.PIPE,
                              cwd = self.root, env = env)

    @staticmethod
    def data_dir(project, row):
        cfg = Configuration()
        cfg.set_values_from_dict(row)
        params = '_'.join(str(cfg[k]) for k in list(cfg.keys())[:4])
        points = '_'.join([str(cfg[X]), str(cfg[Y])])
        return os.path.join(project, 'data', params, points)

    @staticmethod
    def samples(project, row):
        ''' contents of all data files, in file name order '''
        directory = Pipeline.data_dir(project, row)
        contents = []
        for name in sorted(glob.glob(os.path.join(directory, '*.csv'))):
            with open(name) as f:
                contents.append(f.read())
        return ''.join(contents)

    @staticmethod
    def seeds(project, row):
        with open(os.path.join(Pipeline.data_dir(project, row), SEEDS_FILE)) as f:
            return list(csv.DictReader(f, delimiter = '\t'))


class TempDirTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def project(self, name):
        return os.path.join(self.tmp, name)


class TestRunSeed(unittest.TestCase):
    ''' per-run seeds derived from rng_seed '''

    def configuration(self, **changes):
        cfg = Configuration()
        cfg.set_values_from_dict(dict(ROW, **changes))
        return cfg

    def test_deterministic(self):
        a = self.configuration(rng_seed = '42').run_seed('chain', 1)
        b = self.configuration(rng_seed = '42').run_seed('chain', 1)
        self.assertEqual(a, b)
        self.assertTrue(0 <= a < 2 ** 63)

    def test_differs_by_run_chain_and_base(self):
        cfg = self.configuration(rng_seed = '42')
        seeds = {cfg.run_seed('chain', 1), cfg.run_seed('chain', 2),
                 cfg.run_seed('other chain', 1),
                 self.configuration(rng_seed = '43').run_seed('chain', 1)}
        self.assertEqual(len(seeds), 4)

    def test_random_without_rng_seed(self):
        cfg = self.configuration()
        self.assertNotEqual(cfg.run_seed('chain', 1), cfg.run_seed('chain', 1))


@needs_exec
class TestSeeds(TempDirTest):

    def setUp(self):
        super().setUp()
        self.pipeline = Pipeline(self.tmp)

    def simulate(self, project, rows):
        result = self.pipeline.run('simulator', project, rows)
        self.assertEqual(result.returncode, 0, result.stderr.decode())

    def test_rng_seed_reproduces_data(self):
        row = dict(ROW, rng_seed = '2027')
        self.simulate(self.project('a'), [row])
        self.simulate(self.project('b'), [row])
        self.simulate(self.project('c'), [dict(row, rng_seed = '2028')])

        a = Pipeline.samples(self.project('a'), row)
        self.assertTrue(a)
        self.assertEqual(a, Pipeline.samples(self.project('b'), row))
        self.assertNotEqual(a, Pipeline.samples(self.project('c'), row))

    def test_seeds_recorded(self):
        self.simulate(self.project('p'), [ROW])
        runs = Pipeline.seeds(self.project('p'), ROW)

        # one burn-in run writing sample 1, one run writing samples 2..400
        self.assertEqual([r['first_sample_id'] for r in runs], ['1', '2'])
        self.assertEqual([r['samples'] for r in runs], ['1', '399'])
        self.assertEqual(runs[0]['period'], str(20 * 50))
        for r in runs:
            self.assertTrue(0 <= int(r['run_seed']) < 2 ** 63)
            self.assertEqual(r['rng_seed'], '')

    def test_unseeded_runs_differ(self):
        self.simulate(self.project('a'), [ROW])
        self.simulate(self.project('b'), [ROW])
        self.assertNotEqual(Pipeline.samples(self.project('a'), ROW),
                            Pipeline.samples(self.project('b'), ROW))

    def test_resumed_chain_records_new_run(self):
        self.simulate(self.project('p'), [ROW])
        self.simulate(self.project('p'), [dict(ROW, batch = '500')])
        runs = Pipeline.seeds(self.project('p'), ROW)
        self.assertEqual([r['first_sample_id'] for r in runs], ['1', '2', '401'])


@needs_exec
class TestAnalysisAndPlots(TempDirTest):

    def setUp(self):
        super().setUp()
        self.pipeline = Pipeline(self.tmp)

    def check(self, script, project, rows):
        result = self.pipeline.run(script, project, rows)
        self.assertEqual(result.returncode, 0, script + ':\n' + result.stderr.decode())
        self.assertNotIn(b'Traceback', result.stderr)

    def test_errors_written_and_plotted(self):
        project = self.project('p')
        # a line of points along y, as the exponent plot expects
        rows = [dict(ROW, y = y, rng_seed = '1') for y in ('0.0', '0.5', '1.0')]
        self.check('simulator', project, rows)
        self.check('analyser',  project, rows)

        for row in rows:
            directory = Pipeline.data_dir(project, row).replace(os.sep + 'data' + os.sep,
                                                                os.sep + 'analyses' + os.sep)
            analysis = bibio.read_analysis_csv(os.path.join(directory, 'S_400.csv'))
            for name in ('gamma', 'sigma', 'delta'):
                value = float(analysis[name][0])
                error = float(analysis[name + '_error'][0])
                tau   = float(analysis[name + '_tau'][0])
                self.assertTrue(math.isfinite(value) and math.isfinite(error), name)
                self.assertGreaterEqual(error, 0.0, name)
                self.assertGreater(tau, 0.0, name)

        self.check('plotexponent', project, rows)
        self.check('plotphase',    project, rows)
        # three exponent plots and one phase diagram
        self.assertEqual(len(glob.glob(os.path.join(project, 'plots', '*.eps'))), 4)


@needs_exec
class TestBurnInCheck(TempDirTest):
    ''' a chain burned in far too briefly is flagged and not classified '''

    def test_short_burn_in(self):
        pipeline = Pipeline(self.tmp)
        project = self.project('p')
        # starting from a random configuration, 1 period of 20 moves is far
        # short of the chain's autocorrelation time
        row = {'volume': '2000', 'time': '20', 'period': '20', 'burn': '1',
               'x': '0.5', 'y': '1.0', 'batch': '2000', 'rng_seed': '3'}

        for script in ('simulator', 'analyser', 'plotphase'):
            result = pipeline.run(script, project, [row])
            self.assertEqual(result.returncode, 0, script + ':\n' + result.stderr.decode())
            if script == 'analyser':
                self.assertIn(b'not equilibrated? burn-in of only', result.stderr)

        classifications = glob.glob(os.path.join(project, 'plots', '*.csv'))
        self.assertEqual(len(classifications), 1)
        with open(classifications[0]) as f:
            rows = list(csv.DictReader(f))
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]['phase'], 'uncertain')
        self.assertIn('burn-in', rows[0]['reasons'])


class TestExponentWithOldAnalyses(TempDirTest):
    ''' analyses written before errors existed must still plot '''

    def test_mixed_old_and_new(self):
        exponent = Exponent(GAMMA)
        for y, error in ((0.0, None), (0.5, 0.01), (1.0, None)):
            cfg = Configuration()
            cfg.set_values_from_dict(dict(ROW, y = str(y)))
            analysis = Analysis()
            values = {'gamma': [str(0.1 + y)]}
            if error is not None:
                values['gamma_error'] = [str(error)]
            logging.disable(logging.WARNING)
            analysis.set_values_from_dict(values)
            logging.disable(logging.NOTSET)
            exponent.load(cfg, analysis)

        errors = exponent[GAMMA_ERROR].values
        self.assertEqual(len(errors), 3)
        self.assertTrue(math.isnan(errors[0]) and errors[1] == 0.01 and math.isnan(errors[2]))

        import matplotlib
        matplotlib.use('Agg')
        output = os.path.join(self.tmp, 'gamma.eps')
        exponent.plot(output)
        self.assertTrue(os.path.getsize(output) > 0)


if __name__ == '__main__':
    unittest.main()
