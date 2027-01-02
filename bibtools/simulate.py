''' runs the simulator, bin/bib3d, to build each configuration's chain

    A chain's first sample, ID 1, is its configuration after the burn-in;
    the rest follow at intervals of period moves. A chain is built from, in
    order of preference:
      1. its own data: it is extended from its last sample;
      2. the chain of the same volume, slices, period and point with the
         longest shorter burn-in: its last sample is burned in the rest of
         the way;
      3. its start (bibtools.starts; by default a random configuration),
         burned in for burn periods.
    With auto, the chain is then extended until it is long enough for its own
    autocorrelation time (bibtools.autoburn), or reaches max_batch samples.

    Every run of the simulator has its own seed, recorded in the data
    directory's seeds file; with rng_seed, the seed is derived from rng_seed,
    the chain and the run's first sample, so the same configuration file
    reproduces the same data.

    An interrupted run (a spot VM preempted, or the process killed) loses
    only the samples it had not yet written: the simulator writes each file
    whole, under a .partial name renamed at the end, and at least every
    flush_seconds. Rerunning resumes each chain from its last whole file,
    with no sample lost or repeated; the seeds file records every run as it
    starts, so an interrupted run's row is followed by the row of the run
    that resumed it.
'''

import hashlib
import logging
import math
import functools
import os
import re
import secrets
import subprocess
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime

from bibtools.autoburn import plan
from bibtools.config   import Config, ConfigError
from bibtools.data     import SEEDS_FILE, DataError, last_sample, load_chain
from bibtools.starts   import start_volumes


# with auto, each extension aims this far past the currently estimated need,
# since the estimate of tau usually grows as the chain does
AUTO_OVERSHOOT = 1.25

# by default a run writes its samples at least this often, in seconds, so an
# interruption loses at most this much work
FLUSH_SECONDS = 600

# the simulator version that writes files whole and takes --flush-seconds
FLUSH_VERSION = 3

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class SimulationError(Exception):
    ''' the simulator could not be run, or failed '''


def find_executable():
    ''' the simulator: $BIB_EXEC if set, else bin/bib3d of this repository '''
    return os.environ.get('BIB_EXEC') or os.path.join(ROOT, 'bin', 'bib3d')


def run_seed(config, first_sample_id):
    ''' the seed of the run writing samples from first_sample_id: derived
        from rng_seed if set, else random; in [0, 2**63) '''
    if config.rng_seed is None:
        return secrets.randbits(63)
    material = '|'.join([str(config.rng_seed), config.chain_identity(), str(first_sample_id)])
    return int.from_bytes(hashlib.sha256(material.encode()).digest()[:8], 'big') >> 1


def run_simulator(executable, config, directory, samples, period, start = None, flush_seconds = FLUSH_SECONDS):
    ''' runs the simulator once, appending samples to a chain's directory

        arguments:
        ----------
        samples, period : int
            samples to write, and attempted moves before each
        start : (id, volumes), optional
            the configuration to start from, and its sample ID; the samples
            written are numbered from id + 1. Random if absent, numbered from 1.
        flush_seconds : float
            write the samples at least this often; 0 writes a file only when
            it holds save_interval samples. Ignored by simulators before
            version 3.

        raises:
        -------
        SimulationError
    '''
    first_sample_id = (start[0] if start else 0) + 1
    seed = run_seed(config, first_sample_id)
    command = [executable,
               '--volume', str(config.volume), '--slices', str(config.time), '--period', str(period),
               '--x', str(config.x), '--y', str(config.y), '--samples', str(samples),
               '--min-volume', str(config.minimum_volume), '--per-file', str(config.save_interval), '--format', config.format,
               '--seed', str(seed), '--output', directory]
    if start:
        command += ['--start-id', str(start[0]), '--start', ','.join(str(v) for v in start[1])]
    if flush_seconds and version(executable) >= FLUSH_VERSION:
        command += ['--flush-seconds', str(flush_seconds)]

    try:
        process = subprocess.Popen(command)
    except OSError as err:
        raise SimulationError('unable to run simulator {} ({}); has it been built with make?'
                              .format(executable, err)) from None
    # recorded once the run has started, so that a run interrupted before it
    # ends is recorded too
    try:
        record_run(os.path.join(directory, SEEDS_FILE),
                   [str(first_sample_id), str(samples), str(period), str(seed),
                    '' if config.rng_seed is None else str(config.rng_seed),
                    datetime.now().isoformat(timespec = 'seconds'), generator(executable)])
    except BaseException:
        process.kill()
        process.wait()
        raise
    returncode = process.wait()
    if returncode != 0:
        raise SimulationError('simulator exited with status {}'.format(returncode))


