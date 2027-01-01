''' resuming after an interruption: a run killed part way (a spot VM
    preempted, say) loses only what it had not written, and rerunning
    ./bib simulate completes the chain with no sample lost or repeated '''

import glob
import os
import signal
import subprocess
import sys
import time

from helpers import (BIB_EXEC, ROOT, ROW, TempDirTest, data_dir, data_files, load_chain, needs_exec, seeds,
                     write_config)

from bibtools.config import Config
from bibtools.simulate import remove_partial_files, run_simulator, version


# long enough that the run is still going when it is killed: 4000 samples of
# 200,000 moves each, several seconds even on a fast machine
LONG_ROW = dict(ROW, period = '200000', burn = '1', batch = '4000')


def sample_file_count(directory):
    return len([p for p in glob.glob(os.path.join(directory, '*')) if p.endswith(('.bin.gz', '.csv'))])


@needs_exec
class TestKilledRun(TempDirTest):

    def start(self, project, row, *options):
        ''' starts ./bib simulate in its own process group, so that it can be
            killed with the simulator it runs '''
        config = os.path.join(self.tmp, 'config.csv')
        write_config(config, [row])
        env = dict(os.environ, BIB_EXEC = BIB_EXEC)
        return subprocess.Popen([sys.executable, os.path.join(ROOT, 'bib'), 'simulate', '--project', project,
                                 '--config', config, '--jobs', '1'] + list(options),
                                stdout = subprocess.DEVNULL, stderr = subprocess.DEVNULL, env = env,
                                start_new_session = True)

    def kill_after_files(self, process, directory, files, timeout = 60):
        ''' kills the process group once directory holds that many sample
            files, as a preemption would; returns whether it was still running '''
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline and process.poll() is None:
            if os.path.isdir(directory) and sample_file_count(directory) >= files:
                break
            time.sleep(0.02)
        running = process.poll() is None
        if running:
            os.killpg(process.pid, signal.SIGKILL)
        process.wait()
        return running

    def test_resumes_without_loss_or_repeat(self):
        project = self.project('p')
        directory = data_dir(project, LONG_ROW)
        process = self.start(project, LONG_ROW, '--flush-seconds', '0.2')
        # the burn-in's file, then at least two written by the timer
        if not self.kill_after_files(process, directory, 3):
            self.skipTest('the run finished before it could be killed')

        # whatever was written is whole and in order
        ids, _ = load_chain(directory)
        written = len(ids)
        self.assertGreater(written, 1)
        self.assertLess(written, 4000)
        self.assertEqual(list(ids), list(range(1, written + 1)))

        result = self.run_command('simulate', project, [LONG_ROW], '--flush-seconds', '0.2')
        self.assertEqual(result.returncode, 0, result.stderr.decode())
        ids, _ = load_chain(directory)
        self.assertEqual(list(ids), list(range(1, 4001)))
        self.assertFalse([f for f in data_files(project, LONG_ROW) if f.endswith('.partial')])

        # the interrupted run is recorded, then the run that resumed it
        runs = seeds(project, LONG_ROW)
        self.assertEqual([(r['first_sample_id'], r['samples']) for r in runs],
                         [('1', '1'), ('2', '3999'), (str(written + 1), str(4000 - written))])

    def test_resumes_after_a_partial_file(self):
        # an unfinished file from a killed run, and the chain written up to it
        project = self.project('p')
        row = dict(ROW, batch = '100')
        result = self.run_command('simulate', project, [row])
        self.assertEqual(result.returncode, 0, result.stderr.decode())
        directory = data_dir(project, row)
        with open(os.path.join(directory, '000000000101.bin.gz.partial'), 'wb') as f:
            f.write(b'\x1f\x8b truncated')

        result = self.run_command('simulate', project, [dict(row, batch = '150')])
        self.assertEqual(result.returncode, 0, result.stderr.decode())
        ids, _ = load_chain(directory)
        self.assertEqual(list(ids), list(range(1, 151)))
        self.assertFalse([f for f in data_files(project, row) if f.endswith('.partial')])


@needs_exec
class TestFlushSeconds(TempDirTest):

    def test_short_files_hold_the_same_chain(self):
        # with rng_seed, flushing early changes only how the samples are split
        # into files
        row = dict(ROW, rng_seed = '7', period = '200000', batch = '300')
        chains = {}
        for name, seconds in (('whole', '0'), ('split', '0.05')):
            result = self.run_command('simulate', self.project(name), [row], '--flush-seconds', seconds)
            self.assertEqual(result.returncode, 0, result.stderr.decode())
            chains[name] = load_chain(data_dir(self.project(name), row))
            files = sample_file_count(data_dir(self.project(name), row))
            if name == 'whole':
                self.assertEqual(files, 2)      # the burn-in, then the rest
            else:
                self.assertGreater(files, 2)
        self.assertEqual(chains['whole'][0].tolist(), chains['split'][0].tolist())
        self.assertEqual(chains['whole'][1].tolist(), chains['split'][1].tolist())

    def test_version(self):
        self.assertGreaterEqual(version(BIB_EXEC), 3)


class TestOlderSimulator(TempDirTest):

    def fake_simulator(self, version_line):
        ''' a simulator that reports version_line and records its arguments '''
        path = os.path.join(self.tmp, 'fake')
        with open(path, 'w') as f:
            f.write('#!/bin/sh\nif [ "$1" = --version ]; then echo "{}"; exit 0; fi\n'
                    'echo "$@" > "{}"\n'.format(version_line, os.path.join(self.tmp, 'arguments')))
        os.chmod(path, 0o755)
        return path

    def arguments(self, version_line):
        run_simulator(self.fake_simulator(version_line), Config.from_row(ROW), self.tmp, 1, 5)
        with open(os.path.join(self.tmp, 'arguments')) as f:
            return f.read().split()

    def test_flush_passed_to_version_3(self):
        words = self.arguments('bib3d 3 xoshiro256++')
        self.assertEqual(words[words.index('--flush-seconds') + 1], '600')

    def test_flush_not_passed_to_older_simulators(self):
        self.assertNotIn('--flush-seconds', self.arguments('bib3d 2 xoshiro256++'))

    def test_remove_partial_files(self):
        for name in ('000000000001.bin.gz', '000000000011.bin.gz.partial', '000000000021.csv.partial',
                     'seeds.tsv', 'notes.partial'):
            open(os.path.join(self.tmp, name), 'w').close()
        remove_partial_files(self.tmp)
        self.assertEqual(sorted(os.listdir(self.tmp)), ['000000000001.bin.gz', 'notes.partial', 'seeds.tsv'])
