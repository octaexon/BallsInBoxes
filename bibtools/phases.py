''' classification of points of the phase diagram

    Theoretical values of (gamma, sigma, delta), for total volume V and
    droplet width W:
        correlated :        (>0.0 , ~1/V , >0.0)
        localized  :        (=0.0 , =1.0 , =0.0)
        antiferro  :        (=0.0 , ~2/V , =0.0)
        droplet    :        (=0.0 , ~1/W , >0.0)
    Convergence is slow, so the ranges below are wide: gamma > 0 picks out the
    correlated phase; below that, sigma picks out the localized phase, and
    delta separates the antiferromagnetic and droplet phases.
'''

import csv
import math
from dataclasses import dataclass, field
from typing import List

from bibtools.analysis import OBSERVABLES, number, equilibration_problems


# a point is assigned to a phase only if each statistic lies inside the
# phase's range by at least this many standard errors; points nearer a
# boundary, or failing an equilibration check, are classified as uncertain
CLASSIFICATION_SIGMAS = 2.0

# every observable lies in [0, 1]: range bounds at these limits are not
# boundaries a point could cross
LIMITS = (0.0, 1.0)

# each phase's range of each observable
PHASES = {
    'correlated':        {'gamma': (0.005, 1.0), 'sigma': (0.0, 1.0), 'delta': (0.0, 1.0)},
    'localized':         {'gamma': (0.0, 0.005), 'sigma': (0.2, 1.0), 'delta': (0.0, 1.0)},
    'antiferromagnetic': {'gamma': (0.0, 0.005), 'sigma': (0.0, 0.2), 'delta': (0.0, 0.2)},
    'droplet':           {'gamma': (0.0, 0.005), 'sigma': (0.0, 0.2), 'delta': (0.2, 1.0)},
}

# points that cannot be assigned a single phase reliably, and points inside
# no phase's ranges
UNCERTAIN    = 'uncertain'
UNCLASSIFIED = 'unclassified'

# results of membership
INSIDE  = 'inside'
NEAR    = 'near'
OUTSIDE = 'outside'


@dataclass
class Point:
    x: float
    y: float
    phase: str                                      # a phase, UNCERTAIN or UNCLASSIFIED
    candidates: List[str] = field(default_factory = list)
    reasons: List[str] = field(default_factory = list)


def membership(ranges, analysis, sigmas = CLASSIFICATION_SIGMAS):
    ''' whether a point lies in a phase, allowing for statistical errors

        returns:
        --------
        OUTSIDE : some statistic is beyond a boundary by more than the margin
        INSIDE  : every statistic is inside by at least the margin
        NEAR    : otherwise: the point is within the margin of a boundary

        A missing or nan error counts as zero: a plain range test.
    '''
    result = INSIDE
    for name in OBSERVABLES:
        lower, upper = ranges[name]
        value = number(analysis, name)
        error = number(analysis, name + '_error')
        margin = sigmas * (error if error is not None and not math.isnan(error) else 0.0)

        has_lower = lower > LIMITS[0]
        has_upper = upper < LIMITS[1]
        if (has_lower and value < lower - margin) or (has_upper and value > upper + margin):
            return OUTSIDE
        if (has_lower and value < lower + margin) or (has_upper and value > upper - margin):
            result = NEAR
    return result


def classify(x, y, analysis, phases = PHASES, sigmas = CLASSIFICATION_SIGMAS):
    ''' classifies a point

        A point is assigned to a phase only if it lies inside exactly one
        phase by the margin, is not within the margin of any other phase, and
        passes the equilibration checks. Otherwise, if any phase could contain
        it, it is uncertain; if none could, it is unclassified.
    '''
    memberships = {name: membership(ranges, analysis, sigmas) for name, ranges in phases.items()}
    inside = [name for name, m in memberships.items() if m == INSIDE]
    near   = [name for name, m in memberships.items() if m == NEAR]

    reasons = []
    if len(inside) > 1:
        reasons.append('inside overlapping phases')
    if near:
        reasons.append('within {:g} standard errors of a boundary of: {}'.format(sigmas, ', '.join(near)))
    reasons += equilibration_problems(analysis)

    if len(inside) == 1 and not reasons:
        phase = inside[0]
    elif inside or near:
        phase = UNCERTAIN
    else:
        phase = UNCLASSIFIED
    return Point(x, y, phase, inside + near, reasons)


def summary(points):
    ''' number of points of each classification, e.g. {'droplet': 3, 'uncertain': 1} '''
    counts = {}
    for point in points:
        counts[point.phase] = counts.get(point.phase, 0) + 1
    return counts


def write_classification(path, points):
    ''' writes every point's classification, candidate phases and reasons '''
    with open(path, 'w', newline = '') as f:
        wtr = csv.writer(f)
        wtr.writerow(['x', 'y', 'phase', 'candidates', 'reasons'])
        for p in points:
            wtr.writerow([p.x, p.y, p.phase, ' '.join(p.candidates), '; '.join(p.reasons)])
