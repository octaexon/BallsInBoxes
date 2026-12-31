import csv
import matplotlib.pyplot as plt
import logging

from   bibtools.container import ParameterDict
from   bibtools.phase     import Phase, INSIDE, NEAR

from   bibtools.defaults  import CORRELATED, LOCALIZED, ANTIFERRO, DROPLET
from   bibtools.defaults  import CORRELATED_TOLERANCES, LOCALIZED_TOLERANCES, ANTIFERRO_TOLERANCES, DROPLET_TOLERANCES
from   bibtools.defaults  import CORRELATED_PLOT_PREFS, LOCALIZED_PLOT_PREFS, ANTIFERRO_PLOT_PREFS, DROPLET_PLOT_PREFS

from   bibtools.defaults  import X, Y, UNCERTAIN, UNCLASSIFIED, CLASSIFICATION_SIGMAS
from   bibtools.defaults  import UNCERTAIN_PLOT_PREFS, UNCLASSIFIED_PLOT_PREFS

from   bibtools.plotsettings.phase   import *


class Diagram(ParameterDict):
    ''' holds and plots Phases '''
    def __init__(self):
        ''' initializes empty container for phases '''
        super().__init__()

        try:
            self[CORRELATED] = Phase(CORRELATED, CORRELATED_TOLERANCES, **CORRELATED_PLOT_PREFS)
            self[LOCALIZED]  = Phase(LOCALIZED , LOCALIZED_TOLERANCES , **LOCALIZED_PLOT_PREFS)
            self[ANTIFERRO]  = Phase(ANTIFERRO , ANTIFERRO_TOLERANCES , **ANTIFERRO_PLOT_PREFS)
            self[DROPLET]    = Phase(DROPLET   , DROPLET_TOLERANCES   , **DROPLET_PLOT_PREFS)
        except TypeError:
            logger = logging.getLogger(__name__)
            logger.error('phase initialization failing')
            raise TypeError

        # every loaded point: (x, y, phase name, candidate phase names, reasons)
        self.points = []


    def load(self, analysis, configuration, sigmas = CLASSIFICATION_SIGMAS):
        ''' classifies a point and adds it to its phase

            analysis : Analysis
                holds statistics, their errors and equilibration checks

            configuration : ParameterDict
                holds configuration parameters

            sigmas : float
                margin, in standard errors, a point must keep from a phase's
                boundaries to be assigned to it

            returns:
            --------
            name : string
                the phase's name, 'uncertain' or 'unclassified'

            notes:
            ------
            A point is assigned to a phase only if it lies inside exactly one
            phase by the margin, is not within the margin of any other phase,
            and passes the equilibration checks. Otherwise, if any phase could
            contain it, it is uncertain; if none could, it is unclassified.
        '''
        memberships = {phase.key.name : phase.membership(analysis, sigmas) for phase in self.values()}
        inside      = [name for name, m in memberships.items() if m == INSIDE]
        near        = [name for name, m in memberships.items() if m == NEAR]
        candidates  = inside + near

        reasons = []
        if len(inside) > 1:
            reasons.append('inside overlapping phases')
        if near:
            reasons.append('within {:g} standard errors of a boundary of: {}'.format(sigmas, ', '.join(near)))
        reasons += analysis.equilibration_problems()

        if len(inside) == 1 and not reasons:
            name = inside[0]
            [phase for phase in self.values() if phase.key.name == name][0].add(configuration)
        elif candidates:
            name = UNCERTAIN.name
        else:
            name = UNCLASSIFIED.name

        self.points.append((configuration[X].values[0], configuration[Y].values[0], name, candidates, reasons))
        return name


    def summary(self):
        ''' number of points of each classification, e.g. {'droplet' : 3, 'uncertain' : 1} '''
        counts = {}
        for (_, _, name, _, _) in self.points:
            counts[name] = counts.get(name, 0) + 1
        return counts


    def write_csv(self, output_file):
        ''' writes every point's classification, candidate phases and reasons '''
        with open(output_file, 'w', newline = '') as f:
            wtr = csv.writer(f)
            wtr.writerow(['x', 'y', 'phase', 'candidates', 'reasons'])
            for (x, y, name, candidates, reasons) in self.points:
                wtr.writerow([x, y, name, ' '.join(candidates), '; '.join(reasons)])

    def plot(self, output_file):
        ''' plots phases

            parameters:
            -----------
            output_file : string
                file to write plot
        '''
        # create subplot axes 
        fig  = plt.figure(**PLOT_FIGURE_PREFS)
        ax   = fig.add_axes(PLOT_AXES_PREFS) 

        # the settings give label text as 's'; pass it positionally, since
        # its keyword name differs between matplotlib versions
        for draw, prefs in ((plt.title, PLOT_TITLE_PREFS), (plt.xlabel, PLOT_XLABEL_PREFS), (plt.ylabel, PLOT_YLABEL_PREFS)):
            prefs = dict(prefs)
            draw(prefs.pop('s'), **prefs)
        plt.xlim(*PLOT_XLIM_PREFS)
        plt.ylim(*PLOT_YLIM_PREFS)
        plt.tick_params(**PLOT_MAJOR_TICK_PREFS)
        plt.tick_params(**PLOT_MINOR_TICK_PREFS)

        for phase in self.values():
            # wrap in try block
            x_coordinates = [parameter.values for parameter in phase.values if parameter.key == X][0]
            y_coordinates = [parameter.values for parameter in phase.values if parameter.key == Y][0]

            ax.scatter(x_coordinates, y_coordinates, color = phase.color, alpha = phase.alpha,
                       marker = phase.marker, label = phase.key.name)

        # points not assigned a phase
        for key, prefs in ((UNCERTAIN, UNCERTAIN_PLOT_PREFS), (UNCLASSIFIED, UNCLASSIFIED_PLOT_PREFS)):
            points = [(x, y) for (x, y, name, _, _) in self.points if name == key.name]
            if points:
                ax.scatter([x for (x, _) in points], [y for (_, y) in points], label = key.name, **prefs)

        if self.points:
            ax.legend(loc = 'best', fontsize = 8)
        plt.savefig(output_file, format = 'eps', dpi = 1000)
        plt.close()
