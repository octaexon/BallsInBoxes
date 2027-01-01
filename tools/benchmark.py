#!/usr/bin/env python3
''' a fixed benchmark of the simulator and of reading its data

    usage: tools/benchmark.py [--simulator bin/bib3d] [--repeats 3]

    Measures, at the paper's system size (volume 4000, 80 slices):
      - nanoseconds per attempted move at three points of the phase diagram,
        with samples rare enough that writing them costs nothing;
      - writing and reading a chain of 100,000 samples in each format.
    Each timing is the best of --repeats runs. Compare runs on the same
    machine only.
'''

import argparse
import os
import platform
import subprocess
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

# points of the phase diagram: (name, x, y)
POINTS = (('correlated', '1.5', '7.0'), ('localized', '-1.0', '2.0'), ('antiferromagnetic', '0.5', '-5.0'))
SYSTEM = ['--volume', '4000', '--slices', '80']
MOVES = 40_000_000
CHAIN_SAMPLES = 100_000


def best_time(function, repeats):
    best = float('inf')
    for repeat in range(repeats):
        start = time.perf_counter()
        function(repeat)
        best = min(best, time.perf_counter() - start)
    return best


def simulate(simulator, output, x, y, period, samples, seed, fmt = 'binary'):
    subprocess.run([simulator] + SYSTEM + ['--x', x, '--y', y, '--period', str(period), '--samples', str(samples),
                    '--seed', str(seed), '--output', output, '--format', fmt], check = True)


def main():
    parser = argparse.ArgumentParser(description = 'benchmark the simulator and data reading')
    parser.add_argument('--simulator', default = os.path.join(ROOT, 'bin', 'bib3d'))
    parser.add_argument('--repeats', type = int, default = 3)
    args = parser.parse_args()

    from bibtools.data import load_chain

    print('machine: {} {}, {}'.format(platform.system(), platform.machine(), platform.processor() or ''))
    print('moves ({:,} per point, volume 4000, 80 slices):'.format(MOVES))
    for name, x, y in POINTS:
        with tempfile.TemporaryDirectory() as out:
            seconds = best_time(lambda r: simulate(args.simulator, out, x, y, MOVES // 10, 10, r + 1), args.repeats)
        print('  {:<18} {:6.1f} ns per move'.format(name, seconds * 1e9 / MOVES))

    print('a chain of {:,} samples, one every 400 moves:'.format(CHAIN_SAMPLES))
    for fmt in ('csv', 'binary'):
        with tempfile.TemporaryDirectory() as out:
            def write(repeat):
                for f in os.listdir(out):
                    os.remove(os.path.join(out, f))
                simulate(args.simulator, out, '1.5', '7.0', 400, CHAIN_SAMPLES, 1, fmt)
            written = best_time(write, args.repeats)
            size = sum(os.path.getsize(os.path.join(out, f)) for f in os.listdir(out))
            read = best_time(lambda r: load_chain(out), args.repeats)
        print('  {:<7} simulate and write {:5.2f} s, {:5.1f} MB, read {:6.3f} s'.format(fmt, written, size / 1e6, read))


if __name__ == '__main__':
    main()
