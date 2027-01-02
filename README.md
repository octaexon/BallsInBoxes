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
3. Run: `make`
to compile the C++17 simulator into `bin/bib3d`. It needs zlib, which macOS
provides; on Debian or Ubuntu, install `zlib1g-dev`.
4. Install the Python dependencies: `pip install -r requirements.txt`
(numpy and matplotlib; Python 3.10 or later).

`make` uses the system C++ compiler; to choose another, run e.g.
`make CXX=g++-14`. `make clean` removes the build.

## Usage

Everything is run through one command, `./bib`:
```bash
./bib simulate      --project path/to/project --config path/to/config [--jobs n] [--flush-seconds s]
./bib analyse       --project path/to/project --config path/to/config
./bib plot-phase    --project path/to/project --config path/to/config
./bib plot-exponent --project path/to/project --config path/to/config
./bib convert       --project path/to/project --config path/to/config [--to csv]
```
(`python3 -m bibtools` is the same as `./bib`, and the older commands
`./simulator`, `./analyser`, `./plotphase` and `./plotexponent` still work.)
`./bib simulate` simulates and saves the sampling data, placing it in a project
`data` subdirectory, under one directory per configuration. Each data file is
named by the ID of its first sample, e.g. `000000000001.bin.gz`. By default the
files are gzip-compressed binary, about 4 times smaller than csv and far faster
to read; the format is described in `src/writer.h`. With `format` set to `csv`
in the configuration, they are csv files instead (`000000000001.csv`), each row
a sample ID followed by the slice volumes. A chain may mix the two, and older
data directories with timestamp-named csv files are still read correctly:
samples are always ordered by sample ID.

`./bib convert` rewrites the data files of the configurations' chains in the
binary format (or, with `--to csv`, in csv), naming them by first sample ID.
Each new file is read back and checked against the samples it replaces before
the old file is removed, so an interrupted conversion can simply be rerun. Rerunning `./bib simulate` resumes a chain
from its last saved sample.

### Interruptions

A run can be killed at any moment (a spot VM preempted, a laptop shut) and
rerun: each chain resumes from its last saved sample, with no sample lost or
repeated. The simulator writes each file under a `.partial` name, flushes it
to disk and renames it, so a file under its final name is always whole; the
`.partial` file of an interrupted run is ignored, and removed when the chain
resumes. A file is also ended every `--flush-seconds` (default 600), however
few samples it holds, so an interruption loses at most ten minutes of
sampling; `--flush-seconds 0` writes files of `save_interval` samples only. A
burn-in, being a single sample, restarts from the beginning.

`./bib simulate` runs several configurations at once, one per processor by default;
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

Optional columns, with defaults set in `./bibtools/config.py`, are
`minimum_volume` (smallest allowed slice volume, default 1), `save_interval`
(samples per data file, default 100000), `format` (`binary`, the default, or
`csv`), `rng_seed`, `start` (below), and `auto` and `max_batch` (both below). The
`matrix_dimension` column of older configuration files is no longer needed,
and ignored. An empty cell counts as absent, so rows may leave optional columns
blank. For example:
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
- **samples**: `./bib simulate` extends the chain until at least
  `max(batch, 100 * tau)` samples remain after the discard, or it reaches
  `max_batch` samples (default 100 times `batch`), when it warns.

`./bib analyse` discards the same samples and analyses all the rest, recording how
many it discarded (`discarded`) and analysed (`samples_used`). If `max_batch` is
reached, raise it, or raise `period` so that successive samples are less
correlated. Rerunning `./bib simulate` after raising `max_batch` extends the chain
where it stopped; a complete chain is left alone. The rules are in `./bibtools/autoburn.py`, the targets in
`./bibtools/analysis.py`.

### Starts

A chain's burn-in begins from a random configuration, drawn uniformly, unless
the `start` column names another (`./bibtools/starts.py`):

| `start`     | first configuration                                              |
|-------------|------------------------------------------------------------------|
| `random`    | drawn uniformly (the default)                                    |
| `localized` | one slice holds all the volume the minimum allows                |
| `droplet`   | an eighth of the slices, side by side, share it                  |
| `antiferro` | every other slice shares it                                      |

