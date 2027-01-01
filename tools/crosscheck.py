#!/usr/bin/env python3
''' checks that two simulators sample the same distribution

    usage: tools/crosscheck.py --reference OLD_BIB3D [--candidate bin/bib3d]
                               [--chains 16] [--first-seed 7] [--points NAME ...]
                               [--jobs N]

    For changes that alter the random stream, such as a new random number
    generator, where outputs cannot be compared exactly. At three points of
    the phase diagram (the paper's system size, volume 4000 and 80 slices),
    runs --chains independent chains with each simulator from random starts
    under one protocol, and compares the chain averages of four observables
    between the two: gamma, sigma and delta as the analysis defines them, and
    the largest slice's share of the volume. The protocol is the same for
    both, so the averages must agree in distribution whether or not the
    chains have equilibrated. Each difference is given in units of its
    standard error, from the scatter between chains; the check fails if any
    exceeds 4.
'''

import argparse
import math
import os
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

POINTS = (('correlated', '1.5', '7.0'), ('localized', '-1.0', '2.0'), ('antiferromagnetic', '0.5', '-5.0'))
SYSTEM = ['--volume', '4000', '--slices', '80']
BURN_MOVES = 20_000_000
PERIOD = 4000
SAMPLES = 4000
LIMIT = 4.0


def chain_averages(simulator, x, y, seed):
    ''' one chain: burn-in, then SAMPLES samples; the observables' averages '''
    from bibtools.analysis import observable_samples
    from bibtools.data import last_sample, load_chain

    with tempfile.TemporaryDirectory() as burn, tempfile.TemporaryDirectory() as out:
        common = [simulator] + SYSTEM + ['--x', x, '--y', y, '--format', 'csv']
        subprocess.run(common + ['--period', str(BURN_MOVES), '--samples', '1', '--seed', str(seed),
                                 '--output', burn], check = True)
        _, start = last_sample(burn)
        subprocess.run(common + ['--period', str(PERIOD), '--samples', str(SAMPLES), '--seed', str(seed + 1),
                                 '--output', out, '--start', ','.join(map(str, start)), '--start-id', '1'],
                       check = True)
        samples = load_chain(out)[1]
    gamma, sigma, delta = observable_samples(samples)
    largest = samples.max(axis = 1) / samples[0].sum()
    return [1 - gamma.mean(), sigma.mean(), 1 - delta.mean(), largest.mean()]


def main():
    parser = argparse.ArgumentParser(description = 'check that two simulators sample the same distribution')
    parser.add_argument('--reference', required = True, help = 'the simulator to compare against')
    parser.add_argument('--candidate', default = os.path.join(ROOT, 'bin', 'bib3d'))
    parser.add_argument('--chains', type = int, default = 16)
    parser.add_argument('--first-seed', type = int, default = 7, help = 'change it for independent repeats')
    parser.add_argument('--points', nargs = '+', choices = [p[0] for p in POINTS], default = [p[0] for p in POINTS])
    parser.add_argument('--jobs', type = int, default = os.cpu_count())
    args = parser.parse_args()

    names = ('gamma', 'sigma', 'delta', 'largest')
    worst = 0.0
    with ThreadPoolExecutor(max_workers = args.jobs) as pool:
        for point, x, y in (p for p in POINTS if p[0] in args.points):
            results = {}
            for label, simulator in (('reference', args.reference), ('candidate', args.candidate)):
                seeds = [1000 * c + args.first_seed for c in range(args.chains)]
                results[label] = np.array(list(pool.map(lambda s: chain_averages(simulator, x, y, s), seeds)))
            print('{} (x = {}, y = {}), {} chains each:'.format(point, x, y, args.chains))
            for k, name in enumerate(names):
                a, b = results['reference'][:, k], results['candidate'][:, k]
                error = math.sqrt(a.var(ddof = 1) / len(a) + b.var(ddof = 1) / len(b))
                z = (b.mean() - a.mean()) / error if error > 0 else 0.0
                worst = max(worst, abs(z))
                print('  {:<8} reference {:.6f} +- {:.6f}   candidate {:.6f} +- {:.6f}   difference {:+.1f} sigma'
                      .format(name, a.mean(), a.std(ddof = 1) / math.sqrt(len(a)),
                              b.mean(), b.std(ddof = 1) / math.sqrt(len(b)), z))
    print('largest difference {:.1f} sigma: {}'.format(worst, 'PASS' if worst <= LIMIT else 'FAIL'))
    return 0 if worst <= LIMIT else 1


if __name__ == '__main__':
    sys.exit(main())
