// random_engine.h
//
// the single source of randomness for a simulation
//
// Every random draw (initial configuration, move proposals, acceptances)
// comes from one engine seeded from the command line, so a run is
// reproducible from its seed. The standard distributions are implemented
// differently by different C++ standard libraries (libstdc++, libc++), so
// a seed reproduces a run exactly only with the same standard library.
//

#ifndef RANDOM_ENGINE_H
#define RANDOM_ENGINE_H

#include <random>

using RandomEngine = std::mt19937_64;

#endif