In each the other slices hold `minimum_volume`. A point run from several starts
shows whether it has more than one phase: a chain trapped in a metastable phase
passes the equilibration checks, so a single start cannot tell. Each start other
than `random` is a chain of its own, in a data directory named with it
(`X_1.5_Y_7.0_start_droplet`) and with seeds of its own; the names and seeds of
random starts are those of projects made before the column existed. The rows of
one point and different starts may share a configuration file and a project.

### Seeds and reproducibility

Each simulator run (the burn-in, the sampling, and each later resumption) is
seeded, and its seed is recorded in `seeds.tsv` in the configuration's data
directory, with the run's first sample ID, sample count and period, and the
simulator's random number generator.

- With an `rng_seed` column, each run's seed is derived from `rng_seed`, the
  configuration and the run's first sample ID. Running the same configuration
  file again from scratch then reproduces the data exactly; different
  configurations and runs get unrelated seeds, so one `rng_seed` can be shared by
  every row.
- Without it, each run's seed is drawn at random, and `seeds.tsv` records it.

The simulator's generator, xoshiro256++, is written out in `src/random.h`, so a
seed gives the same random numbers with any compiler on any platform. The
acceptance probabilities use `exp`, whose last bit can differ between maths
libraries, so chains from different platforms could in principle part, if a
random number fell within about 1e-16 of an acceptance probability: roughly a
one in a million chance in 1e10 moves. Data from before
it (`mt19937_64` in `seeds.tsv`, or a seeds file without a `generator` column)
is reproduced only by the simulator of the `v1-mt19937` tag, built with the
same C++ standard library; it remains valid, and chains of it can be resumed.
Exact reproduction also needs the same sequence of runs: collecting 500 samples at once and collecting 400 then resuming to 500
give different, equally valid, chains. An interrupted run is such a case: the
resumed run starts at the first unsaved sample with a seed of its own, so the
chain differs from an uninterrupted one from there on. `seeds.tsv` records
each run when it starts, so the interrupted run's row is followed by the row
of the run that resumed it, whose first sample ID shows where the first
stopped; its `samples` column is what it set out to write. How samples are
split into files (`save_interval`, `--flush-seconds`) does not change them.

`./bib analyse` analyses the data, calculating various observables/exponents,
and places them in a project `analyses` subdirectory, with the average volume
profile as sampled (`avg_data`) and centred (`avg_centred_data`).

For each of `gamma`, `sigma` and `delta`, the analysis gives the mean together
with its statistical error (`gamma_error`, ...) and integrated autocorrelation
time in units of samples (`gamma_tau`, ...). Successive samples are correlated,
so the error is `sqrt(var * tau / N)` rather than the naive `sqrt(var / N)`; `tau`
is estimated with Sokal's automatic windowing (`./bibtools/chainstats.py`). If a
chain has fewer than 50 samples per autocorrelation time, the estimates of `tau`
and the error are themselves unreliable (typically too small), and
`./bib analyse` warns: collect more samples, or sample less often by raising `period`.

`./bib analyse` also checks that each chain had equilibrated, and warns if not:
- **burn-in**: `burn` should be at least 20 autocorrelation times of the slowest
  of `gamma`, `sigma` and `delta` (recorded as `burn_taus`). Autocorrelation
  times vary across the phase diagram, so a burn-in that suffices at one point
  may not at another.
- **drift**: the means of the first and second halves of the chain should agree;
  a difference of more than 3 standard errors (recorded as `gamma_drift`, ...)
  suggests the chain is still drifting.

The thresholds are set in `./bibtools/analysis.py`.

`./bib simulate` and `./bib analyse` skip any configuration that fails (for
example an invalid or missing column, or too few samples to analyse), log why,
and exit with status 1 if any configuration failed; an invalid command line or
an unreadable configuration file gives status 2.

`./bib plot-phase` and `./bib plot-exponent` use matplotlib to plot the phase
diagram, and gamma, sigma and delta along a line of points of fixed `x` or
fixed `y`. Output is placed in a project `plots` subdirectory. Exponent plots show error
bars where the analyses have errors; analyses from older versions, without
errors, are plotted without them.

