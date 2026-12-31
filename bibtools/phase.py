import math

from bibtools.container import ParameterDict
from bibtools.parameter import Parameter
from bibtools.defaults  import (GAMMA, SIGMA, DELTA, X, Y, ERROR_KEYS, OBSERVABLE_LIMITS)

# results of Phase.membership
INSIDE  = 'inside'
NEAR    = 'near'
OUTSIDE = 'outside'

class Phase(Parameter, ParameterDict):
    ''' characterizes a phase within the phase space '''
    def __init__(self, key, tolerances, color, alpha, marker):
        ''' initializes attributes

            parameters:
            -----------
            key : string
                name of phase

            color : string
                1-character color id for matplotlib

            alpha : float
                alpha value for matplotlib

            tolerances : list of three 2-element lists
                tolerance allowed in statistics : gamma, sigma, delta
        '''
        Parameter.__init__(self, key, [Parameter(X), Parameter(Y)])
        ParameterDict.__init__(self)

        self[GAMMA] = Parameter(GAMMA, tolerances[GAMMA])
        self[SIGMA] = Parameter(SIGMA, tolerances[SIGMA])
        self[DELTA] = Parameter(DELTA, tolerances[DELTA])

        # plot preferences
        self.color = color
        self.alpha = alpha
        self.marker = marker


    def contains(self, analysis):
        ''' tests that phase contains configuration point

            parameters:
            -----------
            analysis : ParameterDict object
        '''
        # run through tolerances loaded into Phase
        # chack only those Statistics from supplied dict
        for key, parameter in self.items():
            if not (parameter.values[0] <= analysis[key].values[0] <= parameter.values[1]):
                return False
        return True

    def membership(self, analysis, sigmas):
        ''' whether a point lies in this phase, allowing for statistical errors

            parameters:
            -----------
            analysis : ParameterDict object
                holds the statistics and, if available, their errors

            sigmas : float
                margin, in standard errors, a statistic must keep from the
                phase's boundaries

            returns:
            --------
            OUTSIDE : some statistic is beyond a boundary by more than the margin
            INSIDE  : every statistic is inside by at least the margin
            NEAR    : otherwise: the point is within the margin of a boundary

            notes:
            ------
            a missing or nan error counts as zero, which reduces to contains().
            Range bounds at an observable's natural limit (OBSERVABLE_LIMITS)
            cannot be crossed, so they are not boundaries.
        '''
        result = INSIDE
        for key, bounds in self.items():
            lower, upper = bounds.values
            value = analysis[key].values[0]

            error_values = analysis[ERROR_KEYS[key]].values if ERROR_KEYS[key] in analysis else []
            error = error_values[0] if error_values and not math.isnan(error_values[0]) else 0.0
            margin = sigmas * error

            limit_lower, limit_upper = OBSERVABLE_LIMITS[key]
            has_lower = lower > limit_lower
            has_upper = upper < limit_upper

            if (has_lower and value < lower - margin) or (has_upper and value > upper + margin):
                return OUTSIDE
            if (has_lower and value < lower + margin) or (has_upper and value > upper - margin):
                result = NEAR
        return result

    def add(self, coordinates):
        ''' add coordinates to phase

            parameters:
            -----------
            coordinates : ParameterDict
        '''
        # run through parameters loaded into Phase
        # add only those parameters from the supplied dict
        for coordinate in self.values:
            coordinate.values += coordinates[coordinate.key].values
