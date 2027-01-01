//
// test_simulator.cpp
//
// tests for the simulator:
//   1. the random initial configuration has the requested total volume and
//      respects the minimum slice volume, for every minimum volume
//   2. the writer keeps every sample: no file overwrites another
//   3. a run is reproducible from its seed, and different seeds differ
//   4. the chain samples the exact distribution: for small systems every
//      configuration is enumerated and its exact probability compared with
//      its frequency in a long chain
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
#include "random_engine.h"

#include <algorithm>
#include <cmath>
#include <cstdlib>
#include <dirent.h>
#include <unistd.h>
#include <fstream>
#include <iostream>
#include <map>
#include <memory>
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


// a fresh temporary directory; empty string on failure
std::string makeTempDir()
{
    char const * tmp = std::getenv("TMPDIR");
    std::string pattern = std::string(tmp ? tmp : "/tmp") + "/bib_test_XXXXXX";
    std::vector<char> buf(pattern.begin(), pattern.end());
    buf.push_back('\0');
    char * dir = mkdtemp(buf.data());
    return dir ? std::string(dir) : std::string();
}

void removeDir(std::string const & dir)
{
    std::string cleanup = "rm -rf '" + dir + "'";
    if (std::system(cleanup.c_str()) != 0) { std::cerr << "warning: could not remove " << dir << "\n"; }
}

// names of the csv files of a directory, sorted
std::vector<std::string> csvFiles(std::string const & dir)
{
    std::vector<std::string> names;
    DIR * d = opendir(dir.c_str());
    if (!d) { return names; }
    while (dirent * entry = readdir(d))
    {
        std::string name = entry->d_name;
        if (name.size() >= 4 && name.substr(name.size() - 4) == ".csv") { names.push_back(name); }
    }
    closedir(d);
    std::sort(names.begin(), names.end());
    return names;
}


