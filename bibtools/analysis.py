import math

import numpy  as np

import logging


from bibtools.container import ParameterDict
from bibtools.parameter import Parameter

from bibtools.defaults  import (GAMMA, SIGMA, DELTA, AVG_DATA, AVG_CENTRED_DATA)
from bibtools.defaults  import (GAMMA_ERROR, SIGMA_ERROR, DELTA_ERROR, GAMMA_TAU, SIGMA_TAU, DELTA_TAU)
from bibtools.defaults  import (BURN_TAUS, GAMMA_DRIFT, SIGMA_DRIFT, DELTA_DRIFT, DRIFT_KEYS)
from bibtools.defaults  import (MINIMUM_BURN_TAUS, MAXIMUM_DRIFT_SIGMAS, DISCARDED, SAMPLES_USED)

from bibtools.centre    import centre_samples
from bibtools.chainstats import mean_with_error, drift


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
    # shifted (by 1) samples (needed for delta)
    shifted_samples = np.concatenate((samples[:,1:], samples[:,:1]), axis = 1)

    # useful powers of total volume
    volume = np.sum(samples[0])
    volume_squared = volume ** 2

    # sample sigma = sum of squared volumes / total volume squared
    sigma_sample = np.sum(samples * samples / volume_squared, axis = 1)

    # sample delta = sum of absolute differences / (2 * total volume)
    delta_sample = (np.sum(  np.absolute(samples - shifted_samples)   , axis = 1)  / (2 * volume)  )

    # sample gamma = 1 / minimum volume occurring in the sample
    gamma_sample = 1 / np.amin(samples, axis = 1)

    return gamma_sample, sigma_sample, delta_sample


class Analysis(ParameterDict):
    def __init__(self):
        # initialize empty ParameterDict
        super().__init__()

        # load default parameters
        self[GAMMA]            = Parameter(GAMMA)
        self[SIGMA]            = Parameter(SIGMA)
        self[DELTA]            = Parameter(DELTA)
        self[AVG_DATA]         = Parameter(AVG_DATA)
        self[AVG_CENTRED_DATA] = Parameter(AVG_CENTRED_DATA)
        self[GAMMA_ERROR]      = Parameter(GAMMA_ERROR)
        self[SIGMA_ERROR]      = Parameter(SIGMA_ERROR)
        self[DELTA_ERROR]      = Parameter(DELTA_ERROR)
        self[GAMMA_TAU]        = Parameter(GAMMA_TAU)
        self[SIGMA_TAU]        = Parameter(SIGMA_TAU)
        self[DELTA_TAU]        = Parameter(DELTA_TAU)
        self[BURN_TAUS]        = Parameter(BURN_TAUS)
        self[GAMMA_DRIFT]      = Parameter(GAMMA_DRIFT)
        self[SIGMA_DRIFT]      = Parameter(SIGMA_DRIFT)
        self[DELTA_DRIFT]      = Parameter(DELTA_DRIFT)
        self[DISCARDED]        = Parameter(DISCARDED)
        self[SAMPLES_USED]     = Parameter(SAMPLES_USED)

    def analyse(self, samples, burn = None):
        ''' analyse observable properties of samples from markov chain

        arguments:
        -----------
        samples : numpy array
            holds input samples to be analysed, in chain order (the
            autocorrelation analysis depends on the order)

        burn : int, optional
            burn-in before the first sample, in sampling periods; if given,
            its length in autocorrelation times is recorded

        methodology:
        ------------
        produces statistics:
            (sigma                      : float 
             delta                      : float 
             gamma                      : float 
             average of samples         : list of floats 
             average of centred samples : list of floats)
        and, for each of gamma, sigma and delta, its statistical error and
        integrated autocorrelation time (in samples), accounting for the
        correlation between successive samples, and the drift between the
        halves of the chain; see equilibration_problems
        '''
        # centre samples
        centred_samples = centre_samples(samples)

        gamma_sample, sigma_sample, delta_sample = observable_samples(samples)
        self[SAMPLES_USED].values = len(samples)

        # average over the all samples, with errors from the autocorrelation
        gamma_mean, gamma_error, gamma_tau = mean_with_error(gamma_sample)
        sigma_mean, sigma_error, sigma_tau = mean_with_error(sigma_sample)
        delta_mean, delta_error, delta_tau = mean_with_error(delta_sample)

        # gamma and delta are 1 - mean: the same error and correlation
        self[GAMMA].values            = 1.0 - gamma_mean
        self[SIGMA].values            = sigma_mean
        self[DELTA].values            = 1.0 - delta_mean
        self[GAMMA_ERROR].values      = gamma_error
        self[SIGMA_ERROR].values      = sigma_error
        self[DELTA_ERROR].values      = delta_error
        self[GAMMA_TAU].values        = gamma_tau
        self[SIGMA_TAU].values        = sigma_tau
        self[DELTA_TAU].values        = delta_tau

        # equilibration: drift between the chain's halves, and burn-in in
        # units of the slowest observable's autocorrelation time (both burn
        # and tau are in sampling periods)
        self[GAMMA_DRIFT].values      = drift(gamma_sample)
        self[SIGMA_DRIFT].values      = drift(sigma_sample)
        self[DELTA_DRIFT].values      = drift(delta_sample)
        if burn is not None:
            slowest = max(gamma_tau, sigma_tau, delta_tau)
            self[BURN_TAUS].values    = float(burn / slowest) if slowest > 0 else float('inf')


    def equilibration_problems(self):
        ''' reasons to doubt that the chain had equilibrated

            returns:
            --------
            problems : list of strings, empty if none were found; checks
                whose statistics are absent (e.g. analyses written by older
                versions) are skipped
        '''
        problems = []

        burn_taus = self[BURN_TAUS].values
        if burn_taus and not math.isnan(burn_taus[0]) and burn_taus[0] < MINIMUM_BURN_TAUS:
            problems.append('burn-in of only {:.1f} autocorrelation times (at least {:.0f} advised)'
                            .format(burn_taus[0], MINIMUM_BURN_TAUS))

        for observable, key in DRIFT_KEYS.items():
            values = self[key].values
            if values and values[0] > MAXIMUM_DRIFT_SIGMAS:
                problems.append('{} drifts: chain halves differ by {:.1f} standard errors'
                                .format(observable.name, values[0]))
        return problems
        self[AVG_DATA].values         = np.mean(samples, axis = 0).tolist()
        self[AVG_CENTRED_DATA].values = np.mean(centred_samples, axis = 0).tolist()
