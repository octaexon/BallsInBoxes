''' tests for bibtools.data: reading chains in order '''

import gzip
import os
import struct
import sys
import unittest

import numpy as np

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


def write_binary(path, name, first_id, volumes, width = 2):
    ''' a binary sample file (src/writer.h) holding rows of volumes '''
    volumes = np.asarray(volumes)
    header = struct.pack('<4sIIIQQ', b'BIBS', 1, volumes.shape[1], width, first_id, len(volumes))
    body = volumes.astype('<u2' if width == 2 else '<u4').tobytes()
    with open(os.path.join(path, name), 'wb') as f:
        f.write(gzip.compress(header + body))


class TestBinaryFiles(TempDirTest):

    def test_read(self):
        write_binary(self.tmp, '000000000001.bin.gz', 1, [[1, 2, 3], [4, 5, 6]])
        ids, samples = load_chain(self.tmp)
        self.assertEqual(ids.tolist(), [1, 2])
        self.assertEqual(samples.tolist(), [[1, 2, 3], [4, 5, 6]])
        self.assertEqual(last_sample(self.tmp), (2, [4, 5, 6]))

    def test_wide_volumes(self):
        write_binary(self.tmp, '000000000001.bin.gz', 1, [[70000, 1, 100000]], width = 4)
        self.assertEqual(load_chain(self.tmp)[1].tolist(), [[70000, 1, 100000]])

    def test_mixed_with_csv(self):
        write_samples(self.tmp, '000000000001.csv', 1, 3)
        write_binary(self.tmp, '000000000004.bin.gz', 4, [[4, 4, 4], [5, 5, 5]])
        ids, samples = load_chain(self.tmp)
        self.assertEqual(ids.tolist(), [1, 2, 3, 4, 5])
        self.assertEqual(samples[:, 0].tolist(), [1, 2, 3, 4, 5])
        self.assertEqual(last_sample(self.tmp), (5, [5, 5, 5]))

    def test_damaged_files(self):
        write_binary(self.tmp, '000000000001.bin.gz', 1, [[1, 2, 3], [4, 5, 6]])
        path = os.path.join(self.tmp, '000000000001.bin.gz')
        with open(path, 'rb') as f:
            data = gzip.decompress(f.read())
        for damaged, message in ((data[:-2], 'truncated'), (data[:10], 'truncated'),
                                 (b'XXXX' + data[4:], 'not a sample file'), (None, 'unreadable')):
            with open(path, 'wb') as f:
                f.write(b'not gzip at all' if damaged is None else gzip.compress(damaged))
            with self.subTest(message = message):
                with self.assertRaisesRegex(DataError, message):
                    load_chain(self.tmp)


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
