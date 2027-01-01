//
// test_simulator.cpp
//
// regression tests for the simulator:
//   1. the random initial configuration has the requested total volume and
//      respects the minimum slice volume, for every minimum volume
//   2. the writer keeps every sample: no file overwrites another
//
// built and run by tests/run_tests
//

#include "space_time.h"
#include "space_time_sampler.h"
#include "space_time_writer.h"
#include "weight.h"
#include "transfer_factors.h"
#include "acceptance_probability.h"
#include "metropolis_hastings.h"

#include <algorithm>
#include <cstdlib>
#include <dirent.h>
#include <unistd.h>
#include <fstream>
#include <iostream>
#include <numeric>
#include <set>
#include <sstream>
#include <string>
#include <vector>

static int failures = 0;

#define CHECK(cond, msg)                                                  \
    do {                                                                  \
        if (!(cond)) {                                                    \
            std::cerr << "FAIL: " << msg << "  (" #cond ")\n";            \
            ++failures;                                                   \
        }                                                                 \
    } while (0)


void testInitialVolume()
{
    long const volume = 1000;
    int  const slices = 10;

    for (int minVolume = 1; minVolume <= 5; ++minVolume)
    {
        // repeat: the initial configuration is random
        for (int trial = 0; trial < 200; ++trial)
        {
            SpaceTime st { volume, slices, minVolume, 0LL, std::vector<long> {} };
            std::vector<long> const & config = st.data()[0];

            long total = std::accumulate(config.begin(), config.end(), 0L);
            long smallest = *std::min_element(config.begin(), config.end());

            std::ostringstream where;
            where << "minimum volume " << minVolume << ", trial " << trial;

            CHECK(static_cast<int>(config.size()) == slices, where.str() + ": slice count");
            CHECK(total == volume, where.str() + ": total volume " + std::to_string(total));
            CHECK(smallest >= minVolume, where.str() + ": slice below minimum volume");
            if (failures) { return; }
        }
    }
}


// all sample IDs (first column) in csv files of a directory, plus file count
std::vector<long long> readSampleIDs(std::string const & dir, int & fileCount)
{
    std::vector<long long> ids;
    fileCount = 0;
    DIR * d = opendir(dir.c_str());
    if (!d) { return ids; }
    while (dirent * entry = readdir(d))
    {
        std::string name = entry->d_name;
        if (name.size() < 4 || name.substr(name.size() - 4) != ".csv") { continue; }
        ++fileCount;
        std::ifstream in { dir + "/" + name };
        std::string line;
        while (std::getline(in, line))
        {
            ids.push_back(std::stoll(line.substr(0, line.find(','))));
        }
    }
    closedir(d);
    return ids;
}


void runChain(std::string const & dir, long long sampleCount, long writePeriod, long long zeroCount)
{
    long const volume = 200;
    int  const slices = 10;
    long const samplePeriod = 5;

    AcceptanceProbability ap { new TransferFactors { new Weight { Point { 0.5, 0.5 } }, 50 } };
    SpaceTimeWriter sw
    {
        new SpaceTimeSampler
        {
            new SpaceTime { volume, slices, 1, sampleCount * samplePeriod, std::vector<long> {} },
            samplePeriod
        },
        writePeriod, dir, zeroCount
    };
    metropolisHastings(sw, ap);
}


void testWriterKeepsAllSamples()
{
    char const * tmp = std::getenv("TMPDIR");
    std::string pattern = std::string(tmp ? tmp : "/tmp") + "/bib_test_XXXXXX";
    std::vector<char> buf(pattern.begin(), pattern.end());
    buf.push_back('\0');
    char * dir = mkdtemp(buf.data());
    CHECK(dir != nullptr, "could not create temporary directory");
    if (!dir) { return; }

    // 53 samples written 10 per file: 6 files, the last holding 3.
    // This finishes well within one second, which used to make every file
    // share one timestamp name, leaving only the last file's samples.
    runChain(dir, 53, 10, 0);

    // resume the chain, as the python driver does, from sample 53
    runChain(dir, 20, 10, 53);

    int fileCount = 0;
    std::vector<long long> ids = readSampleIDs(dir, fileCount);
    std::set<long long> unique(ids.begin(), ids.end());

    CHECK(fileCount == 8, "expected 8 files, got " + std::to_string(fileCount));
    CHECK(ids.size() == 73, "expected 73 samples, got " + std::to_string(ids.size()));
    CHECK(unique.size() == ids.size(), "duplicate sample IDs");
    CHECK(!unique.empty() && *unique.begin() == 1 && *unique.rbegin() == 73,
          "sample IDs should run 1..73");

    std::string cleanup = std::string("rm -rf '") + dir + "'";
    if (std::system(cleanup.c_str()) != 0) { std::cerr << "warning: could not remove " << dir << "\n"; }
}


int main()
{
    testInitialVolume();
    testWriterKeepsAllSamples();

    if (failures)
    {
        std::cerr << failures << " C++ check(s) failed\n";
        return 1;
    }
    std::cout << "C++ tests passed\n";
    return 0;
}
