''' tests for bibtools.config: configuration rows '''

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from helpers import ROW
from bibtools.config import Config, ConfigError


class TestColumns(unittest.TestCase):

    def test_required_columns(self):
        config = Config.from_row(ROW)
        self.assertEqual((config.volume, config.time, config.period, config.burn, config.x, config.y, config.batch),
                         (200, 10, 20, 50, 0.5, 0.5, 400))

    def test_missing_required_columns_all_named(self):
        row = {k: v for k, v in ROW.items() if k not in ('volume', 'batch')}
        with self.assertRaisesRegex(ConfigError, r'missing required parameter\(s\): volume, batch'):
            Config.from_row(row)

    def test_optional_defaults(self):
        config = Config.from_row(ROW)
        self.assertEqual((config.rng_seed, config.auto, config.max_batch), (None, False, None))
        self.assertEqual((config.minimum_volume, config.matrix_dimension, config.save_interval), (1, 2000, 100000))

    def test_optional_columns_read_independently(self):
        # minimum_volume is omitted; the columns after it must still be read
        config = Config.from_row(dict(ROW, matrix_dimension = '300', save_interval = '7'))
        self.assertEqual((config.matrix_dimension, config.save_interval), (300, 7))

    def test_empty_cells_are_absent(self):
        # a file mixing rows with and without optional values has empty
        # cells; they used to make the whole row fail
        config = Config.from_row(dict(ROW, rng_seed = '', auto = ' ', max_batch = ''))
        self.assertEqual((config.rng_seed, config.auto, config.max_batch), (None, False, None))
        with self.assertRaisesRegex(ConfigError, 'missing required parameter\\(s\\): y'):
            Config.from_row(dict(ROW, y = ''))

    def test_unknown_columns_ignored(self):
        self.assertEqual(Config.from_row(dict(ROW, comment = 'first try')), Config.from_row(ROW))

    def test_auto(self):
        self.assertTrue(Config.from_row(dict(ROW, auto = '1')).auto)
        self.assertFalse(Config.from_row(dict(ROW, auto = '0')).auto)

    def test_invalid_values(self):
        for column, value, message in (('volume', 'lots', 'volume must be an integer'),
                                       ('x', 'big', 'x must be a number'),
                                       ('time', '2', 'time must be at least 3'),
                                       ('volume', '9', 'volume must be at least time x minimum_volume'),
                                       ('burn', '0', 'burn must be at least 1'),
                                       ('batch', '0', 'batch must be at least 1'),
                                       ('max_batch', '10', 'max_batch must be at least batch'),
                                       ('rng_seed', '-1', 'rng_seed must not be negative'),
                                       ('format', 'json', 'format must be binary or csv')):
            with self.subTest(column = column, value = value):
                with self.assertRaisesRegex(ConfigError, message):
                    Config.from_row(dict(ROW, **{column: value}))

    def test_format(self):
        self.assertEqual(Config.from_row(ROW).format, 'binary')
        self.assertEqual(Config.from_row(dict(ROW, format = 'csv')).format, 'csv')

    def test_max_samples(self):
        self.assertEqual(Config.from_row(ROW).max_samples(), 100 * 400)
        self.assertEqual(Config.from_row(dict(ROW, max_batch = '999')).max_samples(), 999)


class TestNames(unittest.TestCase):
    ''' directory names and chain identities must match those of existing
        projects, and of the seeds already derived from them '''

    def test_directories(self):
        config = Config.from_row(dict(ROW, x = '-1', y = '7'))
        self.assertEqual(config.directory('data'), os.path.join('data', 'V_200_T_10_P_20_B_50', 'X_-1.0_Y_7.0'))
        self.assertEqual(config.directory('data', burn = 10), os.path.join('data', 'V_200_T_10_P_20_B_10', 'X_-1.0_Y_7.0'))
        self.assertEqual(config.analysis_file('analyses'),
                         os.path.join('analyses', 'V_200_T_10_P_20_B_50', 'X_-1.0_Y_7.0', 'S_400.csv'))

    def test_chain_identity_and_key(self):
        config = Config.from_row(ROW)
        self.assertEqual(config.chain_identity(), 'V_200|T_10|P_20|B_50|X_0.5|Y_0.5')
        # burn-in and batch do not change the chain
        self.assertEqual(config.chain_key(), Config.from_row(dict(ROW, burn = '9', batch = '7')).chain_key())
        self.assertNotEqual(config.chain_key(), Config.from_row(dict(ROW, y = '0.6')).chain_key())


if __name__ == '__main__':
    unittest.main()
