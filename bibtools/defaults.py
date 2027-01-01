''' central file for default values '''

from matplotlib.pyplot import cm

from bibtools.key       import ParameterKey
from bibtools.parameter import Parameter



## NAMES ##

# root project directory
PROJECT_DIR      = 'test/project'
# subdirectories of project containing major subparts 
DATA_DIR         = 'data'
ANALYSES_DIR     = 'analyses'
PLOTS_DIR        = 'plots'
# default configuration file
CONFIG_FILE      = 'test/test_config.csv'

# executable for simulator
SIMULATION_EXEC  = 'bin/bib3d'




## CONFIGURATION PARAMETER KEYS  ##

VOLUME           = ParameterKey('volume'          , int  , 'V')
TIME             = ParameterKey('time'            , int  , 'T')
PERIOD           = ParameterKey('period'          , int  , 'P')
BURN             = ParameterKey('burn'            , int  , 'B')
X                = ParameterKey('x'               , float, 'X')
Y                = ParameterKey('y'               , float, 'Y')
BATCH            = ParameterKey('batch'           , int  , 'S')
# optional: base seed making the whole pipeline reproducible
RNG_SEED         = ParameterKey('rng_seed'        , int  , 'RS')
# optional: 1 to size burn-in and sample count automatically (bibtools/autoburn.py)
AUTO             = ParameterKey('auto'            , int  , 'AU')
# optional: with auto, the most samples to collect; default AUTO_MAX_BATCH_FACTOR * batch
MAX_BATCH        = ParameterKey('max_batch'       , int  , 'MB')


## SIMULATION PARAMETER KEYS ##

MINIMUM_VOLUME   = ParameterKey('minimum_volume'  , int  , 'MV')
MATRIX_DIMENSION = ParameterKey('matrix_dimension', int  , 'MD')
SAVE_INTERVAL    = ParameterKey('save_interval'   , int  , 'SI')
# seed of a single simulator run, derived from RNG_SEED or drawn at random
RUN_SEED         = ParameterKey('run_seed'        , int  , 'RN')

## SIMULATION PARAMETER VALUES ##
MINIMUM_VOLUME_VALUE   = 1
MATRIX_DIMENSION_VALUE = 2000
SAVE_INTERVAL_VALUE    = 100000


## PATH PARAMETER KEYS ##

OUTPUT_PATH      = ParameterKey('output_path'     , str  , 'OP')

# file in each data directory recording the seed of every simulator run;
# not .csv, since every csv file in a data directory is read as samples
SEEDS_FILE       = 'seeds.tsv'


## DATA PARAMETER KEYS ##

SEED             = ParameterKey('seed'            , int  , 'DS')


## STATISTICS PARAMETERS KEYS ##

GAMMA            = ParameterKey('gamma'           , float, 'GA')
SIGMA            = ParameterKey('sigma'           , float, 'SI')
DELTA            = ParameterKey('delta'           , float, 'DE')
AVG_DATA         = ParameterKey('avg_data'        , float, 'AD')
AVG_CENTRED_DATA = ParameterKey('avg_centred_data', float, 'ACD')

# statistical errors of the observables, and their integrated autocorrelation
# times in units of samples (see bibtools/chainstats.py)
GAMMA_ERROR      = ParameterKey('gamma_error'     , float, 'GAE')
SIGMA_ERROR      = ParameterKey('sigma_error'     , float, 'SIE')
DELTA_ERROR      = ParameterKey('delta_error'     , float, 'DEE')
GAMMA_TAU        = ParameterKey('gamma_tau'       , float, 'GAT')
SIGMA_TAU        = ParameterKey('sigma_tau'       , float, 'SIT')
DELTA_TAU        = ParameterKey('delta_tau'       , float, 'DET')

# samples discarded as extra burn-in (auto), and samples analysed
DISCARDED        = ParameterKey('discarded'       , int  , 'DI')
SAMPLES_USED     = ParameterKey('samples_used'    , int  , 'SU')

# error key of each observable
ERROR_KEYS       = {GAMMA : GAMMA_ERROR, SIGMA : SIGMA_ERROR, DELTA : DELTA_ERROR}

# equilibration checks (see Analysis.equilibration_problems)
# burn-in length in units of the longest autocorrelation time
BURN_TAUS        = ParameterKey('burn_taus'       , float, 'BT')
# difference between the means of the first and second halves of the chain,
# in standard errors
GAMMA_DRIFT      = ParameterKey('gamma_drift'     , float, 'GAD')
SIGMA_DRIFT      = ParameterKey('sigma_drift'     , float, 'SID')
DELTA_DRIFT      = ParameterKey('delta_drift'     , float, 'DED')
DRIFT_KEYS       = {GAMMA : GAMMA_DRIFT, SIGMA : SIGMA_DRIFT, DELTA : DELTA_DRIFT}