SEEDS_COLUMNS = ['first_sample_id', 'samples', 'period', 'run_seed', 'rng_seed', 'time', 'generator']
# the generator of every simulator before --version: seeds files without a
# generator column were written by it
OLD_GENERATOR = 'mt19937_64'


@functools.lru_cache(maxsize = None)
def simulator_version(executable):
    ''' (version, random number generator) of the simulator, from its
        --version: `bib3d 3 xoshiro256++`. Simulators without --version are
        version 1, with mt19937_64. '''
    try:
        result = subprocess.run([executable, '--version'], capture_output = True, text = True)
    except OSError:
        return 0, 'unknown'
    words = result.stdout.split()
    if result.returncode != 0:
        return 1, OLD_GENERATOR
    if len(words) < 3:
        return 0, 'unknown'
    try:
        number = int(words[1])
    except ValueError:
        number = 0
    return number, words[-1]


def version(executable):
    ''' the simulator's version number; 0 if unknown '''
    return simulator_version(executable)[0]


def generator(executable):
    ''' the simulator's random number generator, as its --version reports it '''
    return simulator_version(executable)[1]


def remove_partial_files(directory):
    ''' removes the sample files an interrupted run left unfinished '''
    for name in os.listdir(directory):
        if name.endswith(('.csv.partial', '.bin.gz.partial')):
            os.remove(os.path.join(directory, name))


def record_run(seeds_file, values):
    ''' appends a run to a seeds file, first adding the generator column to a
        file written before it existed '''
    if os.path.exists(seeds_file):
        with open(seeds_file) as f:
            lines = f.read().splitlines()
        if lines and lines[0].split('\t') == SEEDS_COLUMNS[:-1]:
            with open(seeds_file + '.partial', 'w') as f:
                f.write('\n'.join(['\t'.join(SEEDS_COLUMNS)] + [line + '\t' + OLD_GENERATOR for line in lines[1:]]) + '\n')
            os.replace(seeds_file + '.partial', seeds_file)
    else:
        with open(seeds_file, 'w') as f:
            f.write('\t'.join(SEEDS_COLUMNS) + '\n')
    with open(seeds_file, 'a') as f:
        f.write('\t'.join(values) + '\n')


def shorter_burn_in(config, data_dir):
    ''' the last sample of the same chain with the longest shorter burn-in,
        as (burn, volumes), or None '''
    pattern = re.compile(re.escape(config.parameters_dir(burn = 0)[:-1]) + r'(\d+)$')
    candidates = []
    for name in os.listdir(data_dir):
        match = pattern.match(name)
        if match and int(match.group(1)) < config.burn:
            candidates.append(int(match.group(1)))
    for burn in sorted(candidates, reverse = True):
        try:
            last = last_sample(config.directory(data_dir, burn))
        except (OSError, DataError):
            logging.getLogger(__name__).warning('unusable data of burn-in {}: trying the next'.format(burn))
            continue
        if last:
            return burn, last[1]
    return None


