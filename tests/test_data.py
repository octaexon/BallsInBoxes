''' tests for bibtools.data: reading chains in order '''

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from helpers import TempDirTest
from bibtools.data import DataError, load_chain, last_sample


def write_samples(path, name, first_id, count, slices = 3):
    ''' write `count` samples with consecutive IDs; each slice holds the ID '''
    with open(os.path.join(path, name), 'w') as f:
        for sample_id in range(first_id, first_id + count):
            f.write(','.join([str(sample_id)] + [str(sample_id)] * slices) + '\n')


class TestSampleOrder(TempDirTest):

    def setUp(self):
        super().setUp()
        # a chain spanning a month boundary, under the old timestamp names:
        # lexicographically '2016_Dec' < '2016_Nov', so the later file sorts first
        write_samples(self.tmp, '2016_Nov_30__23_59_58.csv', 1, 5)
        write_samples(self.tmp, '2016_Dec_01__00_00_03.csv', 6, 5)
        write_samples(self.tmp, '2017_Jan_02__10_00_00.csv', 11, 5)

    def test_samples_in_chain_order(self):
        ids, samples = load_chain(self.tmp)
        self.assertEqual(ids.tolist(), list(range(1, 16)))
        # slice values equal the IDs
        self.assertEqual(samples[:, 0].tolist(), list(range(1, 16)))
        self.assertEqual(samples.shape, (15, 3))

    def test_last_sample(self):
        self.assertEqual(last_sample(self.tmp), (15, [15, 15, 15]))

    def test_new_id_names_mix_with_old_names(self):
        # resuming an old chain with the new writer adds ID-named files
        write_samples(self.tmp, '000000000016.csv', 16, 4)
        ids, _ = load_chain(self.tmp)
        self.assertEqual(ids.tolist(), list(range(1, 20)))
        self.assertEqual(last_sample(self.tmp)[0], 19)


class TestChainFiles(TempDirTest):

    def test_id_named_files_last_sample_from_last_file(self):
        write_samples(self.tmp, '000000000001.csv', 1, 10)
        write_samples(self.tmp, '000000000011.csv', 11, 3)
        self.assertEqual(last_sample(self.tmp), (13, [13, 13, 13]))

    def test_empty_and_absent(self):
        ids, samples = load_chain(os.path.join(self.tmp, 'absent'))
        self.assertEqual((ids.size, samples.size), (0, 0))
        self.assertIsNone(last_sample(self.tmp))

    def test_single_sample_file(self):
        write_samples(self.tmp, '000000000001.csv', 1, 1, slices = 4)
        ids, samples = load_chain(self.tmp)
        self.assertEqual(samples.shape, (1, 4))

    def test_duplicate_ids(self):
        write_samples(self.tmp, 'a.csv', 1, 5)
        write_samples(self.tmp, 'b.csv', 5, 5)
        with self.assertRaisesRegex(DataError, 'duplicate'):
            load_chain(self.tmp)

    def test_invalid_entries(self):
        with open(os.path.join(self.tmp, 'a.csv'), 'w') as f:
            f.write('1,2,3\n2,x,4\n')
        with self.assertRaisesRegex(DataError, 'invalid entries'):
            load_chain(self.tmp)

    def test_ragged_rows(self):
        with open(os.path.join(self.tmp, 'a.csv'), 'w') as f:
            f.write('1,2,3\n2,3,4,5\n')
        with self.assertRaisesRegex(DataError, 'different lengths'):
            load_chain(self.tmp)

    def test_different_widths(self):
        write_samples(self.tmp, 'a.csv', 1, 2, slices = 3)
        write_samples(self.tmp, 'b.csv', 3, 2, slices = 4)
        with self.assertRaisesRegex(DataError, 'different numbers of slices'):
            load_chain(self.tmp)

    def test_seeds_file_ignored(self):
        write_samples(self.tmp, '000000000001.csv', 1, 3)
        with open(os.path.join(self.tmp, 'seeds.tsv'), 'w') as f:
            f.write('first_sample_id\tsamples\n1\t3\n')
        self.assertEqual(len(load_chain(self.tmp)[0]), 3)


if __name__ == '__main__':
    unittest.main()
