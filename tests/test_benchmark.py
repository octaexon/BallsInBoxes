''' tools/benchmark.py: its options, and a short run with several chains '''

import argparse
import contextlib
import importlib.util
import io
import os
import shutil
import unittest

from helpers import BIB_EXEC, ROOT, needs_exec

spec = importlib.util.spec_from_file_location('benchmark', os.path.join(ROOT, 'tools', 'benchmark.py'))
benchmark = importlib.util.module_from_spec(spec)
spec.loader.exec_module(benchmark)


class TestOptions(unittest.TestCase):

    def test_chain_count_numbers(self):
        self.assertEqual(benchmark.chain_count('1'), 1)
        self.assertEqual(benchmark.chain_count('12'), 12)
        for bad in ('0', '-2', '1.5', 'some'):
            with self.assertRaises(argparse.ArgumentTypeError):
                benchmark.chain_count(bad)

    def test_chain_count_all_and_cores(self):
        processors = len(benchmark.usable_processors())
        self.assertEqual(benchmark.chain_count('all'), processors)
        cores = benchmark.chain_count('cores')
        self.assertGreaterEqual(cores, 1)
        self.assertLessEqual(cores, processors)

    def test_price_must_be_positive(self):
        self.assertEqual(benchmark.positive_float('0.0952'), 0.0952)
        for bad in ('0', '-1', 'nan', 'euro'):
            with self.assertRaises(argparse.ArgumentTypeError):
                benchmark.positive_float(bad)

    def test_moves_line(self):
        # one chain, no price: nanoseconds per move only, as before --chains
        self.assertEqual(benchmark.moves_line('correlated', 0.2, 40_000_000, 1, None).split(),
                         ['correlated', '5.0', 'ns', 'per', 'move'])
        # 4 chains of 10^9 moves in 10 s: 400 M moves/s; 10^12 moves take 2500 s,
        # which at 3.6 per hour cost 2.5
        line = benchmark.moves_line('localized', 10, 10 ** 9, 4, 3.6)
        self.assertIn('10.0 ns per move per chain', line)
        self.assertIn('400.0 M moves/s', line)
        self.assertIn('2.5000 per 10^12 moves', line)


@needs_exec
class TestRun(unittest.TestCase):

    def test_several_chains_with_price(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            benchmark.main(['--simulator', BIB_EXEC, '--repeats', '1', '--moves', '20000',
                            '--chains', '3', '--price', '0.1', '--skip-io'])
        lines = out.getvalue().splitlines()
        self.assertTrue(lines[0].startswith('machine: '))
        self.assertIn('20,000 per chain per point, 3 chains at once', lines[1])
        for line, (name, _, _) in zip(lines[2:5], benchmark.POINTS):
            self.assertEqual(line.split()[0], name)
            self.assertIn('per 10^12 moves', line)
        self.assertEqual(lines[5].split()[0], 'mean')
        self.assertEqual(len(lines), 6)


class TestFailure(unittest.TestCase):

    def test_failing_simulator(self):
        with self.assertRaisesRegex(RuntimeError, '2 of 2 simulator runs failed'):
            with contextlib.redirect_stdout(io.StringIO()):
                benchmark.main(['--simulator', shutil.which('false'), '--repeats', '1', '--moves', '10',
                                '--chains', '2', '--skip-io'])


if __name__ == '__main__':
    unittest.main()
