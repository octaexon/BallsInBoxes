''' regression tests for bibtools.data

    run by tests/run_tests, or from the repository root:
        python3 -m unittest discover -s tests
'''

import os
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))

from bibtools.data import Data


def write_samples(path, name, first_id, count, slices = 3):
    ''' write `count` samples with consecutive IDs; each slice holds the ID '''
    with open(os.path.join(path, name), 'w') as f:
        for sample_id in range(first_id, first_id + count):
            f.write(','.join([str(sample_id)] + [str(sample_id)] * slices) + '\n')


class TestSampleOrder(unittest.TestCase):

    def setUp(self):
        self.path = tempfile.mkdtemp()
        # a chain spanning a month boundary, under the old timestamp names:
        # lexicographically '2016_Dec' < '2016_Nov', so the later file sorts first
        write_samples(self.path, '2016_Nov_30__23_59_58.csv', 1, 5)
        write_samples(self.path, '2016_Dec_01__00_00_03.csv', 6, 5)
        write_samples(self.path, '2017_Jan_02__10_00_00.csv', 11, 5)

    def tearDown(self):
        shutil.rmtree(self.path)

    def test_samples_in_chain_order(self):
        data = Data()
        data.load_all_csv(self.path)
        self.assertEqual(data.samples[:, 0].tolist(), list(range(1, 16)))

    def test_batch_takes_earliest_samples(self):
        data = Data()
        data.load_nonindexed_samples(self.path, 7)
        # IDs are dropped; slice values equal the IDs, so check those
        self.assertEqual(data.samples[:, 0].tolist(), list(range(1, 8)))

    def test_last_sample(self):
        data = Data()
        self.assertEqual(data.last_indexed_sample(self.path)[0], 15)

    def test_new_id_names_mix_with_old_names(self):
        # resuming an old chain with the new writer adds ID-named files
        write_samples(self.path, '000000000016.csv', 16, 4)
        data = Data()
        data.load_all_csv(self.path)
        self.assertEqual(data.samples[:, 0].tolist(), list(range(1, 20)))


if __name__ == '__main__':
    unittest.main()
