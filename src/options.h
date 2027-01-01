// options.h
//
// the simulator's command line

#ifndef OPTIONS_H
#define OPTIONS_H

#include "writer.h"

#include <stdexcept>
#include <string>
#include <vector>

struct Options
{
    long               volume        = 0;      // total volume V
    int                slices        = 0;      // number of slices T
    long               period        = 0;      // attempted moves between samples
    double             x             = 0.0;    // coupling b1
    double             y             = 0.0;    // coupling b2
    long long          samples       = 0;      // samples to write
    long               minimumVolume = 1;      // least volume of a slice
    long long          perFile       = 100000; // samples per output file
    double             flushSeconds  = 0.0;    // write a file at least this often; 0: only when full
    Format             format        = Format::Binary; // of the output files
    unsigned long long seed          = 0;      // seed of the random number generator
    std::string        output;                 // existing directory for the output files
    long long          startID       = 0;      // ID of the start configuration; samples follow it
    std::vector<long>  start;                  // start configuration; random if empty
    bool               help          = false;
    bool               version       = false;
};

// thrown for an invalid command line, with a message for the user
struct UsageError : std::runtime_error
{
    using std::runtime_error::runtime_error;
};

// parses and validates the command line; throws UsageError
Options parseOptions(int argc, char ** argv);

std::string usage(std::string const & program);

#endif