def build_chain(config, executable, data_dir, log, flush_seconds = FLUSH_SECONDS):
    ''' burns in and samples one configuration's chain; raises
        SimulationError, DataError or OSError '''
    directory = config.directory(data_dir)
    os.makedirs(directory, exist_ok = True)
    remove_partial_files(directory)
    run = functools.partial(run_simulator, executable, config, directory, flush_seconds = flush_seconds)

    last = last_sample(directory)
    if last is None:
        seed = shorter_burn_in(config, data_dir)
        if seed is None:
            volumes = start_volumes(config)
            run(1, config.period * config.burn, None if volumes is None else (0, volumes))
        else:
            burn, volumes = seed
            log.info('continuing the burn-in of {} periods'.format(burn))
            run(1, config.period * (config.burn - burn), (0, volumes))
        last = last_sample(directory)

    if last[0] < config.batch:
        run(config.batch - last[0], config.period, last)

    if not config.auto:
        return
    # automatic burn-in and sample count: extend the chain until it is long
    # enough for its own autocorrelation time
    while True:
        _, chain = load_chain(directory)
        p = plan(chain, config.burn, config.batch)
        log.info('auto : {} samples, tau {:.1f}, discarding {}, needs {}'
                 .format(len(chain), p.tau, p.discard, p.needed))
        if p.done:
            return
        if len(chain) >= config.max_samples():
            log.warning('auto : stopping at max_batch = {} samples, short of the {} needed; '
                        'raise max_batch or period'.format(config.max_samples(), p.needed))
            return
        target = min(config.max_samples(), math.ceil(AUTO_OVERSHOOT * p.needed))
        last = last_sample(directory)
        if target <= last[0]:
            # sample IDs with gaps: the chain is shorter than its last ID
            raise DataError('chain of {} samples ends at sample {}'.format(len(chain), last[0]))
        run(target - last[0], config.period, last)


class RowLogger(logging.LoggerAdapter):
    ''' prefixes messages with the configuration's row, as rows run concurrently '''
    def process(self, msg, kwargs):
        return '[row {}] {}'.format(self.extra['row'], msg), kwargs


def simulate_row(number, row, executable, data_dir, flush_seconds = FLUSH_SECONDS):
    ''' builds the chain of one configuration row; returns whether it succeeded '''
    log = RowLogger(logging.getLogger(__name__), {'row': number})
    try:
        config = Config.from_row(row)
    except ConfigError as err:
        log.error('skipping configuration: {}'.format(err))
        return False

    log.info(config)
    start_time = datetime.now()
    try:
        build_chain(config, executable, data_dir, log, flush_seconds)
    except (SimulationError, DataError, OSError) as err:
        log.error('skipping configuration: {}'.format(err))
        return False
    log.info('duration   : {}'.format(datetime.now() - start_time))
    return True


def simulate_group(rows, executable, data_dir, flush_seconds = FLUSH_SECONDS):
    ''' simulates rows one after another; returns how many succeeded '''
    succeeded = 0
    for (number, row) in rows:
        try:
            succeeded += simulate_row(number, row, executable, data_dir, flush_seconds)
        except Exception:
            # an unexpected error fails this row only, not the rows running alongside
            RowLogger(logging.getLogger(__name__), {'row': number}).exception('skipping configuration')
    return succeeded


def group_rows(rows):
    ''' groups rows, numbered from 1, that share a chain key

        Rows with the same volume, slices, period and point may reuse each
        other's burn-in, so they run one after another in their original
        order; with rng_seed, the data are then the same however many jobs
        run. Rows that cannot be read form their own group, and fail there.
    '''
    groups = OrderedDict()
    for number, row in enumerate(rows, start = 1):
        try:
            key = Config.from_row(row).chain_key()
        except ConfigError:
            key = ('unreadable', number)
        groups.setdefault(key, []).append((number, row))
    return list(groups.values())


def simulate(rows, data_dir, jobs, executable = None, flush_seconds = FLUSH_SECONDS):
    ''' builds the chains of every row, jobs at a time; returns how many failed '''
    executable = executable or find_executable()
    os.makedirs(data_dir, exist_ok = True)
    groups = group_rows(rows)
    jobs = max(1, min(jobs, len(groups)))
    logger = logging.getLogger(__name__)
    logger.info('simulating {} configurations in {} chains, {} at a time'.format(len(rows), len(groups), jobs))

    start_time = datetime.now()
    with ThreadPoolExecutor(max_workers = jobs) as pool:
        succeeded = sum(pool.map(lambda group: simulate_group(group, executable, data_dir, flush_seconds), groups))
    logger.info('total duration : {}'.format(datetime.now() - start_time))
    return len(rows) - succeeded
