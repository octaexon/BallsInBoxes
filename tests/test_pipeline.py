''' tests for seeds, analysis errors and plots, through the real commands '''

import csv
import glob
import math
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from helpers import ROW, TempDirTest, analysis_file, data_dir, data_files, needs_exec, samples, seeds
from bibtools.analysis import read_analysis
from bibtools.config   import Config
from bibtools.simulate import run_seed


class TestRunSeed(unittest.TestCase):
    ''' per-run seeds derived from rng_seed '''

    def config(self, **changes):
        return Config.from_row(dict(ROW, **changes))

    def test_deterministic(self):
        a = run_seed(self.config(rng_seed = '42'), 1)
        self.assertEqual(a, run_seed(self.config(rng_seed = '42'), 1))
        self.assertTrue(0 <= a < 2 ** 63)

    def test_unchanged_derivation(self):
        # seeds already recorded by existing projects were derived this way
        # (value computed by the code before the restructure)
        self.assertEqual(run_seed(self.config(rng_seed = '42'), 1), 5542715641893218011)

    def test_differs_by_run_chain_and_base(self):
        seeds = {run_seed(self.config(rng_seed = '42'), 1), run_seed(self.config(rng_seed = '42'), 2),
                 run_seed(self.config(rng_seed = '42', y = '0.6'), 1),
                 run_seed(self.config(rng_seed = '43'), 1)}
        self.assertEqual(len(seeds), 4)

    def test_random_without_rng_seed(self):
        self.assertNotEqual(run_seed(self.config(), 1), run_seed(self.config(), 1))


@needs_exec
class TestSeeds(TempDirTest):

    def simulate(self, project, rows):
        result = self.run_command('simulate', project, rows)
        self.assertEqual(result.returncode, 0, result.stderr.decode())

    def test_rng_seed_reproduces_data(self):
        row = dict(ROW, rng_seed = '2027')
        self.simulate(self.project('a'), [row])
        self.simulate(self.project('b'), [row])
        self.simulate(self.project('c'), [dict(row, rng_seed = '2028')])

        a = samples(self.project('a'), row)
        self.assertTrue(a)
        self.assertEqual(a, samples(self.project('b'), row))
        self.assertNotEqual(a, samples(self.project('c'), row))

    def test_seeds_recorded(self):
        self.simulate(self.project('p'), [ROW])
        runs = seeds(self.project('p'), ROW)

        # one burn-in run writing sample 1, one run writing samples 2..400
        self.assertEqual([r['first_sample_id'] for r in runs], ['1', '2'])
        self.assertEqual([r['samples'] for r in runs], ['1', '399'])
        self.assertEqual(runs[0]['period'], str(20 * 50))
        for r in runs:
            self.assertTrue(0 <= int(r['run_seed']) < 2 ** 63)
            self.assertEqual(r['rng_seed'], '')
            self.assertEqual(r['generator'], 'xoshiro256++')

    def test_old_seeds_file_gains_generator_column(self):
        # a chain written before the generator was recorded, then resumed
        self.simulate(self.project('p'), [ROW])
        path = os.path.join(data_dir(self.project('p'), ROW), 'seeds.tsv')
        with open(path) as f:
            lines = f.read().splitlines()
        with open(path, 'w') as f:
            f.write('\n'.join(line.rsplit('\t', 1)[0] for line in lines) + '\n')
        self.simulate(self.project('p'), [dict(ROW, batch = '500')])
        runs = seeds(self.project('p'), ROW)
        self.assertEqual([(r['first_sample_id'], r['generator']) for r in runs],
                         [('1', 'mt19937_64'), ('2', 'mt19937_64'), ('401', 'xoshiro256++')])

    def test_unseeded_runs_differ(self):
        self.simulate(self.project('a'), [ROW])
        self.simulate(self.project('b'), [ROW])
        self.assertNotEqual(samples(self.project('a'), ROW), samples(self.project('b'), ROW))

    def test_resumed_chain_records_new_run(self):
        self.simulate(self.project('p'), [ROW])
        self.simulate(self.project('p'), [dict(ROW, batch = '500')])
        runs = seeds(self.project('p'), ROW)
        self.assertEqual([r['first_sample_id'] for r in runs], ['1', '2', '401'])

    def test_formats(self):
        # binary by default; csv on request; a csv chain resumed in binary
        # reads as one chain
        binary, csv_row = dict(ROW, rng_seed = '4'), dict(ROW, rng_seed = '4', format = 'csv')
        self.simulate(self.project('b'), [binary])
        self.simulate(self.project('c'), [csv_row])
        self.assertEqual(data_files(self.project('b'), binary), ['000000000001.bin.gz', '000000000002.bin.gz'])
        self.assertEqual(data_files(self.project('c'), csv_row), ['000000000001.csv', '000000000002.csv'])
        self.assertEqual(samples(self.project('b'), binary), samples(self.project('c'), csv_row))

        self.simulate(self.project('c'), [dict(binary, batch = '500')])
        self.assertEqual(data_files(self.project('c'), csv_row),
                         ['000000000001.csv', '000000000002.csv', '000000000401.bin.gz'])
        lines = samples(self.project('c'), csv_row).splitlines()
        self.assertEqual([int(line.split(',')[0]) for line in lines], list(range(1, 501)))
        result = self.run_command('analyse', self.project('c'), [dict(binary, batch = '500')])
        self.assertEqual(result.returncode, 0, result.stderr.decode())

    def test_longer_burn_in_continues_shorter_one(self):
        shorter = dict(ROW, burn = '10', rng_seed = '5')
        longer = dict(ROW, burn = '30', rng_seed = '5')
        self.simulate(self.project('p'), [shorter, longer])

        runs = seeds(self.project('p'), longer)
        # the last sample of the shorter burn-in is burned in for 20 more
        # periods to give sample 1; this sample used to be numbered 2, which
        # left the chain one sample short of its batch
        self.assertEqual([r['first_sample_id'] for r in runs], ['1', '2'])
        self.assertEqual(runs[0]['period'], str(20 * 20))
        lines = samples(self.project('p'), longer).splitlines()
        self.assertEqual([int(line.split(',')[0]) for line in lines], list(range(1, 401)))

        result = self.run_command('analyse', self.project('p'), [shorter, longer])
        self.assertEqual(result.returncode, 0, result.stderr.decode())


