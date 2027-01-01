''' the bib command

    bib simulate      --project DIR --config FILE [--jobs N] [--flush-seconds S]
    bib analyse       --project DIR --config FILE
    bib plot-phase    --project DIR --config FILE
    bib plot-exponent --project DIR --config FILE
    bib convert       --project DIR --config FILE [--to binary|csv]

    A project directory holds data/, analyses/ and plots/. Exit status: 0 on
    success, 1 if any configuration failed, 2 for an invalid command line or
    an unreadable configuration file.
'''

import argparse
import logging
import os
import sys
from datetime import datetime

from bibtools.analysis import (OBSERVABLES, analyse, equilibration_problems, number,
                          read_analysis, write_analysis)
from bibtools.autoburn import plan
from bibtools.config   import Config, ConfigError, read_rows
from bibtools.data     import DataError, convert_chain, load_chain
from bibtools.phases   import UNCERTAIN, classify, summary, write_classification
from bibtools.simulate import FLUSH_SECONDS, simulate


DATA_DIR     = 'data'
ANALYSES_DIR = 'analyses'
PLOTS_DIR    = 'plots'

DEFAULT_PROJECT = 'test/project'
DEFAULT_CONFIG  = 'test/test_config.csv'

logger = logging.getLogger('bib')


def jobs_count(text):
    ''' --jobs: a non-negative integer; 0 means one per processor '''
    try:
        jobs = int(text)
        if jobs < 0:
            raise ValueError
    except ValueError:
        raise argparse.ArgumentTypeError('takes a non-negative integer, not {!r}'.format(text)) from None
    return jobs or os.cpu_count() or 1


def flush_interval(text):
    ''' --flush-seconds: a non-negative number of seconds '''
    try:
        seconds = float(text)
        if not seconds >= 0 or seconds == float('inf'):
            raise ValueError
    except ValueError:
        raise argparse.ArgumentTypeError('takes a non-negative number of seconds, not {!r}'.format(text)) from None
    return seconds


def parser():
    top = argparse.ArgumentParser(prog = 'bib', description = 'balls-in-boxes simulations and their analysis')
    commands = top.add_subparsers(dest = 'command', required = True, metavar = 'command')

    def add(name, summary):
        sub = commands.add_parser(name, help = summary, description = summary)
        sub.add_argument('--project', default = DEFAULT_PROJECT,
                         help = 'project directory (default: {})'.format(DEFAULT_PROJECT))
        sub.add_argument('--config', default = DEFAULT_CONFIG,
                         help = 'configuration file (default: {})'.format(DEFAULT_CONFIG))
        return sub

    simulate_command = add('simulate', 'simulate the chain of each configuration')
    simulate_command.add_argument(
        '--jobs', type = jobs_count, default = '0',
        help = 'configurations to simulate at once (default: one per processor)')
    simulate_command.add_argument(
        '--flush-seconds', type = flush_interval, default = str(FLUSH_SECONDS),
        help = 'write samples at least this often, so that an interrupted run loses at most '
               'this much work; 0 writes a file only when it holds save_interval samples '
               '(default: {})'.format(FLUSH_SECONDS))
    add('analyse', 'analyse the chain of each configuration')
    add('plot-phase', 'plot the phase diagram of the analysed configurations')
    add('plot-exponent', 'plot gamma, sigma and delta along a line of analysed configurations')
    add('convert', "rewrite each configuration's data files in another format").add_argument(
        '--to', choices = ('binary', 'csv'), default = 'binary', help = 'the format to write (default: binary)')
    return top


def configurations(rows):
    ''' (number, Config or None) for each row, numbered from 1, logging unreadable ones '''
    for number, row in enumerate(rows, start = 1):
        try:
            yield number, Config.from_row(row)
        except ConfigError as err:
            logger.error('[row {}] skipping configuration: {}'.format(number, err))
            yield number, None


def analyse_all(rows, project):
    ''' analyses every row's chain; returns how many failed '''
    data_dir = os.path.join(project, DATA_DIR)
    failed = 0
    for number, config in configurations(rows):
        if config is None:
            failed += 1
            continue
        logger.info(config)
        try:
            _, samples = load_chain(config.directory(data_dir))
        except (DataError, OSError) as err:
            logger.error('skipping configuration: {}'.format(err))
            failed += 1
            continue

        burn = config.burn
        if config.auto:
            # every sample, less those the automatic burn-in discards
            p = plan(samples, config.burn, config.batch)
            if not p.done:
                logger.warning('auto : chain has {} samples, short of the {} needed; '
                               'rerun simulator, or raise max_batch'.format(len(samples), p.needed))
            if p.retained < config.batch:
                logger.error('skipping configuration: insufficient samples after discarding {} as burn-in'
                             .format(p.discard))
                failed += 1
                continue
            samples = samples[p.discard:]
            burn += p.discard
            discarded = p.discard
        else:
            if len(samples) < config.batch:
                logger.error('skipping configuration: insufficient samples to complete analysis '
                             '({} of {})'.format(len(samples), config.batch))
                failed += 1
                continue
            samples = samples[:config.batch]
            discarded = 0

        result = analyse(samples, burn, discarded)
        # the analysis is still saved, but its conclusions may be biased
        for problem in equilibration_problems(result):
            logger.warning('not equilibrated? {}'.format(problem))

        path = config.analysis_file(os.path.join(project, ANALYSES_DIR))
        os.makedirs(os.path.dirname(path), exist_ok = True)
        write_analysis(path, config, result)
    return failed


