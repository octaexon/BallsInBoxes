''' statistics for correlated Markov chain samples

    functions:
    ----------
    autocorrelation                   : normalized autocorrelation function
    integrated_autocorrelation_time   : tau_int with Sokal's automatic window
    mean_with_error                   : mean, its error and tau_int
    drift                             : difference of the chain's halves, in errors

    conventions:
    ------------
    tau_int = 1 + 2 * sum_{t >= 1} rho(t), in units of samples, so that the
    variance of the mean of N samples is var(x) * tau_int / N: independent
    samples have tau_int = 1, and N / tau_int is the effective sample size.

    reference:
    ----------
    A. D. Sokal, "Monte Carlo Methods in Statistical Mechanics: Foundations
    and New Algorithms" (1996), section 3.
'''

import logging

import numpy as np


# Sokal's window constant: sum the autocorrelation up to the smallest lag M
# with M >= WINDOW_FACTOR * tau_int(M)
WINDOW_FACTOR = 5.0

# below this many samples per autocorrelation time, the estimates of tau_int
# and of the error are themselves unreliable
MINIMUM_SAMPLES_PER_TAU = 50.0


def autocorrelation(x):
    ''' normalized autocorrelation function rho(t), t = 0 .. N-1

        arguments:
        ----------
        x : 1d array of samples

        returns:
        --------
        rho : 1d numpy array, rho[0] = 1; all zeros if x is constant
    '''
    x = np.asarray(x, dtype = float)
    n = len(x)
    centred = x - np.mean(x)
    # zero-pad to 2n so the circular correlation of the FFT is the linear one
    spectrum = np.fft.rfft(centred, n = 2 * n)
    acf      = np.fft.irfft(spectrum * np.conj(spectrum))[:n]
    if acf[0] <= 0.0:
        return np.zeros(n)
    return acf / acf[0]


def integrated_autocorrelation_time(x, warn = True):
    ''' integrated autocorrelation time, with Sokal's automatic window

        arguments:
        ----------
        x : 1d array of samples, in chain order
        warn : bool
            log a warning if the chain is too short to find a window

        returns:
        --------
        tau : float >= 1/N; 1.0 for a constant series
    '''
    n = len(x)
    if n < 2:
        return 1.0
    rho = autocorrelation(x)
    if rho[0] == 0.0:
        return 1.0

    # tau(M) = 1 + 2 * sum_{t=1}^{M} rho(t)
    taus = 2.0 * np.cumsum(rho) - 1.0
    lags = np.arange(n)
    window = np.flatnonzero(lags >= WINDOW_FACTOR * taus)

    if window.size == 0:
        # no window found: the chain is far too short for its correlations
        if warn:
            logger = logging.getLogger(__name__)
            logger.warning('no autocorrelation window found: chain of {} samples is too short'.format(n))
        return float(max(taus[-1], 1.0 / n))

    return float(max(taus[window[0]], 1.0 / n))


def mean_with_error(x, warn = True):
    ''' mean of correlated samples, with its statistical error

        arguments:
        ----------
        x : 1d array of samples, in chain order
        warn : bool
            log a warning if there are too few samples per autocorrelation time

        returns:
        --------
        (mean, error, tau) : floats
            error = sqrt(var(x) * tau / N); nan for fewer than 2 samples
    '''
    x = np.asarray(x, dtype = float)
    n = len(x)
    mean = float(np.mean(x)) if n else float('nan')
    if n < 2:
        return mean, float('nan'), float('nan')

    tau = integrated_autocorrelation_time(x, warn = warn)
    error = float(np.sqrt(np.var(x, ddof = 1) * tau / n))

    if warn and n < MINIMUM_SAMPLES_PER_TAU * tau:
        logger = logging.getLogger(__name__)
        logger.warning('only {:.0f} samples per autocorrelation time ({:.1f}): '
                       'errors are unreliable, collect more samples'.format(n / tau, tau))

    return mean, error, tau


def drift(x):
    ''' how far the chain's two halves disagree

        arguments:
        ----------
        x : 1d array of samples, in chain order

        returns:
        --------
        z : float
            |mean(first half) - mean(second half)| in combined standard errors;
            large values (above ~3) indicate the chain is still drifting, e.g.
            from too short a burn-in. nan for fewer than 4 samples.
    '''
    x = np.asarray(x, dtype = float)
    n = len(x)
    if n < 4:
        return float('nan')
    first_mean,  first_error,  _ = mean_with_error(x[:n // 2], warn = False)
    second_mean, second_error, _ = mean_with_error(x[n // 2:], warn = False)
    difference = abs(first_mean - second_mean)
    combined   = np.hypot(first_error, second_error)
    if combined == 0.0:
        return 0.0 if difference == 0.0 else float('inf')
    return float(difference / combined)