@needs_exec
class TestAnalysisAndPlots(TempDirTest):

    def check(self, command, project, rows):
        result = self.run_command(command, project, rows)
        self.assertEqual(result.returncode, 0, command + ':\n' + result.stderr.decode())
        self.assertNotIn(b'Traceback', result.stderr)

    def test_errors_written_and_plotted(self):
        project = self.project('p')
        # a line of points along y, as the exponent plot expects
        rows = [dict(ROW, y = y, rng_seed = '1') for y in ('0.0', '0.5', '1.0')]
        self.check('simulate', project, rows)
        self.check('analyse',  project, rows)

        for row in rows:
            analysis = read_analysis(analysis_file(project, row))
            for name in ('gamma', 'sigma', 'delta'):
                value = float(analysis[name][0])
                error = float(analysis[name + '_error'][0])
                tau   = float(analysis[name + '_tau'][0])
                self.assertTrue(math.isfinite(value) and math.isfinite(error), name)
                self.assertGreaterEqual(error, 0.0, name)
                self.assertGreater(tau, 0.0, name)
            self.assertEqual(len(analysis['avg_data']), 10)

        self.check('plot-exponent', project, rows)
        self.check('plot-phase',    project, rows)
        # three exponent plots and one phase diagram
        self.assertEqual(len(glob.glob(os.path.join(project, 'plots', '*.eps'))), 4)

    def test_exponent_needs_a_line(self):
        project = self.project('p')
        rows = [dict(ROW, x = x, y = y, rng_seed = '1') for x, y in (('0.5', '0.0'), ('1.0', '1.0'))]
        self.check('simulate', project, rows)
        self.check('analyse',  project, rows)
        result = self.run_command('plot-exponent', project, rows)
        self.assertEqual(result.returncode, 1)
        self.assertIn(b'points lie on no line', result.stderr)


@needs_exec
class TestBurnInCheck(TempDirTest):
    ''' a chain burned in far too briefly is flagged and not classified '''

    def test_short_burn_in(self):
        project = self.project('p')
        # starting from a random configuration, 1 period of 20 moves is far
        # short of the chain's autocorrelation time
        row = {'volume': '2000', 'time': '20', 'period': '20', 'burn': '1',
               'x': '0.5', 'y': '1.0', 'batch': '2000', 'rng_seed': '3'}

        for command in ('simulate', 'analyse', 'plot-phase'):
            result = self.run_command(command, project, [row])
            self.assertEqual(result.returncode, 0, command + ':\n' + result.stderr.decode())
            if command == 'analyse':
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
        import matplotlib
        matplotlib.use('Agg')
        from bibtools.plots import plot_observable

        output = os.path.join(self.tmp, 'gamma.eps')
        plot_observable('gamma', [0.5] * 3, [0.0, 0.5, 1.0], [0.1, 0.6, 1.1], [None, 0.01, None], output)
        self.assertTrue(os.path.getsize(output) > 0)


if __name__ == '__main__':
    unittest.main()
