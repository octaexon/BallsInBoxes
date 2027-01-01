''' regression tests for error reporting

    Failures used to be silent: the simulator exited 0 on bad input, the
    driver ignored its exit status, and some error paths crashed with
    NameError/IndexError tracebacks. These tests check that every failure
    is reported and gives a non-zero exit status.
'''

import os
import stat
import subprocess
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from helpers import BIB_EXEC, ROW, TempDirTest, needs_exec
from bibtools.config   import Config
from bibtools.simulate import SimulationError, run_simulator

CONFIG_ROW = dict(ROW, period = '5', burn = '20', batch = '30')


def make_script(path, body):
    with open(path, 'w') as f:
        f.write('#!/bin/sh\n' + body + '\n')
    os.chmod(path, os.stat(path).st_mode | stat.S_IEXEC)


class TestRunSimulator(TempDirTest):
    ''' run_simulator must surface simulator failures '''

    def run_with(self, executable):
        run_simulator(executable, Config.from_row(CONFIG_ROW), self.tmp, 1, 5)

    def test_missing_executable(self):
        with self.assertRaisesRegex(SimulationError, 'unable to run simulator'):
            self.run_with(os.path.join(self.tmp, 'absent'))

    def test_failing_executable(self):
        failing = os.path.join(self.tmp, 'failing')
        make_script(failing, 'exit 3')
        with self.assertRaisesRegex(SimulationError, 'exited with status 3'):
            self.run_with(failing)

    def test_succeeding_executable(self):
        succeeding = os.path.join(self.tmp, 'succeeding')
        make_script(succeeding, 'exit 0')
        self.run_with(succeeding)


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
        self.assertEqual(sorted(os.listdir(self.tmp)), ['000000000041.bin.gz', '000000000043.bin.gz'])

    def test_format(self):
        self.assertRejected(self.args(self.tmp, '--format', 'json'), "--format takes binary or csv, not 'json'")
        result = subprocess.run(self.args(self.tmp, '--format', 'csv'))
        self.assertEqual(result.returncode, 0)
        self.assertEqual(sorted(os.listdir(self.tmp)), ['000000000001.csv', '000000000003.csv'])

    def test_unwritable_output_directory(self):
        result = subprocess.run(self.args(os.path.join(self.tmp, 'absent')), stderr = subprocess.PIPE)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(b'cannot open output file', result.stderr)

    def test_success(self):
        result = subprocess.run(self.args(self.tmp))
        self.assertEqual(result.returncode, 0)
        self.assertEqual(len(os.listdir(self.tmp)), 2)


class TestDrivers(TempDirTest):
    ''' the commands must report failure with a non-zero exit, not a traceback '''

    def assertFailedCleanly(self, result):
        self.assertEqual(result.returncode, 1, result.stderr.decode())
        self.assertNotIn(b'Traceback', result.stderr)

    def test_simulate_without_executable(self):
        # the simulator was never built
        result = self.run_command('simulate', self.project('p'), [CONFIG_ROW],
                                  executable = os.path.join(self.tmp, 'absent'))
        self.assertFailedCleanly(result)
        self.assertIn(b'unable to run simulator', result.stderr)

    def test_simulate_with_invalid_config_value(self):
        result = self.run_command('simulate', self.project('p'), [dict(CONFIG_ROW, volume = 'lots')])
        self.assertFailedCleanly(result)
        self.assertIn(b'volume must be an integer', result.stderr)

    def test_simulate_with_missing_column(self):
        row = dict(CONFIG_ROW)
        del row['y']
        result = self.run_command('simulate', self.project('p'), [row])
        self.assertFailedCleanly(result)
        self.assertIn(b'missing required parameter(s): y', result.stderr)

    def test_analyse_with_insufficient_samples(self):
        # no samples have been simulated
        result = self.run_command('analyse', self.project('p'), [CONFIG_ROW])
        self.assertFailedCleanly(result)
        self.assertIn(b'insufficient samples', result.stderr)

    def test_unreadable_config_file(self):
        env = dict(os.environ, BIB_EXEC = BIB_EXEC or 'absent')
        result = subprocess.run([sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'bib'),
                                 'analyse', '--project', self.project('p'), '--config', os.path.join(self.tmp, 'absent.csv')],
                                stdout = subprocess.PIPE, stderr = subprocess.PIPE, env = env)
        self.assertEqual(result.returncode, 2)
        self.assertIn(b'unable to read configuration file', result.stderr)
        self.assertNotIn(b'Traceback', result.stderr)

    def test_invalid_command_line(self):
        for options in (['--jobs', 'many'], ['--jobs', '-1'], ['stray']):
            result = self.run_command('simulate', self.project('p'), [CONFIG_ROW], *options)
            self.assertEqual(result.returncode, 2, options)
        # only simulate takes --jobs
        self.assertEqual(self.run_command('analyse', self.project('p'), [CONFIG_ROW], '--jobs', '2').returncode, 2)

    @needs_exec
    def test_simulate_then_analyse(self):
        for command in ('simulate', 'analyse'):
            result = self.run_command(command, self.project('p'), [CONFIG_ROW])
            self.assertEqual(result.returncode, 0, result.stderr.decode())

    @needs_exec
    def test_one_failing_configuration_fails_the_run(self):
        result = self.run_command('simulate', self.project('p'), [CONFIG_ROW, dict(CONFIG_ROW, x = 'big')])
        self.assertFailedCleanly(result)
        self.assertIn(b'1 of 2 configurations failed', result.stderr)

    @needs_exec
    def test_compatibility_scripts(self):
        for script in ('simulator', 'analyser'):
            result = self.run_command(None, self.project('p'), [CONFIG_ROW], script = script)
            self.assertEqual(result.returncode, 0, script + ':\n' + result.stderr.decode())


if __name__ == '__main__':
    unittest.main()
