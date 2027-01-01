''' shared test helpers: temporary directories, configuration files, and
    running the bib command

    tests running the simulator read its path from $BIB_EXEC (tests/run_tests
    sets it) and are skipped otherwise.
'''

import csv
import glob
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
sys.path.insert(0, ROOT)

from bibtools.config import Config
from bibtools.data   import SEEDS_FILE, load_chain

BIB_EXEC = os.environ.get('BIB_EXEC')
needs_exec = unittest.skipUnless(BIB_EXEC and os.path.isfile(BIB_EXEC),
                                 'BIB_EXEC not set: simulator not built')

ROW = {'volume': '200', 'time': '10', 'period': '20', 'burn': '50',
       'x': '0.5', 'y': '0.5', 'batch': '400'}


def write_config(path, rows):
    fieldnames = []
    for row in rows:
        fieldnames += [name for name in row if name not in fieldnames]
    with open(path, 'w', newline = '') as f:
        wtr = csv.DictWriter(f, fieldnames = fieldnames)
        wtr.writeheader()
        wtr.writerows(rows)


class TempDirTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def project(self, name):
        return os.path.join(self.tmp, name)

    def run_command(self, command, project, rows, *options, executable = None, script = 'bib'):
        ''' runs ./bib command (or a compatibility script) on a configuration
            file of rows; the simulator is $BIB_EXEC unless executable is given '''
        config = os.path.join(self.tmp, 'config.csv')
        write_config(config, rows)
        env = dict(os.environ, MPLBACKEND = 'Agg')
        env['BIB_EXEC'] = executable or BIB_EXEC or os.path.join(self.tmp, 'no-simulator')
        arguments = ([command] if script == 'bib' else []) + ['--project', project, '--config', config]
        return subprocess.run([sys.executable, os.path.join(ROOT, script)] + arguments + list(options),
                              stdout = subprocess.PIPE, stderr = subprocess.PIPE, cwd = self.tmp, env = env)


def data_dir(project, row):
    return Config.from_row(row).directory(os.path.join(project, 'data'))


def analysis_file(project, row):
    return Config.from_row(row).analysis_file(os.path.join(project, 'analyses'))


def samples(project, row):
    ''' a chain's samples as csv lines (ID, then volumes), whatever the
        format of its files; empty if it has none '''
    ids, volumes = load_chain(data_dir(project, row))
    return ''.join(','.join(str(v) for v in [i] + list(sample)) + '\n' for i, sample in zip(ids, volumes))


def data_files(project, row):
    return sorted(os.path.basename(p) for p in glob.glob(os.path.join(data_dir(project, row), '*'))
                  if not p.endswith(SEEDS_FILE))


def seeds(project, row):
    with open(os.path.join(data_dir(project, row), SEEDS_FILE)) as f:
        return list(csv.DictReader(f, delimiter = '\t'))
