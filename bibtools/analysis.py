''' analysis of a chain: the observables gamma, sigma and delta, with their
    errors, autocorrelation times and equilibration checks

    An analysis is a dict of name to a list of values, in the order written
    to an analysis file: a csv file with one row per name, the name followed
    by its values. Read back, the values are strings; number() converts them.
'''

import csv
import math

import numpy as np

from bibtools.centre     import centre_samples
from bibtools.chainstats import mean_with_error, drift


OBSERVABLES = ('gamma', 'sigma', 'delta')

# burn-in should last at least this many autocorrelation times
MINIMUM_BURN_TAUS = 20.0
# with auto, sampling continues until this many samples per autocorrelation
# time remain after the burn-in (twice the level below which errors are
# reported unreliable), up to max_batch samples
TARGET_SAMPLES_PER_TAU = 100.0
# halves of a chain differing by more than this many standard errors indicate
# drift: the chain has not equilibrated
MAXIMUM_DRIFT_SIGMAS = 3.0


def observable_samples(samples):
    ''' per-sample gamma, sigma and delta statistics

        arguments:
        ----------
        samples : 2d numpy array, one configuration (slice volumes) per row

        returns:
        --------
        (gamma_sample, sigma_sample, delta_sample) : 1d numpy arrays
            1 / smallest slice volume; sum of squared volumes / total volume
            squared; sum of absolute neighbouring differences / (2 * total
            volume). The reported gamma and delta are 1 minus the means of
            the first and last.
    '''
    shifted = np.concatenate((samples[:, 1:], samples[:, :1]), axis = 1)
    volume = np.sum(samples[0])

    gamma_sample = 1 / np.amin(samples, axis = 1)
    sigma_sample = np.sum(samples * samples / volume ** 2, axis = 1)
    delta_sample = np.sum(np.absolute(samples - shifted), axis = 1) / (2 * volume)
    return gamma_sample, sigma_sample, delta_sample


def analyse(samples, burn = None, discarded = None):
    ''' analyses a chain

        arguments:
        ----------
        samples : 2d numpy array
            the samples, in chain order (the autocorrelation analysis depends
            on the order)
        burn : int, optional
            burn-in before the first sample, in sampling periods; if given,
            its length in autocorrelation times is recorded
        discarded : int, optional
            leading samples already discarded as extra burn-in

        returns:
        --------
        analysis : dict of name to list of values
            gamma, sigma and delta; the average volume profile, as sampled and
            centred; for each observable its error, integrated autocorrelation
            time (in samples) and drift between the chain's halves; the
            burn-in in autocorrelation times; discarded and analysed samples
    '''
    means, errors, taus, drifts = {}, {}, {}, {}
    for name, series in zip(OBSERVABLES, observable_samples(samples)):
        means[name], errors[name], taus[name] = mean_with_error(series)
        drifts[name] = drift(series)

    result = {
        # gamma and delta are 1 - mean: the same error and correlation
        'gamma': [1.0 - means['gamma']],
        'sigma': [means['sigma']],
        'delta': [1.0 - means['delta']],
        'avg_data': np.mean(samples, axis = 0).tolist(),
        'avg_centred_data': np.mean(centre_samples(samples), axis = 0).tolist(),
    }
    result.update({name + '_error': [errors[name]] for name in OBSERVABLES})
    result.update({name + '_tau': [taus[name]] for name in OBSERVABLES})

    # burn and tau are both in sampling periods
    slowest = max(taus.values())
    result['burn_taus'] = [] if burn is None else [float(burn / slowest) if slowest > 0 else float('inf')]

    result.update({name + '_drift': [drifts[name]] for name in OBSERVABLES})
    result['discarded'] = [] if discarded is None else [discarded]
    result['samples_used'] = [len(samples)]
    return result


def number(analysis, name):
    ''' the first value of an entry as a float, or None if it is absent '''
    values = analysis.get(name) or []
    return float(values[0]) if values else None


def equilibration_problems(analysis):
    ''' reasons to doubt that the chain had equilibrated

        returns:
        --------
        problems : list of strings, empty if none were found; checks whose
            statistics are absent (e.g. analyses written by older versions)
            are skipped
    '''
    problems = []
    burn_taus = number(analysis, 'burn_taus')
    if burn_taus is not None and not math.isnan(burn_taus) and burn_taus < MINIMUM_BURN_TAUS:
        problems.append('burn-in of only {:.1f} autocorrelation times (at least {:.0f} advised)'
                        .format(burn_taus, MINIMUM_BURN_TAUS))

    for name in OBSERVABLES:
        z = number(analysis, name + '_drift')
        if z is not None and z > MAXIMUM_DRIFT_SIGMAS:
            problems.append('{} drifts: chain halves differ by {:.1f} standard errors'.format(name, z))
    return problems


def write_analysis(path, config, analysis):
    ''' writes the configuration's rows, then the analysis's '''
    with open(path, 'w', newline = '') as f:
        wtr = csv.writer(f)
        for name, values in list(config.rows()) + list(analysis.items()):
            wtr.writerow([name] + [str(v) for v in values])


def read_analysis(path):
    ''' an analysis file as a dict of name to list of strings; raises OSError '''
    with open(path, newline = '') as f:
        return {row[0]: row[1:] for row in csv.reader(f) if row}