The phase diagram takes the errors into account. A point is assigned to a phase
only if each of `gamma`, `sigma` and `delta` lies inside that phase's range by at
least 2 standard errors (`CLASSIFICATION_SIGMAS`), it is not that close to
another phase's boundary, and it passed the equilibration checks. Otherwise it
is **uncertain**, drawn hollow; a point inside no phase's range is
**unclassified**, drawn as a cross. `./bib plot-phase` writes each point's
classification, its candidate phases and the reasons for any uncertainty to a
`.csv` file beside the plot. Range bounds at 0 or 1, the limits of all three
statistics, are not treated as boundaries. Analyses from older versions, without
errors or equilibration checks, are classified by the plain ranges, as before.

### The simulator

`./bib simulate` runs `bin/bib3d` (or the program named by `$BIB_EXEC`), which
can also be run by hand; `bin/bib3d --help` lists its options. For example
```bash
bin/bib3d --volume 4000 --slices 80 --period 4000 --x 1.5 --y 7 --samples 1000 \
          --seed 1 --output some/existing/directory
```
writes 1000 samples, one every 4000 attempted moves, from a random start, in
the binary format (`--format csv` for csv). It checks its options and exits with status 1, and a message, if any is invalid.

## Code layout

| path | contents |
|------|----------|
| `src/weight.h` | the model's weight |
| `src/chain.*` | the Markov chain: random start, moves, acceptance |
| `src/random.h` | the random number generator |
| `src/options.*`, `src/writer.*`, `src/main.cpp` | command line, output files, the program |
| `bibtools/cli.py` | the `bib` command |
| `bibtools/config.py` | configuration files |
| `bibtools/starts.py` | the starting configurations of the `start` column |
| `bibtools/simulate.py` | running the simulator: burn-in, resumption, seeds, auto |
| `bibtools/data.py` | reading chains |
| `bibtools/analysis.py`, `chainstats.py`, `autoburn.py`, `centre.py` | analysis and its statistics |
| `bibtools/phases.py`, `plots.py` | phase classification and plots |
| `tools/benchmark.py`, `crosscheck.py` | speed benchmark; statistical comparison of two simulators |
| `Dockerfile`, `tools/entrypoint` | the container image and its entrypoint |

## Tests

```bash
make test
```
builds the simulator and its C++ tests and runs every test; `./tests/run_tests`
does the same. The Python tests need numpy and matplotlib. They also run on GitHub Actions on
pushes to `master` and on pull requests.

Besides regression tests, they check that the chain samples the right
distribution: for small systems (3 to 5 slices) every configuration is
enumerated, its exact probability computed from the weights, and compared with
its frequency in a long chain. The error estimates are checked against processes
with a known autocorrelation time.

`tools/benchmark.py` times the simulator (nanoseconds per attempted move at
three points of the phase diagram) and writing and reading a long chain in
each format; use it to compare changes on one machine. To compare machines,
`--chains all` (one chain per processor) or `--chains cores` (one per physical
core) runs that many chains at once and reports the machine's throughput, and
`--price` with its price per hour adds the cost of 10^12 moves.

## Docker

```bash
docker build --platform linux/amd64 -t bib .
docker run --rm bib                          # tools/benchmark.py
docker run --rm bib benchmark --chains all   # with its options
docker run --rm bib simulate --project ... --config ...
```
builds an image with the simulator, `bibtools` and `tools/`, for running in
the cloud. `docker build --target test .` also runs the tests; on an Arm Mac,
give `--platform linux/arm64`, as two tests fail under x86-64 emulation
(a missing program exits with status 127 instead of failing to start).

A change that alters the random stream, so that outputs can no longer be
compared exactly, can be checked with `tools/crosscheck.py --reference
OLD_BIB3D`: it runs independent chains with both simulators under one protocol
at three points of the phase diagram, and compares the averages of four
observables between them.

## Customization

The weights for the model can be customized by changing `./src/weight.h`.
The exact-distribution test computes its exact probabilities from the same
weight, so after a change it still checks that the chain samples the new model.

The phase ranges are set in `./bibtools/phases.py`, and the plot styles in
`./bibtools/plots.py`.
