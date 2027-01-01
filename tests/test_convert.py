''' tests for converting chains between formats (bib convert) '''

import filecmp
import os
import shutil
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from helpers import ROW, TempDirTest, data_dir, data_files, needs_exec, samples
from test_data import write_samples
from bibtools.data import DataError, convert_chain, load_chain, read_file, write_binary


def chain_state(directory):
    ids, volumes = load_chain(directory)
    return ids.tolist(), volumes.tolist()


class TestConvertChain(TempDirTest):

    def setUp(self):
        super().setUp()
        self.chain = os.path.join(self.tmp, 'chain')
        os.mkdir(self.chain)

    def files(self):
        return sorted(os.listdir(self.chain))

    def test_round_trip(self):
        write_samples(self.chain, '000000000001.csv', 1, 10)
        write_samples(self.chain, '000000000011.csv', 11, 5)
        with open(os.path.join(self.chain, 'seeds.tsv'), 'w') as f:
            f.write('first_sample_id\n1\n')
        original = os.path.join(self.tmp, 'original')
        shutil.copytree(self.chain, original)
        state = chain_state(self.chain)

        files, before, after = convert_chain(self.chain, 'binary')
        self.assertEqual(files, 2)
        self.assertGreater(before, 0)
        self.assertEqual(self.files(), ['000000000001.bin.gz', '000000000011.bin.gz', 'seeds.tsv'])
        self.assertEqual(chain_state(self.chain), state)

        # converting again changes nothing
        self.assertEqual(convert_chain(self.chain, 'binary')[0], 0)

        # and back: the same files as before, byte for byte
        self.assertEqual(convert_chain(self.chain, 'csv')[0], 2)
        comparison = filecmp.dircmp(self.chain, original)
        self.assertEqual((comparison.left_only, comparison.right_only, comparison.diff_files), ([], [], []))

    def test_timestamp_names_and_gaps(self):
        # old names; the second file's IDs have a gap: one binary file per run
        write_samples(self.chain, '2016_Nov_30__23_59_58.csv', 1, 5)
        write_samples(self.chain, '2016_Dec_01__00_00_03.csv', 6, 3)
        with open(os.path.join(self.chain, '2016_Dec_01__00_00_03.csv'), 'a') as f:
            f.write('20,20,20,20\n21,21,21,21\n')
        state = chain_state(self.chain)

        self.assertEqual(convert_chain(self.chain, 'binary')[0], 2)
        self.assertEqual(self.files(), ['000000000001.bin.gz', '000000000006.bin.gz', '000000000020.bin.gz'])
        self.assertEqual(chain_state(self.chain), state)

    def test_wide_volumes(self):
        with open(os.path.join(self.chain, '000000000001.csv'), 'w') as f:
            f.write('1,70000,1,100000\n2,1,170000,1\n')
        state = chain_state(self.chain)
        convert_chain(self.chain, 'binary')
        self.assertEqual(chain_state(self.chain), state)

    def test_interrupted_conversion_resumes(self):
        # the binary file was written, but the csv file not yet removed
        write_samples(self.chain, '000000000001.csv', 1, 5)
        write_binary(os.path.join(self.chain, '000000000001.bin.gz'), 1, read_file(os.path.join(self.chain, '000000000001.csv'))[:, 1:])
        with self.assertRaisesRegex(DataError, 'duplicate'):
            load_chain(self.chain)

        self.assertEqual(convert_chain(self.chain, 'binary')[0], 1)
        self.assertEqual(self.files(), ['000000000001.bin.gz'])
        self.assertEqual(chain_state(self.chain)[0], [1, 2, 3, 4, 5])

    def test_conflicting_files_kept(self):
        write_samples(self.chain, '000000000001.csv', 1, 5)
        write_binary(os.path.join(self.chain, '000000000001.bin.gz'), 1, [[9, 9, 9]] * 5)
        with self.assertRaisesRegex(DataError, 'hold different samples'):
            convert_chain(self.chain, 'binary')
        self.assertEqual(self.files(), ['000000000001.bin.gz', '000000000001.csv'])


@needs_exec
class TestConvertCommand(TempDirTest):

    def test_convert_project(self):
        project = self.project('p')
        row = dict(ROW, rng_seed = '6', format = 'csv')
        rows = [row, dict(row, batch = '500')]      # one chain, listed twice
        self.assertEqual(self.run_command('simulate', project, rows).returncode, 0)
        before = samples(project, row)

        result = self.run_command('convert', project, rows)
        self.assertEqual(result.returncode, 0, result.stderr.decode())
        self.assertIn(b'converted 3 files', result.stderr)
        self.assertEqual(data_files(project, row), ['000000000001.bin.gz', '000000000002.bin.gz', '000000000401.bin.gz'])
        self.assertEqual(samples(project, row), before)

        # the converted chain analyses and resumes as before
        self.assertEqual(self.run_command('analyse', project, rows).returncode, 0)
        result = self.run_command('convert', project, rows, '--to', 'csv')
        self.assertEqual(result.returncode, 0, result.stderr.decode())
        self.assertEqual(samples(project, row), before)

    def test_failure_reported(self):
        project = self.project('p')
        directory = data_dir(project, ROW)
        os.makedirs(directory)
        write_samples(directory, '000000000001.csv', 1, 5)
        write_binary(os.path.join(directory, '000000000001.bin.gz'), 1, [[9, 9, 9]] * 5)
        result = self.run_command('convert', project, [ROW])
        self.assertEqual(result.returncode, 1)
        self.assertIn(b'hold different samples', result.stderr)


if __name__ == '__main__':
    unittest.main()
