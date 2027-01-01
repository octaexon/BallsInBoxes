''' tests for phase classification with uncertainty, and equilibration checks '''

import csv
import logging
import math
import os
import shutil
import sys
import tempfile
import unittest

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))

from bibtools.analysis      import Analysis
from bibtools.chainstats    import drift
from bibtools.configuration import Configuration
from bibtools.diagram       import Diagram
from bibtools.defaults      import (CORRELATED, GAMMA, BURN_TAUS, MINIMUM_BURN_TAUS)

ROW = {'volume': '200', 'time': '10', 'period': '20', 'burn': '50',
       'x': '0.5', 'y': '0.5', 'batch': '400'}


def analysis(gamma, sigma, delta, errors = None, burn_taus = None, drifts = None):
    ''' an Analysis holding the given statistics; errors etc. absent if None '''
    values = {'gamma': [str(gamma)], 'sigma': [str(sigma)], 'delta': [str(delta)]}
    if errors is not None:
        for name, error in zip(('gamma', 'sigma', 'delta'), errors):
            values[name + '_error'] = [str(error)]
    if burn_taus is not None:
        values['burn_taus'] = [str(burn_taus)]
    if drifts is not None:
        for name, d in zip(('gamma', 'sigma', 'delta'), drifts):
            values[name + '_drift'] = [str(d)]
    a = Analysis()
    a.set_values_from_dict(values)
    return a


def configuration(x = 0.5, y = 0.5):
    cfg = Configuration()
    cfg.set_values_from_dict(dict(ROW, x = str(x), y = str(y)))
    return cfg


# default phase ranges (bibtools/defaults.py): gamma >= 0.005 is correlated;
# below that, sigma >= 0.2 is localized, otherwise delta < 0.2 is
# antiferromagnetic and delta >= 0.2 droplet

class TestClassification(unittest.TestCase):

    def classify(self, a, diagram = None):
        diagram = diagram or Diagram()
        return diagram.load(a, configuration()), diagram

    def test_clearly_inside_one_phase(self):
        name, _ = self.classify(analysis(0.3, 0.1, 0.5, errors = (0.001, 0.001, 0.001)))
        self.assertEqual(name, 'correlated')

    def test_near_boundary_is_uncertain(self):
        # gamma = 0.006 is 1 standard error above the correlated boundary 0.005
        name, diagram = self.classify(analysis(0.006, 0.1, 0.5, errors = (0.001, 0.001, 0.001)))
        self.assertEqual(name, 'uncertain')
        x, y, _, candidates, reasons = diagram.points[0]
        self.assertEqual(sorted(candidates), ['correlated', 'droplet'])
        self.assertIn('within 2 standard errors', reasons[0])

    def test_far_from_boundary_by_errors_is_certain(self):
        # same value, but 10 standard errors from the boundary
        name, _ = self.classify(analysis(0.006, 0.1, 0.5, errors = (0.0001, 0.001, 0.001)))
        self.assertEqual(name, 'correlated')

    def test_without_errors_classifies_as_before(self):
        # analyses written before errors existed: plain range test
        name, _ = self.classify(analysis(0.006, 0.1, 0.5))
        self.assertEqual(name, 'correlated')

    def test_natural_limits_are_not_boundaries(self):
        # gamma and delta sit at their limit of 0, the antiferromagnetic phase's
        # lower bound: no error can push them across it
        name, _ = self.classify(analysis(0.0, 0.1, 0.0, errors = (0.0001, 0.001, 0.001)))
        self.assertEqual(name, 'antiferromagnetic')

    def test_unclassified(self):
        diagram = Diagram()
        diagram[CORRELATED][GAMMA].values = [0.5, 1.0]
        name, _ = self.classify(analysis(0.3, 0.1, 0.5, errors = (0.001, 0.001, 0.001)), diagram)
        self.assertEqual(name, 'unclassified')

    def test_short_burn_in_is_uncertain(self):
        name, diagram = self.classify(analysis(0.3, 0.1, 0.5, errors = (0.001, 0.001, 0.001), burn_taus = 2.0))
        self.assertEqual(name, 'uncertain')
        self.assertEqual(diagram.points[0][3], ['correlated'])
        self.assertIn('burn-in of only 2.0 autocorrelation times', diagram.points[0][4][0])

    def test_drift_is_uncertain(self):
        name, diagram = self.classify(analysis(0.3, 0.1, 0.5, errors = (0.001, 0.001, 0.001),
                                               burn_taus = 100.0, drifts = (0.5, 4.2, 1.0)))
        self.assertEqual(name, 'uncertain')
        self.assertIn('sigma drifts', diagram.points[0][4][0])

    def test_assigned_points_are_plotted_in_their_phase(self):
        diagram = Diagram()
        diagram.load(analysis(0.3, 0.1, 0.5, errors = (0.001, 0.001, 0.001)), configuration(x = 1.5, y = 2.5))
        diagram.load(analysis(0.006, 0.1, 0.5, errors = (0.001, 0.001, 0.001)), configuration(x = 0.5, y = 0.5))
        x_values = [p.values for p in diagram[CORRELATED].values][0]
        self.assertEqual(x_values, [1.5])
        self.assertEqual(diagram.summary(), {'correlated': 1, 'uncertain': 1})


