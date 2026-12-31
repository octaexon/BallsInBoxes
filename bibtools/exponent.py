import logging
import matplotlib.pyplot as plt

from bibtools.container             import ParameterDict
from bibtools.parameter             import Parameter
from bibtools.defaults              import X, Y, ERROR_KEYS
from bibtools.plotsettings.exponent import *

class Exponent(ParameterDict):
    ''' plotting class for exponents '''
    def __init__(self, key):
        ''' initialize exponent

            arguments:
            ----------
            key : ParameterKey object
                corresponding to exponent
        '''
        super().__init__()
        self.key    = key

        # holds phase space coordinates
        self[X]     = Parameter(X)
        self[Y]     = Parameter(Y)

        # holds exponent values
        self[key] = Parameter(key)

        # holds their statistical errors, nan where an analysis has none
        # (analyses written before errors were computed)
        self.error_key = ERROR_KEYS.get(key)
        if self.error_key is not None:
            self[self.error_key] = Parameter(self.error_key)

    def load(self, *containers):
        ''' loads values from container parameters

            *containers : ParameterDict objects
                hold values for X, Y and key
        '''
        for c in containers:
            for key, parameter in c.items():
                try:
                    self[key].values += parameter.values
                except KeyError:
                    pass
                except ValueError as err:
                    logger = logging.getLogger(__name__)
                    logger.error('')
                    raise err 

        # keep errors aligned with values when an analysis lacks them
        if self.error_key is not None:
            missing = len(self[self.key].values) - len(self[self.error_key].values)
            self[self.error_key].values += [float('nan')] * missing

    def plot(self, output_file):
        ''' plot exponent along transition (hopefully)

            arguments:
            ----------
            output_file : string
                filename to save figure
        '''
        # create subplot axes 
        errors = (self[self.error_key].values if self.error_key is not None
                  else [float('nan')] * len(self[self.key].values))

        if len(set(self[X].values)) == 1:
            # sort lists based on y values
            abscissa = Parameter(B2, sorted(self[Y].values))
            fixed    = Parameter(B1, self[X].values)
            ordered  = sorted(zip(self[Y].values, self[self.key].values, errors), key = lambda triple : triple[0])

        elif len(set(self[Y].values)) == 1:
            abscissa = Parameter(B1, sorted(self[X].values))
            fixed    = Parameter(B2, self[Y].values)
            ordered  = sorted(zip(self[X].values, self[self.key].values, errors), key = lambda triple : triple[0])
        else:
            logger = logging.getLogger(__name__)
            logger.error('Cannot plot exponent')
            raise ValueError

        ordinate = Parameter(self.key, [o for (a, o, e) in ordered])
        ordinate_errors = [e for (a, o, e) in ordered]

        fig  = plt.figure(**FIGURE_PREFS)
        ax   = fig.add_axes(AXES_PREFS) 

        # label text is passed positionally: its keyword name differs
        # between matplotlib versions
        plt.xlabel('${}$ @ ${} = {}$'.format(abscissa.key.name, fixed.key.name, fixed.values[0]), fontsize = 15)
        plt.ylabel('$\\{}$'.format(ordinate.key.name), fontsize = 15)
        plt.tick_params(**MAJOR_TICK_PREFS)
        plt.tick_params(**MINOR_TICK_PREFS)

        # error bars where errors are known (nan draws no bar)
        plt.errorbar(abscissa.values, ordinate.values, yerr = ordinate_errors, capsize = 2)
        plt.savefig(output_file, format = 'eps', dpi = 1000)
        plt.close()



