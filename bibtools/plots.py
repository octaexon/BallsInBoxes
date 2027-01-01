''' plots: the phase diagram and observables along a line of points

    matplotlib is imported only here, when a plot is drawn.
'''

import math

from bibtools.phases import PHASES, UNCERTAIN, UNCLASSIFIED


# marker of each phase, and its colour as (colormap, index)
PHASE_STYLES = {
    'correlated':        {'colormap': ('RdYlGn', 255),  'marker': (6, 1)},
    'localized':         {'colormap': ('autumn', 255),  'marker': (4, 1)},
    'antiferromagnetic': {'colormap': ('seismic', 50),  'marker': (5, 1)},
    'droplet':           {'colormap': ('seismic', 200), 'marker': (3, 1)},
}
PHASE_ALPHA = 0.5
# uncertain points are drawn hollow, unclassified ones as crosses
OTHER_STYLES = {
    UNCERTAIN:    {'facecolors': 'none', 'edgecolors': 'grey', 'alpha': 0.9, 'marker': 'o'},
    UNCLASSIFIED: {'color': 'grey', 'alpha': 0.9, 'marker': 'x'},
}

# axes of the phase diagram
PHASE_XLIM = (-2.5, 2.5)
PHASE_YLIM = (-25, 25)

TICKS = ({'axis': 'both', 'which': 'major', 'labelsize': 10},
         {'axis': 'both', 'which': 'minor', 'labelsize': 8})


def _pyplot():
    import matplotlib
    import matplotlib.pyplot as plt
    return matplotlib, plt


def plot_phase_diagram(points, path):
    ''' plots classified points (bibtools.phases.Point) as an eps file '''
    matplotlib, plt = _pyplot()
    fig = plt.figure(figsize = (6, 6), facecolor = 'white')
    ax = fig.add_axes([0.14, 0.10, 0.78, 0.82])
    ax.set_title(r'$phase\ diagram$', fontsize = 18)
    ax.set_xlabel('$b_1$', fontsize = 15)
    ax.set_ylabel('$b_2$', fontsize = 15)
    ax.set_xlim(*PHASE_XLIM)
    ax.set_ylim(*PHASE_YLIM)
    for ticks in TICKS:
        ax.tick_params(**ticks)

    for name in PHASES:
        style = PHASE_STYLES[name]
        colormap, index = style['colormap']
        chosen = [p for p in points if p.phase == name]
        ax.scatter([p.x for p in chosen], [p.y for p in chosen], color = matplotlib.colormaps[colormap](index),
                   alpha = PHASE_ALPHA, marker = style['marker'], label = name)

    for name, style in OTHER_STYLES.items():
        chosen = [p for p in points if p.phase == name]
        if chosen:
            ax.scatter([p.x for p in chosen], [p.y for p in chosen], label = name, **style)

    if points:
        ax.legend(loc = 'best', fontsize = 8)
    fig.savefig(path, format = 'eps', dpi = 1000)
    plt.close(fig)


def plot_observable(name, xs, ys, values, errors, path):
    ''' plots an observable along a line of points with fixed x or fixed y, as
        an eps file, with error bars where errors are known (nan draws none);
        raises ValueError if neither coordinate is fixed '''
    if len(set(xs)) == 1:
        varying, fixed, along, at = 'b_2', 'b_1', ys, xs[0]
    elif len(set(ys)) == 1:
        varying, fixed, along, at = 'b_1', 'b_2', xs, ys[0]
    else:
        raise ValueError('points lie on no line of fixed x or fixed y')

    ordered = sorted(zip(along, values, errors))
    _, plt = _pyplot()
    fig = plt.figure(figsize = (6, 4), facecolor = 'white')
    ax = fig.add_axes([0.17, 0.15, 0.75, 0.79])
    ax.set_xlabel('${}$ @ ${} = {}$'.format(varying, fixed, at), fontsize = 15)
    ax.set_ylabel('$\\{}$'.format(name), fontsize = 15)
    for ticks in TICKS:
        ax.tick_params(**ticks)
    ax.errorbar([a for a, _, _ in ordered], [v for _, v, _ in ordered],
                yerr = [e if e is not None else math.nan for _, _, e in ordered], capsize = 2)
    fig.savefig(path, format = 'eps', dpi = 1000)
    plt.close(fig)