void testInitialVolume()
{
    long const volume = 1000;
    int  const slices = 10;
    RandomEngine engine { 1 };

    for (int minVolume = 1; minVolume <= 5; ++minVolume)
    {
        // repeat: the initial configuration is random
        for (int trial = 0; trial < 200; ++trial)
        {
            SpaceTime st { volume, slices, minVolume, 0LL, std::vector<long> {}, engine };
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
    std::vector<std::string> names = csvFiles(dir);
    fileCount = static_cast<int>(names.size());
    for (auto const & name : names)
    {
        std::ifstream in { dir + "/" + name };
        std::string line;
        while (std::getline(in, line))
        {
            ids.push_back(std::stoll(line.substr(0, line.find(','))));
        }
    }
    return ids;
}

// contents of all csv files of a directory, in file name order
std::string readAll(std::string const & dir)
{
    std::string all;
    for (auto const & name : csvFiles(dir))
    {
        std::ifstream in { dir + "/" + name };
        std::stringstream ss;
        ss << in.rdbuf();
        all += name + "\n" + ss.str();
    }
    return all;
}


void runChain(std::string const & dir, long long sampleCount, long writePeriod, long long zeroCount,
              unsigned long long seed = 1)
{
    long const volume = 200;
    int  const slices = 10;
    long const samplePeriod = 5;

    RandomEngine engine { seed };
    AcceptanceProbability ap { new TransferFactors { new Weight { Point { 0.5, 0.5 } }, 50 } };
    SpaceTimeWriter sw
    {
        new SpaceTimeSampler
        {
            new SpaceTime { volume, slices, 1, sampleCount * samplePeriod, std::vector<long> {}, engine },
            samplePeriod
        },
        writePeriod, dir, zeroCount
    };
    metropolisHastings(sw, ap, engine);
}


void testWriterKeepsAllSamples()
{
    std::string dir = makeTempDir();
    CHECK(!dir.empty(), "could not create temporary directory");
    if (dir.empty()) { return; }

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

    removeDir(dir);
}


void testReproducibleFromSeed()
{
    std::string first = makeTempDir(), second = makeTempDir(), other = makeTempDir();
    CHECK(!first.empty() && !second.empty() && !other.empty(), "could not create temporary directories");
    if (first.empty() || second.empty() || other.empty()) { return; }

    runChain(first,  30, 10, 0, 12345);
    runChain(second, 30, 10, 0, 12345);
    runChain(other,  30, 10, 0, 54321);

    std::string a = readAll(first), b = readAll(second), c = readAll(other);
    CHECK(!a.empty(), "seeded chain wrote no samples");
    CHECK(a == b, "same seed gave different chains");
    CHECK(a != c, "different seeds gave identical chains");

    removeDir(first);
    removeDir(second);
    removeDir(other);
}


// counts the configuration after every `period` attempted moves
class CountingSpaceTime : public ISpaceTime
{
    public:
        CountingSpaceTime(ISpaceTime * st, long period) : st_(st), period_(period) {}

        void transform(int loser, int gainer, double probability) override
        {
            st_->transform(loser, gainer, probability);
            if (st_->counter() % period_ == 0)
            {
                ++counts_[st_->data()[0]];
                ++total_;
            }
        }

        bool acquired() const override { return st_->acquired(); }
        std::vector<std::vector<long>> const & data() const override { return st_->data(); }
        long const & slice(int index) const override { return st_->slice(index); }
        int const & sliceCount() const override { return st_->sliceCount(); }
        long long const & count() const override { return st_->count(); }
        long long const & counter() const override { return st_->counter(); }
        void tidyup() override {}

        std::map<std::vector<long>, long long> const & counts() const { return counts_; }
        long long total() const { return total_; }

    private:
        std::unique_ptr<ISpaceTime> st_;
        long period_;
        std::map<std::vector<long>, long long> counts_;
        long long total_ { 0 };
};


// every assignment of `volume` to `slices` slices, each at least minVolume
void compositions(long volume, int slices, long minVolume,
                  std::vector<long> & prefix, std::vector<std::vector<long>> & out)
{
    if (static_cast<int>(prefix.size()) == slices - 1)
    {
        if (volume >= minVolume)
        {
            prefix.push_back(volume);
            out.push_back(prefix);
            prefix.pop_back();
        }
        return;
    }
    int remaining = slices - static_cast<int>(prefix.size()) - 1;
    for (long v = minVolume; v <= volume - remaining * minVolume; ++v)
    {
        prefix.push_back(v);
        compositions(volume - v, slices, minVolume, prefix, out);
        prefix.pop_back();
    }
}


// total variation distance between the chain's empirical distribution and
// the exact one, P(n) proportional to exp(sum_t w(n_t, n_{t+1})) with
// periodic time
double distributionDistance(long volume, int slices, int minVolume, Point const & point,
                            long matrixDimension, long long samples, unsigned long long seed,
                            std::size_t & stateCount)
{
    std::vector<std::vector<long>> states;
    std::vector<long> prefix;
    compositions(volume, slices, minVolume, prefix, states);
    stateCount = states.size();

    Weight w { point };
    std::vector<double> logWeights;
    for (auto const & n : states)
    {
        double logWeight = 0.0;
        for (int t = 0; t < slices; ++t) { logWeight += w(n[t], n[(t + 1) % slices]); }
        logWeights.push_back(logWeight);
    }
    double maxLog = *std::max_element(logWeights.begin(), logWeights.end());
    double norm = 0.0;
    for (double lw : logWeights) { norm += std::exp(lw - maxLog); }

    // sample after many moves per slice, so successive samples are nearly independent
    long const period = 4L * slices;
    RandomEngine engine { seed };
    AcceptanceProbability ap { new TransferFactors { new Weight { point }, matrixDimension } };
    CountingSpaceTime counter
    {
        new SpaceTime { volume, slices, minVolume, samples * period, std::vector<long> {}, engine },
        period
    };
    metropolisHastings(counter, ap, engine);

    double distance = 0.0;
    std::size_t visited = 0;
    for (std::size_t s = 0; s < states.size(); ++s)
    {
        auto found = counter.counts().find(states[s]);
        long long count = (found == counter.counts().end()) ? 0 : found->second;
        if (found != counter.counts().end()) { ++visited; }
        double exact = std::exp(logWeights[s] - maxLog) / norm;
        double empirical = static_cast<double>(count) / counter.total();
        distance += std::fabs(empirical - exact);
    }
    // a state outside the enumeration would be a violated constraint
    CHECK(visited == counter.counts().size(), "chain visited a configuration outside the state space");
    return 0.5 * distance;
}


void testExactDistribution()
{
    struct Case { long volume; int slices; int minVolume; Point point; long matrixDimension; char const * what; };
    std::vector<Case> cases
    {
        // three slices: every move is between neighbours, including across
        // the periodic boundary
        {  7, 3, 1, Point {  0.5,  0.5 }, 50, "T=3" },
        // four and five slices: neighbouring and non-neighbouring moves
        {  9, 4, 1, Point {  0.3,  1.0 }, 50, "T=4" },
        { 10, 5, 1, Point {  1.0, -0.5 }, 50, "T=5" },
        // minimum volume above 1
        { 12, 4, 2, Point {  0.5,  2.0 }, 50, "T=4, minimum volume 2" },
        // weight tables smaller than the volumes: factors computed on the fly
        {  9, 4, 1, Point {  0.3,  1.0 },  4, "T=4, small weight tables" },
    };

    long long const samples = 1200000;
    // the sampling noise in the distance is well below this for these
    // state counts; errors in the acceptance probability give far more
    double const tolerance = 0.01;

    for (auto const & c : cases)
    {
        std::size_t states = 0;
        double distance = distributionDistance(c.volume, c.slices, c.minVolume, c.point,
                                               c.matrixDimension, samples, 2027, states);
        std::cout << "  exact distribution, " << c.what << ": " << states
                  << " states, total variation distance " << distance << "\n";
        CHECK(distance < tolerance,
              std::string("chain does not sample the exact distribution (") + c.what + ")");
    }
}


int main()
{
    testInitialVolume();
    testWriterKeepsAllSamples();
    testReproducibleFromSeed();
    testExactDistribution();

    if (failures)
    {
        std::cerr << failures << " C++ check(s) failed\n";
        return 1;
    }
    std::cout << "C++ tests passed\n";
    return 0;
}
