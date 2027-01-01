''' automatic burn-in and sample counts

    For a configuration with auto = 1, burn is the minimum burn-in and batch
    the minimum number of samples analysed. After sampling, plan() measures
    the slowest autocorrelation time tau of gamma, sigma and delta, and
    decides how many leading samples to discard so that the burn-in, burn
    plus the discarded samples, lasts MINIMUM_BURN_TAUS autocorrelation
    times. Discarding leading samples is equivalent to a longer burn-in. The
    chain is complete once at least max(batch, TARGET_SAMPLES_PER_TAU * tau)
    samples remain after the discard.

    The simulator extends the chain until plan() reports it complete, or
    max_batch samples are reached; the analyser calls plan() on the same
    samples, so it discards the same ones and analyses the rest.

    tau is measured in sampling periods, as is burn.
'''

import math
from collections import namedtuple

from bibtools.analysis   import observable_samples
from bibtools.chainstats import integrated_autocorrelation_time
from bibtools.defaults   import MINIMUM_BURN_TAUS, TARGET_SAMPLES_PER_TAU


Plan = namedtuple('Plan', ['discard', 'tau', 'retained', 'needed', 'done'])
Plan.__doc__ = ''' discard  : leading samples to treat as burn-in
                   tau      : slowest autocorrelation time of the retained samples
                   retained : samples remaining after the discard
                   needed   : total samples the chain needs
                   done     : whether the chain already has them '''


def slowest_tau(samples, start = 0):
    ''' slowest autocorrelation time of gamma, sigma and delta from sample start '''
    return max(integrated_autocorrelation_time(observable[start:], warn = False)
               for observable in observable_samples(samples))


def plan(samples, burn, batch,
         burn_taus = MINIMUM_BURN_TAUS, samples_per_tau = TARGET_SAMPLES_PER_TAU, tau_of = slowest_tau):
    ''' how much of a chain to discard, and how long it must be

        arguments:
        ----------
        samples : 2d numpy array
            the chain, one configuration per row, in chain order
        burn : int
            burn-in before the first sample, in sampling periods
        batch : int
            minimum number of samples to retain
        burn_taus, samples_per_tau : float
            targets, in autocorrelation times
        tau_of : function (samples, start) -> tau
            measures the autocorrelation time from sample start; replaceable
            for testing

        returns:
        --------
        Plan
    '''
    n = len(samples)
    if n < 4:
        # too few samples to estimate anything: ask for batch, as a first step
        return Plan(0, float('nan'), n, max(batch, 4), n >= max(batch, 4))

    # the discard depends on tau, which is measured after the discard: iterate;
    # the discard only grows, so this ends
    discard = 0
    while True:
        tau = tau_of(samples, discard)
        required = max(0, math.ceil(burn_taus * tau - burn))
        if required <= discard:
            break
        discard = required
        if discard >= n - 4:
            # the burn-in alone needs more samples than there are
            break

    needed = discard + max(batch, math.ceil(samples_per_tau * tau))
    retained = max(0, n - discard)
    return Plan(min(discard, n), tau, retained, needed, n >= needed)
