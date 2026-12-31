import numpy  as np

import logging


from bibtools.container import ParameterDict
from bibtools.parameter import Parameter

from bibtools.defaults  import (GAMMA, SIGMA, DELTA, AVG_DATA, AVG_CENTRED_DATA)
from bibtools.defaults  import (GAMMA_ERROR, SIGMA_ERROR, DELTA_ERROR, GAMMA_TAU, SIGMA_TAU, DELTA_TAU)

from bibtools.centre    import centre_samples
from bibtools.chainstats import mean_with_error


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

    def analyse(self, samples): 
        ''' analyse observable properties of samples from markov chain

        arguments:
        -----------
        samples : numpy array
            holds input samples to be analysed, in chain order (the
            autocorrelation analysis depends on the order)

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
        correlation between successive samples
        '''
        # centre samples
        centred_samples = centre_samples(samples)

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
        self[AVG_DATA].values         = np.mean(samples, axis = 0).tolist()
        self[AVG_CENTRED_DATA].values = np.mean(centred_samples, axis = 0).tolist()
