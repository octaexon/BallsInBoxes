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
(size of the precomputed weight tables, default 2000) and `save_interval` (samples
per data file, default 100000). For example:
```
volume,time,period,burn,x,y,batch
10000,30,1000,100,0.5,0.5,10000
```

`analyser` analyses the data, calculating various observables/exponents. Again
this is called as:
```bash
./analyser --project path/to/project --config path/to/config
```
Output is placed in a project `analyses` subdirectory.

`simulator` and `analyser` skip any configuration that fails (for example an
invalid or missing column, or too few samples to analyse), log why, and exit with
status 1 if any configuration failed.


`plotphase` and `plotexponent` utilize the matplotlib library to produce phase
diagram plots and exponent plots across phase transitions.  As usual:
```bash
./plotphase --project path/to/project --config path/to/config
./plotexponent --project path/to/project --config path/to/config
```
Output is placed in a project `plots` subdirectory.

## Tests

```bash
./tests/run_tests
```
builds the simulator and its C++ tests with `$CXX` (default `c++`) and runs the
Python tests, which need numpy and matplotlib. They also run on GitHub Actions on
pushes to `master` and on pull requests.

## Customization

The weights for the model can be customized by changing the contents of
`./src/modules/module_3d/weight.cpp`.

There are also several configuration files at:
```bash
./bibtools/defaults.py
./bibtools/plotsettings/phase.py
./bibtools/plotsettings/exponent.py
```
