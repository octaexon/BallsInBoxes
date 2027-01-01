import hashlib
import logging
import os
import re
import secrets
from datetime import datetime
from subprocess import run

from bibtools.container import ParameterDict
from bibtools.parameter import Parameter

from bibtools.defaults  import (VOLUME, TIME, PERIOD, BURN, X, Y, BATCH, RNG_SEED, RUN_SEED, SEEDS_FILE)
from bibtools.defaults  import (AUTO, MAX_BATCH, AUTO_MAX_BATCH_FACTOR)
from bibtools.defaults  import (MINIMUM_VOLUME, MATRIX_DIMENSION, SAVE_INTERVAL)
from bibtools.defaults  import (MINIMUM_VOLUME_VALUE, MATRIX_DIMENSION_VALUE, SAVE_INTERVAL_VALUE)
from bibtools.defaults  import (OUTPUT_PATH, SEED)


class SimulationError(Exception):
    ''' the simulator executable could not be run or exited with an error '''
    pass


class Configuration(ParameterDict):
    # columns a configuration file must supply; the rest have defaults or are
    # set by the driver
    required = tuple(key.name for key in (VOLUME, TIME, PERIOD, BURN, X, Y, BATCH))

    def __init__(self):
        # initialize empty ParameterDict
        super().__init__()
        # load default parameters
        self[VOLUME]           = Parameter(VOLUME)
        self[TIME]             = Parameter(TIME)
        self[PERIOD]           = Parameter(PERIOD)
        self[BURN]             = Parameter(BURN)
        self[X]                = Parameter(X)
        self[Y]                = Parameter(Y)
        self[BATCH]            = Parameter(BATCH)
        self[RNG_SEED]         = Parameter(RNG_SEED)
        self[AUTO]             = Parameter(AUTO)
        self[MAX_BATCH]        = Parameter(MAX_BATCH)
        self[MINIMUM_VOLUME]   = Parameter(MINIMUM_VOLUME  , MINIMUM_VOLUME_VALUE)
        self[MATRIX_DIMENSION] = Parameter(MATRIX_DIMENSION, MATRIX_DIMENSION_VALUE)
        self[SAVE_INTERVAL]    = Parameter(SAVE_INTERVAL   , SAVE_INTERVAL_VALUE)
        # set per run by simulate; its position here is its position on the
        # simulator's command line
        self[RUN_SEED]         = Parameter(RUN_SEED)
        self[OUTPUT_PATH]      = Parameter(OUTPUT_PATH)
        self[SEED]             = Parameter(SEED)


    def simulate(self, simulation_exec, indexed_seed, output_path, seed_burn = None):
        ''' simulate data samples/burn

            arguments:
            ----------
            indexed_seed : list
                indexed seed

            output_path : string
                path to save simulated data
        '''
        # identifies this configuration's chain, before simulate alters period
        # and batch for burn-in or resumption
        chain_identity = '|'.join(str(self[key]) for key in (VOLUME, TIME, PERIOD, BURN, X, Y))

        if seed_burn is None:
            seed_burn = self[BURN].values[0]

        if not indexed_seed or seed_burn > self[BURN].values[0]:
            # run simulator to write one sample, with sample number 1
            # simulator should run for burn * period
            self[PERIOD].values = self[PERIOD].values[0] * self[BURN].values[0]
            self[BATCH].values  = 1

        elif seed_burn < self[BURN].values[0]:
            # there is a seed, but from an ealier burn
            # burn in the rest of the way
            self[PERIOD].values = self[PERIOD].values[0] * (self[BURN].values[0] - seed_burn)
            self[BATCH].values  = 1

            # assign seed
            self[SEED].values = indexed_seed
            # reassign seed index (would prefer this to be -1, so that seed has
            # index 0, but must alter mcmc also)
            self[SEED].values[0] = 1

        else:
            # only complete to specified batch size
            remaining = self[BATCH].values[0] - indexed_seed[0]

            # check if enough samples already generated
            if remaining <= 0:
                return

            # only strings may be passed to run
            self[BATCH].values = remaining
            self[SEED].values  = indexed_seed

        self[OUTPUT_PATH].values = output_path

        # the first sample this run writes follows the seed sample, if any
        first_sample_id = (self[SEED].values[0] if self[SEED].values else 0) + 1
        self[RUN_SEED].values = self.run_seed(chain_identity, first_sample_id)

        # pass arguments to simulator
        command = [simulation_exec] + self.to_command_line()
        try:
            result = run(command)
        except OSError as err:
            logger = logging.getLogger(__name__)
            logger.error('unable to run simulator {} ({}); has it been built with ./maker?'.format(simulation_exec, err))
            raise SimulationError() from err

        if result.returncode != 0:
            logger = logging.getLogger(__name__)
            logger.error('simulator exited with status {}'.format(result.returncode))
            raise SimulationError()

        self.record_seed(output_path, first_sample_id)


    def run_seed(self, chain_identity, first_sample_id):
        ''' seed for one simulator run

            arguments:
            ----------
            chain_identity : string
                parameters identifying the chain
            first_sample_id : int
                ID of the first sample the run writes

            returns:
            --------
            seed : int in [0, 2**63)
                with an rng_seed configured, derived from it, the chain and
                the run's first sample, so that the pipeline reproduces the
                same data and different chains or runs get unrelated seeds;
                otherwise drawn at random
        '''
        if not self[RNG_SEED].values:
            return secrets.randbits(63)

        material = '|'.join([str(self[RNG_SEED].values[0]), chain_identity, str(first_sample_id)])
        digest   = hashlib.sha256(material.encode()).digest()
        return int.from_bytes(digest[:8], 'big') >> 1


    def record_seed(self, output_path, first_sample_id):
        ''' append this run's seed to the seeds file of its data directory '''
        seeds_file = os.path.join(output_path, SEEDS_FILE)
        new_file   = not os.path.exists(seeds_file)
        with open(seeds_file, 'a') as f:
            if new_file:
                f.write('first_sample_id\tsamples\tperiod\trun_seed\trng_seed\ttime\n')
            f.write('\t'.join([str(first_sample_id),
                                str(self[BATCH].values[0]),
                                str(self[PERIOD].values[0]),
                                str(self[RUN_SEED].values[0]),
                                ' '.join(str(v) for v in self[RNG_SEED].values),
                                datetime.now().isoformat(timespec = 'seconds')]) + '\n')



    def to_command_line(self):
        ''' the simulator's command line options '''
        flags = [(VOLUME, '--volume'), (TIME, '--slices'), (PERIOD, '--period'), (X, '--x'), (Y, '--y'),
                 (BATCH, '--samples'), (MINIMUM_VOLUME, '--min-volume'), (MATRIX_DIMENSION, '--table-size'),
                 (SAVE_INTERVAL, '--per-file'), (RUN_SEED, '--seed'), (OUTPUT_PATH, '--output')]
        holder = []
        for key, flag in flags:
            holder += [flag, str(self[key].values[0])]
        if self[SEED].values:
            # the start configuration: its sample ID, then its slice volumes
            holder += ['--start-id', str(self[SEED].values[0]),
                       '--start', ','.join(str(v) for v in self[SEED].values[1:])]
        return holder



    def auto(self):
        ''' whether burn-in and sample count are sized automatically '''
        return bool(self[AUTO].values and self[AUTO].values[0])


    def max_batch(self):
        ''' with auto, the most samples to collect '''
        if self[MAX_BATCH].values:
            return self[MAX_BATCH].values[0]
        return AUTO_MAX_BATCH_FACTOR * self[BATCH].values[0]


    def chain_key(self):
        ''' identifies the rows whose chains may share data: the same volume,
            slices, period and point. Such rows reuse each other's burn-in, so
            they must run one after another, in order. '''
        return tuple(str(self[key]) for key in (VOLUME, TIME, PERIOD, X, Y))


    def generate_full_path(self, base_path):
        ''' generates folder structure

            arguments:
            -----------
            base_path : string
                relative path to base of task at hand

            methodology:
            ------------
            generate/ensure folder structure

            notes:
            ------
            generates directory structure:
                base_path -> params_path -> points_path -> files
        '''

        # subpath specified by parameters (volume, time, period, burn)
        params_sub = '_'.join([str(self[VOLUME]), str(self[TIME]), str(self[PERIOD]), str(self[BURN])])
        # subpath specified by points (x,y)
        points_sub = '_'.join([str(self[X]), str(self[Y])])


            # path to parameters directory
        params_path  = os.path.join(base_path, params_sub)
        # path to point directory
        points_path  = os.path.join(params_path, points_sub)

        try:
            os.mkdir(params_path)
        except FileExistsError:
            pass
        except FileNotFoundError as err:
            logger = logging.getLogger(__name__)
            logger.error('unable to generate parameters path {}'.format(params_path))
            raise err

        try:
            os.mkdir(points_path)
        except FileExistsError:
            pass
        except FileNotFoundError as err:
            logger = logging.getLogger(__name__)
            logger.error('unable to generate points path {}'.format(points_path))
            raise err

        return points_path


    def get_potential_seeds(self, base_path):
        ''' returns information about potential seed data

            arguments:
            ----------
            base_path : string
                relative path to base directory

            returns:
            --------
            seed_info : iterator
                yields tuples containing burn value for seed and path to seed

            notes:
            ------
            only those seeds with burn-in earlier than self[BURN] are returned
            seeds are sorted with highest burn in value first
        '''
        # subpath specified by parameters (volume, time, period, burn)
        params_regex = '_'.join([str(self[VOLUME]), str(self[TIME]), str(self[PERIOD]), BURN.token, r'(\d+)'])
        # subpath specified by points (x,y)
        points_sub = '_'.join([str(self[X]), str(self[Y])])

        base_contents = os.listdir(base_path)

        seed_info = []
        for params_sub in base_contents:
            matching = re.match(params_regex, params_sub)
            if matching:
                seed_burn = int(matching.group(1))
                seed_path = '/'.join([base_path, params_sub, points_sub])

                if seed_burn <= self[BURN].values[0] and os.path.isdir(seed_path):
                    seed_info.append((seed_burn, seed_path))

        if seed_info:
            seed_info.sort(key = lambda pair : pair[0], reverse = True)

        return iter(seed_info)




    def __str__(self):
        ''' representation for logging display '''
        return ' | '.join([repr(v) for (k, v) in self.items() if not k in [MATRIX_DIMENSION, SAVE_INTERVAL, OUTPUT_PATH, SEED, RUN_SEED]])