## RELIABILITY THRESHOLDS ##

# burn-in should last at least this many autocorrelation times
MINIMUM_BURN_TAUS     = 20.0
# with auto, sampling continues until this many samples per autocorrelation
# time remain after the burn-in (twice the level below which errors are
# reported unreliable), up to max_batch samples
TARGET_SAMPLES_PER_TAU = 100.0
AUTO_MAX_BATCH_FACTOR  = 100
# with auto, each extension aims this far past the currently estimated need,
# since the estimate of tau usually grows as the chain does
AUTO_OVERSHOOT         = 1.25
# halves of a chain differing by more than this many standard errors
# indicate drift: the chain has not equilibrated
MAXIMUM_DRIFT_SIGMAS  = 3.0
# a point is assigned to a phase only if each statistic lies inside the phase's
# range by at least this many standard errors; points nearer a boundary, or
# failing an equilibration check, are classified as uncertain
CLASSIFICATION_SIGMAS = 2.0
# every observable lies in [0, 1]; range bounds at these limits are not
# boundaries a point could cross
OBSERVABLE_LIMITS     = {GAMMA : (0.0, 1.0), SIGMA : (0.0, 1.0), DELTA : (0.0, 1.0)}


CORRELATED   = ParameterKey('correlated'        , Parameter, 'CORR')
LOCALIZED    = ParameterKey('localized'         , Parameter, 'LOCA')
ANTIFERRO    = ParameterKey('antiferromagnetic' , Parameter, 'ANTI')
DROPLET      = ParameterKey('droplet'           , Parameter, 'DROP')
# points that cannot be assigned a single phase reliably
UNCERTAIN    = ParameterKey('uncertain'         , Parameter, 'UNCE')
# points inside no phase's ranges
UNCLASSIFIED = ParameterKey('unclassified'      , Parameter, 'UNCL')



# Phase object arguments are: name, gamma range, delta range, sigma range
# theoretic values of (gamma, sigma, delta)   [V = total_volume, W = width of droplet]
# correlated :        (>0.0 , ~1/V , >0.0)
# localized  :        (=0.0 , =1.0 , =0.0)
# antiferro  :        (=0.0 , ~2/V , =0.0)
# droplet    :        (=0.0 , ~1/W , >0.0)

# however convergence is bad, so interval must be made rather wide
# this could cause a problem with identifying antiferrormagnetic phase
# as it differs from the localized phase only by sigma parameter

# gamma > 0.0 is enough to pick out correlated phase
CORRELATED_TOLERANCES = {GAMMA : [0.005, 1.0], SIGMA : [0.0, 1.0], DELTA : [0.0, 1.0]}
# sigma ~ 1.0 is enough to pick out localized phase   #[0.995, 1.0]
LOCALIZED_TOLERANCES  = {GAMMA : [0.0, 0.005], SIGMA : [0.2, 1.0], DELTA : [0.0, 1.0]}
# finally the difference between antiferro and droplet is the differnce in delta
ANTIFERRO_TOLERANCES  = {GAMMA : [0.0, 0.005], SIGMA : [0.0, 0.2], DELTA : [0.0, 0.2]}
                                                                         #[0.0, 0.005]
DROPLET_TOLERANCES    = {GAMMA : [0.0, 0.005], SIGMA : [0.0, 0.2], DELTA : [0.2, 1.0]}



## PLOTTER ##

CORRELATED_PLOT_PREFS = {'color' : cm.RdYlGn(255) , 'alpha' : 0.5, 'marker' : (6,1)}
LOCALIZED_PLOT_PREFS  = {'color' : cm.autumn(255) , 'alpha' : 0.5, 'marker' : (4,1)}
ANTIFERRO_PLOT_PREFS  = {'color' : cm.seismic(50) , 'alpha' : 0.5, 'marker' : (5,1)}
DROPLET_PLOT_PREFS    = {'color' : cm.seismic(200), 'alpha' : 0.5, 'marker' : (3,1)}
# uncertain points are drawn hollow, unclassified ones as crosses
UNCERTAIN_PLOT_PREFS    = {'facecolors' : 'none', 'edgecolors' : 'grey', 'alpha' : 0.9, 'marker' : 'o'}
UNCLASSIFIED_PLOT_PREFS = {'color' : 'grey', 'alpha' : 0.9, 'marker' : 'x'}
