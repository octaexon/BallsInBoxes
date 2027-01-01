''' regression tests for error reporting

    Failures used to be silent: the simulator exited 0 on bad input, the
    driver ignored its exit status, and some error paths crashed with
    NameError/IndexError tracebacks. These tests check that every failure
    is reported and gives a non-zero exit status.

    tests needing the compiled simulator read its path from $BIB_EXEC
    (tests/run_tests sets it) and are skipped otherwise.
'''

import csv
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
sys.path.insert(0, ROOT)

from bibtools.configuration import Configuration, SimulationError
from bibtools.defaults      import (MINIMUM_VOLUME, MINIMUM_VOLUME_VALUE,
                                    MATRIX_DIMENSION, SAVE_INTERVAL)

BIB_EXEC = os.environ.get('BIB_EXEC')
needs_exec = unittest.skipUnless(BIB_EXEC and os.path.isfile(BIB_EXEC),
                                 'BIB_EXEC not set: simulator not built')

CONFIG_ROW = {'volume': '200', 'time': '10', 'period': '5', 'burn': '20',
              'x': '0.5', 'y': '0.5', 'batch': '30'}


def write_config(path, rows):
    with open(path, 'w', newline = '') as f:
        wtr = csv.DictWriter(f, fieldnames = list(rows[0].keys()))
        wtr.writeheader()
        wtr.writerows(rows)


def make_script(path, body):
    with open(path, 'w') as f:
        f.write('#!/bin/sh\n' + body + '\n')
    os.chmod(path, os.stat(path).st_mode | stat.S_IEXEC)


class TempDirTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.tmp)


class TestConfigurationColumns(unittest.TestCase):
    ''' configuration columns: required ones must be present, optional ones
        may be omitted independently of each other '''

    def test_missing_required_column(self):
        row = dict(CONFIG_ROW)
        del row['y']
        with self.assertRaises(KeyError) as ctx:
            Configuration().set_values_from_dict(row)
        self.assertIn('y', ctx.exception.args[0])

    def test_all_missing_required_columns_named(self):
        row = {k: v for k, v in CONFIG_ROW.items() if k not in ('volume', 'batch')}
        with self.assertRaises(KeyError) as ctx:
            Configuration().set_values_from_dict(row)
        self.assertEqual(sorted(ctx.exception.args[0]), ['batch', 'volume'])

    def test_omitted_optional_column_keeps_default(self):
        cfg = Configuration()
        cfg.set_values_from_dict(CONFIG_ROW)
        self.assertEqual(cfg[MINIMUM_VOLUME].values, [MINIMUM_VOLUME_VALUE])

    def test_optional_column_after_omitted_one_is_read(self):
        # minimum_volume is omitted; the columns after it must still be read
        # (they used to be silently left at their defaults)
        cfg = Configuration()
        cfg.set_values_from_dict(dict(CONFIG_ROW, matrix_dimension = '300', save_interval = '7'))
        self.assertEqual(cfg[MATRIX_DIMENSION].values, [300])
        self.assertEqual(cfg[SAVE_INTERVAL].values, [7])


class TestConfigurationSimulate(TempDirTest):
    ''' Configuration.simulate must surface simulator failures '''

    def configuration(self):
        cfg = Configuration()
        cfg.set_values_from_dict(CONFIG_ROW)
        return cfg

    def test_missing_executable(self):
        with self.assertRaises(SimulationError):
            self.configuration().simulate(os.path.join(self.tmp, 'absent'), [], self.tmp)

    def test_failing_executable(self):
        failing = os.path.join(self.tmp, 'failing')
        make_script(failing, 'exit 3')
        with self.assertRaises(SimulationError):
            self.configuration().simulate(failing, [], self.tmp)

    def test_succeeding_executable(self):
        succeeding = os.path.join(self.tmp, 'succeeding')
        make_script(succeeding, 'exit 0')
        self.configuration().simulate(succeeding, [], self.tmp)


