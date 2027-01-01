#!/usr/bin/env python3
''' a fixed benchmark of the simulator and of reading its data

    usage: tools/benchmark.py [--simulator bin/bib3d] [--repeats 3]
                              [--chains N|all|cores] [--moves M] [--price EUR]
                              [--skip-io]

    Measures, at the paper's system size (volume 4000, 80 slices):
      - nanoseconds per attempted move at three points of the phase diagram,
        with samples rare enough that writing them costs nothing;
      - writing and reading a chain of 100,000 samples in each format.
    Each timing is the best of --repeats runs. Compare runs on the same
    machine only.

    With --chains, each point runs that many chains at once, one process
    each, to measure the whole machine's throughput: `all` is one chain per
    processor the benchmark may use, `cores` one per physical core (half as
    many on machines with two hardware threads per core). With --price, the
    machine's price per hour, it also reports the cost of 10^12 moves (about
    two hours of one Apple M4 core), in the price's currency.
'''

import argparse
import glob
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
# samples per point in the moves benchmark: few enough that writing them costs nothing
SAMPLES = 10


def best_time(function, repeats):
    best = float('inf')
    for repeat in range(repeats):
        start = time.perf_counter()
        function(repeat)
        best = min(best, time.perf_counter() - start)
    return best


def simulator_command(simulator, output, x, y, period, samples, seed, fmt = 'binary'):
    return [simulator] + SYSTEM + ['--x', x, '--y', y, '--period', str(period), '--samples', str(samples),
                                   '--seed', str(seed), '--output', output, '--format', fmt]


def simulate(simulator, output, x, y, period, samples, seed, fmt = 'binary'):
    subprocess.run(simulator_command(simulator, output, x, y, period, samples, seed, fmt), check = True)


def simulate_together(simulator, outputs, x, y, period, samples, first_seed):
    ''' runs one chain into each of outputs at once, with seeds first_seed, first_seed + 1, ... '''
    processes = [subprocess.Popen(simulator_command(simulator, output, x, y, period, samples, first_seed + i))
                 for i, output in enumerate(outputs)]
    failed = sum(p.wait() != 0 for p in processes)
    if failed:
        raise RuntimeError('{} of {} simulator runs failed'.format(failed, len(processes)))


def usable_processors():
    ''' the processors this process may run on '''
    if hasattr(os, 'sched_getaffinity'):
        return sorted(os.sched_getaffinity(0))
    return list(range(os.cpu_count() or 1))


def physical_cores():
    ''' the number of physical cores among the usable processors '''
    if sys.platform.startswith('linux'):
        cores = set()
        for cpu in usable_processors():
            topology = '/sys/devices/system/cpu/cpu{}/topology/'.format(cpu)
            try:
                with open(topology + 'physical_package_id') as f:
                    package = f.read().strip()
                with open(topology + 'core_id') as f:
                    core = f.read().strip()
            except OSError:
                return len(usable_processors())
            cores.add((package, core))
        return len(cores)
    if sys.platform == 'darwin':
        result = subprocess.run(['sysctl', '-n', 'hw.physicalcpu'], capture_output = True, text = True)
        if result.returncode == 0 and result.stdout.strip().isdigit():
            return int(result.stdout)
    return len(usable_processors())


def chain_count(text):
    ''' --chains: a positive integer, `all` (one per processor) or `cores` (one per physical core) '''
    if text == 'all':
        return len(usable_processors())
    if text == 'cores':
        return physical_cores()
    try:
        chains = int(text)
    except ValueError:
        chains = 0
    if chains < 1:
        raise argparse.ArgumentTypeError('expected a positive integer, all or cores, not {!r}'.format(text))
    return chains


def positive_int(text):
    try:
        value = int(text)
    except ValueError:
        value = 0
    if value < 1:
        raise argparse.ArgumentTypeError('expected a positive integer, not {!r}'.format(text))
    return value


def positive_float(text):
    try:
        value = float(text)
    except ValueError:
        value = 0
    if not value > 0:
        raise argparse.ArgumentTypeError('expected a positive number, not {!r}'.format(text))
    return value


def processor_name():
    ''' the processor model, as well as the platform can tell '''
    if sys.platform.startswith('linux'):
        try:
            with open('/proc/cpuinfo') as f:
                for line in f:
                    if line.startswith('model name') or line.startswith('Model'):
                        return line.split(':', 1)[1].strip()
        except OSError:
            pass
    if sys.platform == 'darwin':
        result = subprocess.run(['sysctl', '-n', 'machdep.cpu.brand_string'], capture_output = True, text = True)
        if result.returncode == 0:
            return result.stdout.strip()
    return platform.processor()


def moves_line(name, seconds, moves, chains, price):
    ''' one point's result: ns per move, then throughput and cost when they add anything '''
    line = '  {:<18} {:6.1f} ns per move'.format(name, seconds * 1e9 / moves)
    if chains > 1 or price:
        throughput = chains * moves / seconds
        line += ' per chain, {:7.1f} M moves/s'.format(throughput / 1e6)
        if price:
            line += ', {:.4f} per 10^12 moves'.format(price / 3600 * 1e12 / throughput)
    return line


def main(argv = None):
    parser = argparse.ArgumentParser(description = 'benchmark the simulator and data reading')
    parser.add_argument('--simulator', default = os.path.join(ROOT, 'bin', 'bib3d'))
    parser.add_argument('--repeats', type = positive_int, default = 3)
    parser.add_argument('--chains', type = chain_count, default = '1',
                        help = 'chains run at once at each point: a number, all or cores (default 1)')
    parser.add_argument('--moves', type = positive_int, default = MOVES,
                        help = 'moves per chain at each point (default {:,})'.format(MOVES))
    parser.add_argument('--price', type = positive_float,
                        help = "the machine's price per hour, to report the cost of 10^12 moves")
    parser.add_argument('--skip-io', action = 'store_true', help = 'skip writing and reading a long chain')
    args = parser.parse_args(argv)
    # each sample is taken after period moves
    period = max(1, args.moves // SAMPLES)
    moves = period * SAMPLES

    from bibtools.data import load_chain

    print('machine: {} {}, {}; {} processors, {} physical cores'.format(
        platform.system(), platform.machine(), processor_name(), len(usable_processors()), physical_cores()))
    print('moves ({:,} per chain per point, {} chain{} at once, volume 4000, 80 slices):'.format(
        moves, args.chains, '' if args.chains == 1 else 's'))
    costs = []
    for name, x, y in POINTS:
        with tempfile.TemporaryDirectory() as out:
            outputs = [os.path.join(out, str(i)) for i in range(args.chains)]

            def run(repeat):
                for output in outputs:
                    os.makedirs(output, exist_ok = True)
                    for f in glob.glob(os.path.join(output, '*')):
                        os.remove(f)
                simulate_together(args.simulator, outputs, x, y, period, SAMPLES, repeat * args.chains + 1)
            seconds = best_time(run, args.repeats)
        print(moves_line(name, seconds, moves, args.chains, args.price))
        if args.price:
            costs.append(args.price / 3600 * seconds * 1e12 / (args.chains * moves))
    if costs:
        print('  {:<18} {:.4f} per 10^12 moves, the mean of the three points'.format('mean', sum(costs) / len(costs)))

    if args.skip_io:
        return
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
