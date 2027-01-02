''' configuration files: one configuration per row

    A configuration file is a csv file whose header names its columns. The
    columns of REQUIRED must be present in every row; the others are optional,
    and an empty cell counts as absent. Unknown columns are ignored.
'''

import csv
import os
from dataclasses import dataclass, fields
from typing import Optional

from bibtools.starts import RANDOM, STARTS


REQUIRED = ('volume', 'time', 'period', 'burn', 'x', 'y', 'batch')

# the abbreviation of each column in data directory names, e.g.
# V_4000_T_80_P_4000_B_50/X_1.5_Y_7.0
TOKENS = {'volume': 'V', 'time': 'T', 'period': 'P', 'burn': 'B', 'x': 'X', 'y': 'Y', 'batch': 'S'}

# with auto, the default max_batch is this many times batch
AUTO_MAX_BATCH_FACTOR = 100


class ConfigError(Exception):
    ''' a configuration row is missing a column or has an invalid value '''


@dataclass(frozen = True)
class Config:
    volume: int                        # total volume
    time: int                          # number of slices
    period: int                        # attempted moves between samples
    burn: int                          # burn-in, in periods
    x: float                           # coupling b1
    y: float                           # coupling b2
    batch: int                         # samples to collect (with auto, the least)
    rng_seed: Optional[int] = None     # base seed making the runs reproducible
    auto: bool = False                 # size burn-in and samples automatically
    max_batch: Optional[int] = None    # with auto, the most samples to collect
    minimum_volume: int = 1            # least volume of a slice
    save_interval: int = 100000        # samples per data file
    format: str = 'binary'             # of the data files: binary or csv
    start: str = RANDOM                # the burn-in's first configuration (bibtools.starts)

    @classmethod
    def from_row(cls, row):
        ''' the configuration of a row of a configuration file (a dict of
            column name to text); raises ConfigError '''
        present = {name: text.strip() for name, text in row.items()
                   if name is not None and text is not None and text.strip() != ''}

        missing = [name for name in REQUIRED if name not in present]
        if missing:
            raise ConfigError('missing required parameter(s): {}'.format(', '.join(missing)))

        values = {}
        for field in fields(cls):
            if field.name not in present:
                continue
            text = present[field.name]
            if field.name in ('format', 'start'):
                values[field.name] = text
                continue
            kind = float if field.name in ('x', 'y') else int
            try:
                value = kind(text)
            except ValueError:
                raise ConfigError('{} must be {}, not {!r}'.format(
                    field.name, 'a number' if kind is float else 'an integer', text)) from None
            values[field.name] = bool(value) if field.name == 'auto' else value

        config = cls(**values)
        config.validate()
        return config

    def validate(self):
        checks = ((self.time >= 3, 'time must be at least 3'),
                  (self.minimum_volume >= 1, 'minimum_volume must be at least 1'),
                  (self.volume >= self.time * self.minimum_volume, 'volume must be at least time x minimum_volume'),
                  (self.period >= 1, 'period must be at least 1'),
                  (self.burn >= 1, 'burn must be at least 1'),
                  (self.batch >= 1, 'batch must be at least 1'),
                  (self.save_interval >= 1, 'save_interval must be at least 1'),
                  (self.rng_seed is None or self.rng_seed >= 0, 'rng_seed must not be negative'),
                  (self.max_batch is None or self.max_batch >= self.batch, 'max_batch must be at least batch'),
                  (self.format in ('binary', 'csv'), 'format must be binary or csv'),
                  (self.start in STARTS, 'start must be one of {}'.format(', '.join(STARTS))))
        for ok, message in checks:
            if not ok:
                raise ConfigError(message)

    def max_samples(self):
        ''' with auto, the most samples to collect '''
        return self.max_batch if self.max_batch is not None else AUTO_MAX_BATCH_FACTOR * self.batch

    def token(self, name):
        ''' e.g. V_4000 for volume '''
        return '{}_{}'.format(TOKENS[name], getattr(self, name))

    def start_token(self):
        ''' e.g. start_droplet; none for a random start, whose names and
            seeds predate the start column '''
        return [] if self.start == RANDOM else ['start_{}'.format(self.start)]

    def chain_key(self):
        ''' identifies the rows whose chains may share data: the same volume,
            slices, period, point and start. Such rows reuse each other's
            burn-in, so they must run one after another, in order. '''
        return tuple([self.token(name) for name in ('volume', 'time', 'period', 'x', 'y')] + self.start_token())

    def chain_identity(self):
        ''' identifies the chain in the derivation of its runs' seeds '''
        return '|'.join([self.token(name) for name in ('volume', 'time', 'period', 'burn', 'x', 'y')] + self.start_token())

    def parameters_dir(self, burn = None):
        ''' e.g. V_4000_T_80_P_4000_B_50, or with another burn-in '''
        burn = self.burn if burn is None else burn
        return '_'.join([self.token('volume'), self.token('time'), self.token('period'), 'B_{}'.format(burn)])

    def point_dir(self):
        ''' e.g. X_1.5_Y_7.0, or X_1.5_Y_7.0_start_droplet '''
        return '_'.join([self.token('x'), self.token('y')] + self.start_token())

    def directory(self, base, burn = None):
        ''' the configuration's directory under base (a project's data or
            analyses directory) '''
        return os.path.join(base, self.parameters_dir(burn), self.point_dir())

    def analysis_file(self, base):
        return os.path.join(self.directory(base), '{}.csv'.format(self.token('batch')))

    def rows(self):
        ''' (name, values) pairs, as written at the top of an analysis file '''
        for field in fields(self):
            value = getattr(self, field.name)
            if value is None:
                yield field.name, []
            else:
                yield field.name, [int(value) if isinstance(value, bool) else value]

    def __str__(self):
        shown = ['{} : {:>6}'.format(field.name, '' if getattr(self, field.name) is None else
                                     int(getattr(self, field.name)) if field.name == 'auto' else getattr(self, field.name))
                 for field in fields(self) if field.name not in ('save_interval', 'format', 'start')]
        if self.start != RANDOM:
            shown.append('start : {}'.format(self.start))
        return ' | '.join(shown)


def read_rows(path):
    ''' the rows of a configuration file, as dicts of column name to text;
        raises OSError '''
    with open(path, newline = '') as f:
        return list(csv.DictReader(f))