@needs_exec
class TestSimulatorExitStatus(TempDirTest):
    ''' the C++ simulator must exit non-zero on error '''

    def args(self, outdir, *extra):
        return [BIB_EXEC, '--volume', '200', '--slices', '10', '--period', '5', '--x', '0.5', '--y', '0.5',
                '--samples', '4', '--table-size', '50', '--per-file', '2', '--seed', '7',
                '--output', outdir] + list(extra)

    def assertRejected(self, args, message):
        result = subprocess.run(args, stdout = subprocess.PIPE, stderr = subprocess.PIPE)
        self.assertEqual(result.returncode, 1)
        self.assertIn(message.encode(), result.stderr)
        self.assertEqual(os.listdir(self.tmp), [])

    def test_missing_options(self):
        self.assertRejected([BIB_EXEC, '--volume', '200'], '--slices is required')

    def test_invalid_number(self):
        args = self.args(self.tmp)
        args[2] = '200lots'
        self.assertRejected(args, "--volume takes an integer, not '200lots'")

    def test_unknown_option(self):
        self.assertRejected(self.args(self.tmp, '--volumes', '3'), 'unknown option --volumes')

    def test_repeated_option(self):
        self.assertRejected(self.args(self.tmp, '--seed', '8'), '--seed given twice')

    def test_too_few_slices(self):
        args = self.args(self.tmp)
        args[4] = '2'
        self.assertRejected(args, '--slices must be at least 3')

    def test_start_configuration_checked(self):
        volumes = ['20'] * 10
        self.assertRejected(self.args(self.tmp, '--start', ','.join(volumes[:9])), 'one volume per slice')
        self.assertRejected(self.args(self.tmp, '--start', ','.join(volumes[:9] + ['21'])), 'add up to --volume')
        self.assertRejected(self.args(self.tmp, '--start', ','.join(['0', '40'] + volumes[:8])), 'below --min-volume')
        self.assertRejected(self.args(self.tmp, '--start-id', '3'), '--start-id needs --start')

    def test_help(self):
        result = subprocess.run([BIB_EXEC, '--help'], stdout = subprocess.PIPE)
        self.assertEqual(result.returncode, 0)
        self.assertIn(b'--volume', result.stdout)

    def test_start_configuration_numbers_samples(self):
        volumes = ','.join(['20'] * 10)
        result = subprocess.run(self.args(self.tmp, '--start-id', '40', '--start', volumes))
        self.assertEqual(result.returncode, 0)
        self.assertEqual(sorted(os.listdir(self.tmp)), ['000000000041.csv', '000000000043.csv'])

    def test_unwritable_output_directory(self):
        result = subprocess.run(self.args(os.path.join(self.tmp, 'absent')), stderr = subprocess.PIPE)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(b'cannot open output file', result.stderr)

    def test_success(self):
        result = subprocess.run(self.args(self.tmp))
        self.assertEqual(result.returncode, 0)
        self.assertEqual(len(os.listdir(self.tmp)), 2)


class TestDrivers(TempDirTest):
    ''' the python drivers must report failure with a non-zero exit, not a traceback '''

    def setUp(self):
        super().setUp()
        # a private program root, so bin/bib3d is under the test's control
        self.prog = os.path.join(self.tmp, 'prog')
        os.mkdir(self.prog)
        for script in ('simulator', 'analyser'):
            shutil.copy(os.path.join(ROOT, script), self.prog)
        os.symlink(os.path.join(ROOT, 'bibtools'), os.path.join(self.prog, 'bibtools'))

        self.project = os.path.join(self.tmp, 'project')
        self.config  = os.path.join(self.tmp, 'config.csv')

    def run_driver(self, script, rows):
        write_config(self.config, rows)
        return subprocess.run(
            [sys.executable, os.path.join(self.prog, script),
             '--project', self.project, '--config', self.config],
            stdout = subprocess.PIPE, stderr = subprocess.PIPE, cwd = self.tmp)

    def assertFailedCleanly(self, result):
        self.assertEqual(result.returncode, 1, result.stderr.decode())
        self.assertNotIn(b'Traceback', result.stderr)

    def test_simulator_without_executable(self):
        # bin/bib3d was never built
        self.assertFailedCleanly(self.run_driver('simulator', [CONFIG_ROW]))

    def test_simulator_with_invalid_config_value(self):
        self.assertFailedCleanly(self.run_driver('simulator', [dict(CONFIG_ROW, volume = 'lots')]))

    def test_simulator_with_missing_column(self):
        row = dict(CONFIG_ROW)
        del row['y']
        result = self.run_driver('simulator', [row])
        self.assertFailedCleanly(result)
        self.assertIn(b'missing required parameter(s): y', result.stderr)

    def test_analyser_with_insufficient_samples(self):
        # no samples have been simulated
        self.assertFailedCleanly(self.run_driver('analyser', [CONFIG_ROW]))

    @needs_exec
    def test_simulate_then_analyse(self):
        os.mkdir(os.path.join(self.prog, 'bin'))
        os.symlink(os.path.abspath(BIB_EXEC), os.path.join(self.prog, 'bin', 'bib3d'))

        result = self.run_driver('simulator', [CONFIG_ROW])
        self.assertEqual(result.returncode, 0, result.stderr.decode())

        result = self.run_driver('analyser', [CONFIG_ROW])
        self.assertEqual(result.returncode, 0, result.stderr.decode())

    @needs_exec
    def test_one_failing_configuration_fails_the_run(self):
        os.mkdir(os.path.join(self.prog, 'bin'))
        os.symlink(os.path.abspath(BIB_EXEC), os.path.join(self.prog, 'bin', 'bib3d'))

        result = self.run_driver('simulator', [CONFIG_ROW, dict(CONFIG_ROW, x = 'big')])
        self.assertFailedCleanly(result)
        self.assertIn(b'1 of 2 configurations failed', result.stderr)


if __name__ == '__main__':
    unittest.main()