class TestDiagramOutput(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def test_csv_and_plot(self):
        diagram = Diagram()
        diagram.load(analysis(0.3, 0.1, 0.5, errors = (0.001, 0.001, 0.001)), configuration(x = 1.0))
        diagram.load(analysis(0.006, 0.1, 0.5, errors = (0.001, 0.001, 0.001)), configuration(x = 2.0))

        output = os.path.join(self.tmp, 'phases.csv')
        diagram.write_csv(output)
        with open(output) as f:
            rows = list(csv.DictReader(f))
        self.assertEqual([(r['x'], r['phase']) for r in rows], [('1.0', 'correlated'), ('2.0', 'uncertain')])
        self.assertEqual(rows[1]['candidates'], 'correlated droplet')

        import matplotlib
        matplotlib.use('Agg')
        plot = os.path.join(self.tmp, 'phases.eps')
        diagram.plot(plot)
        self.assertGreater(os.path.getsize(plot), 0)


class TestEquilibrationChecks(unittest.TestCase):

    def setUp(self):
        logging.disable(logging.WARNING)

    def tearDown(self):
        logging.disable(logging.NOTSET)

    def samples(self, rng, count, slices = 4, volume = 40):
        ''' independent random configurations '''
        cuts = np.sort(rng.choice(np.arange(1, volume), size = (count, slices - 1)), axis = 1)
        edges = np.concatenate([np.zeros((count, 1), int), cuts, np.full((count, 1), volume)], axis = 1)
        sizes = np.diff(edges, axis = 1)
        # keep configurations with no empty slice
        return sizes[(sizes > 0).all(axis = 1)]

    def test_stationary_chain_passes(self):
        a = Analysis()
        a.analyse(self.samples(np.random.default_rng(1), 4000), burn = 100)
        self.assertEqual(a.equilibration_problems(), [])
        # independent samples: tau ~ 1, so a burn-in of 100 is ~100 taus
        self.assertGreater(a[BURN_TAUS].values[0], 50)

    def test_short_burn_in_reported(self):
        a = Analysis()
        a.analyse(self.samples(np.random.default_rng(2), 4000), burn = 5)
        problems = a.equilibration_problems()
        self.assertEqual(len(problems), 1)
        self.assertIn('burn-in', problems[0])

    def test_drifting_chain_reported(self):
        # one slice grows steadily through the chain: the volume profile drifts
        rng = np.random.default_rng(3)
        chain = self.samples(rng, 4000, volume = 400)
        smallest = np.linspace(1, 60, len(chain)).astype(int)
        chain[:, 0] = smallest
        chain[:, 1] = 400 - chain[:, 0] - chain[:, 2] - chain[:, 3]
        chain = chain[(chain > 0).all(axis = 1)]
        a = Analysis()
        a.analyse(chain, burn = 1000)
        self.assertTrue(any('drifts' in p for p in a.equilibration_problems()))

    def test_without_burn_or_drift_no_problems(self):
        # analyses from older versions lack these statistics
        self.assertEqual(analysis(0.3, 0.1, 0.5).equilibration_problems(), [])

    def test_threshold(self):
        self.assertEqual(analysis(0.3, 0.1, 0.5, burn_taus = MINIMUM_BURN_TAUS).equilibration_problems(), [])


class TestDrift(unittest.TestCase):

    def test_stationary_rarely_exceeds_three(self):
        rng = np.random.default_rng(4)
        values = [drift(rng.standard_normal(1000)) for _ in range(500)]
        # |z| > 3 has probability 0.3% for a stationary series
        self.assertLess(np.mean(np.array(values) > 3.0), 0.02)

    def test_trend(self):
        rng = np.random.default_rng(5)
        series = rng.standard_normal(2000) + np.linspace(0, 2, 2000)
        # well above the threshold of 3 (the trend also inflates the errors)
        self.assertGreater(drift(series), 5)

    def test_constant_and_short(self):
        self.assertEqual(drift(np.ones(100)), 0.0)
        self.assertTrue(math.isnan(drift([1.0, 2.0])))


if __name__ == '__main__':
    unittest.main()