def read_analyses(rows, project):
    ''' (config, analysis) for each row with an analysis; rows without one
        are logged and skipped '''
    found = []
    for number, config in configurations(rows):
        if config is None:
            continue
        path = config.analysis_file(os.path.join(project, ANALYSES_DIR))
        try:
            found.append((config, read_analysis(path)))
        except OSError:
            logger.warning('[row {}] skipping configuration: no analysis {}'.format(number, path))
    return found


def convert_all(rows, project, to):
    ''' converts every row's chain to the format to; returns how many failed '''
    data_dir = os.path.join(project, DATA_DIR)
    failed, done = 0, set()
    total_before = total_after = 0
    for number, config in configurations(rows):
        if config is None:
            failed += 1
            continue
        directory = config.directory(data_dir)
        if directory in done:
            continue
        done.add(directory)
        try:
            files, before, after = convert_chain(directory, to)
        except (DataError, OSError) as err:
            logger.error('[row {}] skipping configuration: {}'.format(number, err))
            failed += 1
            continue
        if files:
            logger.info('[row {}] {}: converted {} files, {:.1f} MB to {:.1f} MB'
                        .format(number, directory, files, before / 1e6, after / 1e6))
        total_before += before
        total_after += after
    logger.info('converted {:.1f} MB to {:.1f} MB'.format(total_before / 1e6, total_after / 1e6))
    return failed


def plot_file(project, extension):
    ''' a new file in the project's plots directory, named by the time '''
    directory = os.path.join(project, PLOTS_DIR)
    os.makedirs(directory, exist_ok = True)
    return os.path.join(directory, datetime.now().strftime('%Y_%b_%d__%H_%M_%S_%f') + extension)


def plot_phase(rows, project):
    from bibtools.plots import plot_phase_diagram

    points = [classify(config.x, config.y, analysis) for config, analysis in read_analyses(rows, project)]
    output = plot_file(project, '.eps')
    plot_phase_diagram(points, output)
    classification = os.path.splitext(output)[0] + '.csv'
    write_classification(classification, points)

    counts = summary(points)
    logger.info('phases : ' + ', '.join('{} {}'.format(n, name) for name, n in sorted(counts.items())))
    if counts.get(UNCERTAIN):
        logger.warning('{} point(s) uncertain: see {}'.format(counts[UNCERTAIN], classification))
    return 0


def plot_exponent(rows, project):
    from bibtools.plots import plot_observable

    found = read_analyses(rows, project)
    xs = [config.x for config, _ in found]
    ys = [config.y for config, _ in found]
    for name in OBSERVABLES:
        values = [number(analysis, name) for _, analysis in found]
        errors = [number(analysis, name + '_error') for _, analysis in found]
        try:
            plot_observable(name, xs, ys, values, errors, plot_file(project, '.eps'))
        except ValueError as err:
            logger.error('cannot plot {}: {}'.format(name, err))
            return 1
    return 0


def setup_logging():
    colour = sys.stderr.isatty()
    level = '\033[0;36m%(levelname)-8s\033[0m' if colour else '%(levelname)-8s'
    logging.basicConfig(level = logging.INFO, format = level + ' : %(message)s')


def main(argv = None):
    args = parser().parse_args(argv)
    setup_logging()

    try:
        rows = read_rows(args.config)
    except OSError as err:
        logger.error('unable to read configuration file {}: {}'.format(args.config, err.strerror or err))
        return 2

    if args.command == 'simulate':
        failed = simulate(rows, os.path.join(args.project, DATA_DIR), args.jobs, flush_seconds = args.flush_seconds)
    elif args.command == 'analyse':
        failed = analyse_all(rows, args.project)
    elif args.command == 'convert':
        failed = convert_all(rows, args.project, args.to)
    elif args.command == 'plot-phase':
        return plot_phase(rows, args.project)
    else:
        return plot_exponent(rows, args.project)

    if failed:
        logger.error('{} of {} configurations failed'.format(failed, len(rows)))
        return 1
    return 0
