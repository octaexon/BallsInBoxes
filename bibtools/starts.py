''' starting configurations: the slice volumes a chain's burn-in begins from

    A configuration's start column chooses one; random, the default, leaves
    the simulator to draw one uniformly. The others put the chain in one
    phase, so that runs of the same point from different starts show whether
    it has more than one (metastable) phase:
        localized  : one slice holds all the volume the minimum allows
        droplet    : DROPLET_FRACTION of the slices, side by side, share it
        antiferro  : every other slice shares it
    In each, the other slices hold the minimum volume, and the volume is
    shared as evenly as whole numbers allow.
'''

RANDOM = 'random'
STARTS = (RANDOM, 'localized', 'droplet', 'antiferro')

# a droplet start's width, as a fraction of the slices
DROPLET_FRACTION = 1 / 8


def share(total, parts):
    ''' total split into parts as evenly as whole numbers allow, the larger first '''
    quotient, remainder = divmod(total, parts)
    return [quotient + 1] * remainder + [quotient] * (parts - remainder)


def holders(start, slices):
    ''' the indices of the slices holding more than the minimum volume '''
    if start == 'localized':
        return [0]
    if start == 'droplet':
        return list(range(max(2, round(slices * DROPLET_FRACTION))))
    if start == 'antiferro':
        # with an odd number of slices the last would neighbour the first
        return list(range(0, slices - slices % 2, 2))
    raise ValueError('no volumes for start {!r}'.format(start))


def start_volumes(config):
    ''' the slice volumes of the configuration's start; None for random '''
    if config.start == RANDOM:
        return None
    volumes = [config.minimum_volume] * config.time
    chosen = holders(config.start, config.time)
    spare = config.volume - config.minimum_volume * config.time
    for index, extra in zip(chosen, share(spare, len(chosen))):
        volumes[index] += extra
    return volumes
