# BallsInBoxes

BallsInBoxes is a Markov-Chain-Monte-Carlo simulator for a class of statistical mechanical systems known as
balls-in-boxes models.  The default weights are pertinent for capturing volume
profiles of 2+1 causal dynamical triangulations within this simpler framework.

Results of the analysis are presented in:  
[D. Benedetti](https://sites.google.com/site/dariobene/), [J. Ryan](https://github.com/octaexon) : 
[Capturing the phase diagram of (2+1)-dimensional CDT using a balls-in-boxes model](https://arxiv.org/abs/1612.09533)


## Installation

1. Either download or clone the repository.
2. Move to code root directory: `cd BallsInBoxes`
3. Run: `./maker`
to compile the C++11 source code into `bin/bib3d`.
4. Install the Python dependencies: `pip install numpy matplotlib`
(the tools require Python 3).

##### Note:
`maker` uses the system C++ compiler (make's `$(CXX)`). To choose another, run
e.g. `./maker CXX=g++-12`. `./maker clean` removes the build.

## Usage

`simulator` simulates and saves the sampling data. It is generally run as:
```bash
./simulator --project path/to/project --config path/to/config
```
Output is placed in a project `data` subdirectory, under one directory per
configuration. Each data file is named by the ID of its first sample (e.g.
`000000000001.csv`); each row holds a sample ID followed by the slice volumes.
Older data directories with timestamp-named files are still read correctly:
samples are always ordered by sample ID. Rerunning `simulator` resumes a chain
from its last saved sample.

`simulator` runs several configurations at once, one per processor by default;
`--jobs n` sets how many (`--jobs 1` runs them one after another). Rows with the
same `volume`, `time`, `period`, `x` and `y` may reuse each other's burn-in, so
they always run one after another in file order; with `rng_seed`, the data are
the same whatever the number of jobs.

If options are left unspecified, the configuration file `./test/test_config.csv`
is used and output is placed in `./test/project`. That directory is not part of
the repository, so either create it or pass `--project` and `--config`.

The configuration file is a CSV with one configuration per row. These columns are
required:

| column   | meaning                                         |
|----------|-------------------------------------------------|
| `volume` | total volume (number of balls)                  |
| `time`   | number of time slices (boxes)                   |
| `period` | attempted moves between successive samples      |
| `burn`   | burn-in, in units of `period`                   |
| `x`, `y` | couplings of the weight                         |
| `batch`  | number of samples to collect                    |

Optional columns, with defaults set in `./bibtools/defaults.py`, are
`minimum_volume` (smallest allowed slice volume, default 1), `matrix_dimension`
(size of the precomputed weight tables, default 2000), `save_interval` (samples
per data file, default 100000), `rng_seed`, and `auto` and `max_batch` (both
below). For example:
```
volume,time,period,burn,x,y,batch,rng_seed,auto
10000,30,1000,100,0.5,0.5,10000,1,1
```

### Automatic burn-in and sample count

With `auto` set to 1, `burn` and `batch` become minimums, and each chain is
sized from its own autocorrelation time `tau` (the slowest of `gamma`, `sigma`
and `delta`, in sampling periods):
- **burn-in**: leading samples are discarded until the burn-in, `burn` plus the
  discarded samples, lasts at least 20 `tau`. Discarding early samples is the
  same as burning in for longer.
- **samples**: `simulator` extends the chain until at least
  `max(batch, 100 * tau)` samples remain after the discard, or it reaches
  `max_batch` samples (default 100 times `batch`), when it warns.

`analyser` discards the same samples and analyses all the rest, recording how
many it discarded (`discarded`) and analysed (`samples_used`). If `max_batch` is
reached, raise it, or raise `period` so that successive samples are less
correlated. Rerunning `simulator` after raising `max_batch` extends the chain
where it stopped; a complete chain is left alone. The rules are in `./bibtools/autoburn.py`, the targets in
`./bibtools/defaults.py`.

### Seeds and reproducibility

Each simulator run (the burn-in, the sampling, and each later resumption) is
seeded, and its seed is recorded in `seeds.tsv` in the configuration's data
directory, with the run's first sample ID, sample count and period.

- With an `rng_seed` column, each run's seed is derived from `rng_seed`, the
  configuration and the run's first sample ID. Running the same configuration
  file again from scratch then reproduces the data exactly; different
  configurations and runs get unrelated seeds, so one `rng_seed` can be shared by
  every row.
- Without it, each run's seed is drawn at random, and `seeds.tsv` records it.

Exact reproduction needs the same C++ standard library (e.g. libstdc++ on Linux,
libc++ on macOS), since their random distributions differ, and the same sequence
of runs: collecting 500 samples at once and collecting 400 then resuming to 500
give different, equally valid, chains.

`analyser` analyses the data, calculating various observables/exponents. Again
this is called as:
```bash
./analyser --project path/to/project --config path/to/config
```
Output is placed in a project `analyses` subdirectory.

For each of `gamma`, `sigma` and `delta`, the analysis gives the mean together
with its statistical error (`gamma_error`, ...) and integrated autocorrelation
time in units of samples (`gamma_tau`, ...). Successive samples are correlated,
so the error is `sqrt(var * tau / N)` rather than the naive `sqrt(var / N)`; `tau`
is estimated with Sokal's automatic windowing (`./bibtools/chainstats.py`). If a
chain has fewer than 50 samples per autocorrelation time, the estimates of `tau`
and the error are themselves unreliable (typically too small), and `analyser`
warns: collect more samples, or sample less often by raising `period`.

`analyser` also checks that each chain had equilibrated, and warns if not:
- **burn-in**: `burn` should be at least 20 autocorrelation times of the slowest
  of `gamma`, `sigma` and `delta` (recorded as `burn_taus`). Autocorrelation
  times vary across the phase diagram, so a burn-in that suffices at one point
  may not at another.
- **drift**: the means of the first and second halves of the chain should agree;
  a difference of more than 3 standard errors (recorded as `gamma_drift`, ...)
  suggests the chain is still drifting.

The thresholds are set in `./bibtools/defaults.py`.

`simulator` and `analyser` skip any configuration that fails (for example an
invalid or missing column, or too few samples to analyse), log why, and exit with
status 1 if any configuration failed.


`plotphase` and `plotexponent` utilize the matplotlib library to produce phase
diagram plots and exponent plots across phase transitions.  As usual:
```bash
./plotphase --project path/to/project --config path/to/config
./plotexponent --project path/to/project --config path/to/config
```
Output is placed in a project `plots` subdirectory. Exponent plots show error
bars where the analyses have errors; analyses from older versions, without
errors, are plotted without them.

The phase diagram takes the errors into account. A point is assigned to a phase
only if each of `gamma`, `sigma` and `delta` lies inside that phase's range by at
least 2 standard errors (`CLASSIFICATION_SIGMAS`), it is not that close to
another phase's boundary, and it passed the equilibration checks. Otherwise it
is **uncertain**, drawn hollow; a point inside no phase's range is
**unclassified**, drawn as a cross. `plotphase` writes each point's
classification, its candidate phases and the reasons for any uncertainty to a
`.csv` file beside the plot. Range bounds at 0 or 1, the limits of all three
statistics, are not treated as boundaries. Analyses from older versions, without
errors or equilibration checks, are classified by the plain ranges, as before.

## Tests

```bash
./tests/run_tests
```
builds the simulator and its C++ tests with `$CXX` (default `c++`) and runs the
Python tests, which need numpy and matplotlib. They also run on GitHub Actions on
pushes to `master` and on pull requests.

Besides regression tests, they check that the chain samples the right
distribution: for small systems (3 to 5 slices) every configuration is
enumerated, its exact probability computed from the weights, and compared with
its frequency in a long chain. The error estimates are checked against processes
with a known autocorrelation time.

## Customization

The weights for the model can be customized by changing the contents of
`./src/modules/module_3d/weight.cpp`.
The exact-distribution test computes its exact probabilities from the same
weight, so after a change it still checks that the chain samples the new model.

There are also several configuration files at:
```bash
./bibtools/defaults.py
./bibtools/plotsettings/phase.py
./bibtools/plotsettings/exponent.py
```
