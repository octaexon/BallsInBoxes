''' a chain's samples, as the simulator writes them

    A chain's directory holds sample files in either of the simulator's
    formats (src/writer.h): gzip-compressed binary (.bin.gz), or csv, each
    line a sample ID followed by the slice volumes. A chain may mix them.
    Files are named by their first sample ID (older versions named csv files
    by timestamps), so samples are always put in order by ID, not by file
    name.
'''

import gzip
import os
import re
import struct
import zlib

import numpy as np


# file in each data directory recording the seed of every simulator run;
# not .csv, since every csv file in a data directory is read as samples
SEEDS_FILE = 'seeds.tsv'

ID_NAME = re.compile(r'^\d{12}\.(csv|bin\.gz)$')
EXTENSIONS = ('.csv', '.bin.gz')

# header of a binary file: magic, version, slices, bytes per volume, first
# sample ID, number of samples
HEADER = struct.Struct('<4sIIIQQ')
MAGIC = b'BIBS'
VOLUME_TYPES = {2: np.dtype('<u2'), 4: np.dtype('<u4')}


class DataError(Exception):
    ''' a chain's files are unreadable or inconsistent '''


def sample_files(directory):
    ''' the sample files of a directory, sorted by name; empty if it is absent '''
    try:
        names = os.listdir(directory)
    except FileNotFoundError:
        return []
    return sorted(os.path.join(directory, name) for name in names if name.endswith(EXTENSIONS))


def read_file(path):
    ''' a file's rows as a 2d integer array: ID, then the slice volumes '''
    if path.endswith('.bin.gz'):
        return read_binary(path)
    with open(path) as f:
        text = f.read().strip()
    if not text:
        return np.empty((0, 0), dtype = np.int64)
    lines = text.count('\n') + 1
    # one flat list of numbers, then one row per line
    values = np.array(text.replace('\n', ',').split(','), dtype = np.int64)
    width = text.split('\n', 1)[0].count(',') + 1
    if values.size != lines * width:
        raise DataError('rows of different lengths in {}'.format(path))
    return values.reshape(lines, width)


def read_binary(path):
    ''' a binary file's rows, as read_file; raises DataError '''
    try:
        with open(path, 'rb') as f:
            data = gzip.decompress(f.read())
    except (OSError, EOFError, zlib.error) as err:
        raise DataError('unreadable file {}: {}'.format(path, err)) from None
    if len(data) < HEADER.size:
        raise DataError('truncated file {}'.format(path))
    magic, version, slices, width, first_id, count = HEADER.unpack_from(data)
    if magic != MAGIC or version != 1 or width not in VOLUME_TYPES:
        raise DataError('not a sample file of a known version: {}'.format(path))
    if len(data) != HEADER.size + count * slices * width:
        raise DataError('truncated file {}'.format(path))

    rows = np.empty((count, slices + 1), dtype = np.int64)
    rows[:, 0] = np.arange(first_id, first_id + count)
    rows[:, 1:] = np.frombuffer(data, dtype = VOLUME_TYPES[width], offset = HEADER.size).reshape(count, slices)
    return rows


def load_chain(directory):
    ''' a chain's samples in chain order

        returns:
        --------
        (ids, samples) : 1d and 2d integer arrays; both empty if there are
            no samples

        raises:
        -------
        DataError : unreadable files, files of different widths, or
            duplicate sample IDs
    '''
    arrays = []
    for path in sample_files(directory):
        try:
            rows = read_file(path)
        except ValueError as err:
            raise DataError('invalid entries in {}: {}'.format(path, err)) from None
        if rows.size:
            arrays.append(rows)

    if not arrays:
        return np.empty(0, dtype = np.int64), np.empty((0, 0), dtype = np.int64)
    if len({a.shape[1] for a in arrays}) > 1:
        raise DataError('files with different numbers of slices in {}'.format(directory))

    rows = np.concatenate(arrays)
    rows = rows[np.argsort(rows[:, 0], kind = 'stable')]
    ids = rows[:, 0]
    if np.any(ids[1:] == ids[:-1]):
        raise DataError('duplicate samples in chain loaded from {}'.format(directory))
    return ids, rows[:, 1:]


def last_sample(directory):
    ''' the chain's last sample as (id, volumes), or None if there is none '''
    files = sample_files(directory)
    if files and all(ID_NAME.match(os.path.basename(path)) for path in files):
        # named by first ID: the last file holds the last sample
        rows = read_file(files[-1])
        if rows.size:
            last = rows[np.argmax(rows[:, 0])]
            return int(last[0]), [int(v) for v in last[1:]]
    ids, samples = load_chain(directory)
    if not ids.size:
        return None
    return int(ids[-1]), [int(v) for v in samples[-1]]

