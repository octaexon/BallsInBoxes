//
// test_simulator.cpp
//
// tests for the simulator:
//   0. the random number generator gives its published outputs, and exactly
//      uniform integers
//   1. the random initial configuration has the requested total volume and
//      respects the minimum slice volume, for every minimum volume, and every
//      allowed configuration is equally likely
//   2. the writer keeps every sample: no file overwrites another; binary
//      files hold the same samples as csv files; flushing early writes short
//      files and loses nothing; no .partial file is left behind
//   3. a run is reproducible from its seed, and different seeds differ
//   4. the chain samples the exact distribution: for small systems every
//      configuration is enumerated and its exact probability compared with
//      its frequency in a long chain
//
// built and run by tests/run_tests
//

#include "chain.h"
#include "weight.h"
#include "writer.h"

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstdlib>
#include <dirent.h>
#include <unistd.h>
#include <fstream>
#include <iostream>
#include <map>
#include <numeric>
#include <set>
#include <sstream>
#include <string>
#include <vector>

#include <zlib.h>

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


void testGenerator()
{
    // the published outputs of xoshiro256++ from the state {1, 2, 3, 4}, as in
    // the reference implementation's test suite (rand_xoshiro)
    std::uint64_t const expected[] = { 41943041ULL, 58720359ULL, 3588806011781223ULL, 3591011842654386ULL,
                                       9228616714210784205ULL, 9973669472204895162ULL, 14011001112246962877ULL,
                                       12406186145184390807ULL, 15849039046786891736ULL, 10450023813501588000ULL };
    Random state { 1, 2, 3, 4 };
    for (std::uint64_t e : expected)
    {
        CHECK(state.next() == e, "xoshiro256++ differs from its published outputs");
    }
    // and SplitMix64's first output from 0
    std::uint64_t x = 0;
    CHECK(Random::splitMix64(x) == 0xe220a8397b1dcdafULL, "SplitMix64 differs from its published output");

    // below(n) covers 0 .. n - 1 evenly
    Random random { 99 };
    long const draws = 800000;
    for (std::uint64_t n : { 1ULL, 2ULL, 3ULL, 7ULL, 79ULL, 80ULL })
    {
        std::vector<long> counts(n, 0);
        for (long d = 0; d < draws; ++d)
        {
            std::uint64_t k = random.below(n);
            CHECK(k < n, "below(n) out of range");
            if (k < n) { ++counts[k]; }
        }
        double const mean = double(draws) / n, sigma = std::sqrt(mean * (1.0 - 1.0 / n));
        for (long c : counts)
        {
            CHECK(std::abs(c - mean) < 5.0 * sigma + 1e-9, "below(n) not uniform for n = " + std::to_string(n));
        }
    }
    // exactly uniform even where the plain multiply-and-shift is far from it:
    // for n = 3 * 2^62 it would give the multiples of 3 probability 1/2
    // instead of 1/3
    std::uint64_t const n = 3ULL << 62;
    long multiples = 0;
    for (long d = 0; d < 300000; ++d)
    {
        std::uint64_t k = random.below(n);
        CHECK(k < n, "below(n) out of range for large n");
        multiples += (k % 3 == 0);
    }
    CHECK(std::abs(multiples / 300000.0 - 1.0 / 3.0) < 0.005, "below(n) biased for large n");

    // unit() lies in [0, 1), with mean 1/2
    double sum = 0.0;
    bool inRange = true;
    for (long d = 0; d < draws; ++d)
    {
        double u = random.unit();
        inRange = inRange && u >= 0.0 && u < 1.0;
        sum += u;
    }
    CHECK(inRange, "unit() outside [0, 1)");
    CHECK(std::abs(sum / draws - 0.5) < 5.0 * std::sqrt(1.0 / 12.0 / draws), "unit() does not have mean 1/2");
}


// every allowed initial configuration is equally likely
void testInitialUniform()
{
    struct Case { long volume; int slices; int minVolume; };
    for (Case c : { Case { 8, 3, 1 }, Case { 12, 3, 2 }, Case { 9, 4, 1 } })
    {
        Random random { 5 };
        TransferFactors factors { 0.0, 0.0 };
        std::map<std::vector<long>, long> counts;
        long const trials = 200000;
        for (long trial = 0; trial < trials; ++trial)
        {
            Chain chain { c.volume, c.slices, c.minVolume, factors, random };
            ++counts[chain.volumes()];
        }
        // the number of allowed configurations: C(V - T(m - 1) - 1, T - 1)
        long free = c.volume - c.slices * (c.minVolume - 1) - 1, states = 1;
        for (int k = 1; k < c.slices; ++k) { states = states * (free - k + 1) / k; }
        CHECK(long(counts.size()) == states, "initial configurations missing");
        double const mean = double(trials) / states, sigma = std::sqrt(mean);
        for (auto const & entry : counts)
        {
            CHECK(std::abs(entry.second - mean) < 5.0 * sigma, "initial configurations not equally likely");
        }
    }
}


void testInitialVolume()
{
    long const volume = 1000;
    int  const slices = 10;
    Random engine { 1 };

    for (int minVolume = 1; minVolume <= 5; ++minVolume)
    {
        // repeat: the initial configuration is random
        for (int trial = 0; trial < 200; ++trial)
        {
            TransferFactors factors { 0.0, 0.0 };
            Chain chain { volume, slices, minVolume, factors, engine };
            std::vector<long> const & config = chain.volumes();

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
              unsigned long long seed = 1, Format format = Format::Csv, long volume = 200)
{
    int  const slices = 10;
    long const samplePeriod = 5;

    Random engine { seed };
    TransferFactors factors { 0.5, 0.5 };
    Chain chain { volume, slices, 1, factors, engine };
    SampleWriter writer { dir, zeroCount + 1, writePeriod, format };
    for (long long s = 0; s < sampleCount; ++s)
    {
        for (long m = 0; m < samplePeriod; ++m) { chain.step(); }
        writer.add(chain.volumes());
    }
    writer.finish();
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


void testFlushWritesShortFiles()
{
    std::string dir = makeTempDir();
    CHECK(!dir.empty(), "could not create temporary directory");
    if (dir.empty()) { return; }

    // 25 samples, 10 per file, flushed early after samples 3 and 14: files
    // starting at samples 1 (3 samples), 4 (10), 14 (1), 15 (10) and 25 (1)
    Random engine { 7 };
    TransferFactors factors { 0.5, 0.5 };
    Chain chain { 200, 10, 1, factors, engine };
    SampleWriter writer { dir, 1, 10, Format::Csv };
    for (int s = 1; s <= 25; ++s)
    {
        for (int m = 0; m < 5; ++m) { chain.step(); }
        writer.add(chain.volumes());
        if (s == 3 || s == 14) { writer.flush(); }
    }
    writer.flush();
    writer.flush();     // nothing buffered: no empty file
    writer.finish();
    CHECK(writer.files() == 5, "expected 5 files written, got " + std::to_string(writer.files()));

    int fileCount = 0;
    std::vector<long long> ids = readSampleIDs(dir, fileCount);
    std::set<long long> unique(ids.begin(), ids.end());
    CHECK(fileCount == 5, "expected 5 files, got " + std::to_string(fileCount));
    CHECK(ids.size() == 25 && unique.size() == 25 && *unique.begin() == 1 && *unique.rbegin() == 25,
          "sample IDs should run 1..25 once each");
    std::vector<std::string> expected { "000000000001.csv", "000000000004.csv", "000000000014.csv",
                                        "000000000015.csv", "000000000025.csv" };
    CHECK(csvFiles(dir) == expected, "files named by their first sample");

    removeDir(dir);
}


// names of the files of a directory with the given suffix, sorted
std::vector<std::string> filesEnding(std::string const & dir, std::string const & suffix)
{
    std::vector<std::string> names;
    DIR * d = opendir(dir.c_str());
    if (!d) { return names; }
    while (dirent * entry = readdir(d))
    {
        std::string name = entry->d_name;
        if (name.size() >= suffix.size() && name.compare(name.size() - suffix.size(), suffix.size(), suffix) == 0)
        {
            names.push_back(name);
        }
    }
    closedir(d);
    std::sort(names.begin(), names.end());
    return names;
}

std::uint64_t littleEndian(std::vector<unsigned char> const & bytes, std::size_t at, int width)
{
    std::uint64_t value = 0;
    for (int b = width - 1; b >= 0; --b) { value = (value << 8) | bytes[at + b]; }
    return value;
}

// decodes the binary files of a directory into csv lines, with each file's
// name, as readAll gives for csv files; checks each header
std::string readAllBinary(std::string const & dir, int expectedWidth)
{
    std::string all;
    for (auto const & name : filesEnding(dir, ".bin.gz"))
    {
        gzFile in = gzopen((dir + "/" + name).c_str(), "rb");
        std::vector<unsigned char> bytes;
        unsigned char buffer[65536];
        int n;
        while (in && (n = gzread(in, buffer, sizeof buffer)) > 0) { bytes.insert(bytes.end(), buffer, buffer + n); }
        if (in) { gzclose(in); }

        CHECK(bytes.size() >= 32 && std::string(bytes.begin(), bytes.begin() + 4) == "BIBS", name + ": header");
        if (bytes.size() < 32) { return all; }
        std::uint64_t version = littleEndian(bytes, 4, 4), slices = littleEndian(bytes, 8, 4);
        int width = static_cast<int>(littleEndian(bytes, 12, 4));
        std::uint64_t first = littleEndian(bytes, 16, 8), count = littleEndian(bytes, 24, 8);
        CHECK(version == 1, name + ": version");
        CHECK(width == expectedWidth, name + ": bytes per volume " + std::to_string(width));
        CHECK(bytes.size() == 32 + count * slices * width, name + ": length");
        if (bytes.size() != 32 + count * slices * width) { return all; }

        // the csv file of the same samples would have this name
        all += name.substr(0, name.size() - 7) + ".csv\n";
        for (std::uint64_t s = 0; s < count; ++s)
        {
            all += std::to_string(first + s);
            for (std::uint64_t t = 0; t < slices; ++t)
            {
                all += "," + std::to_string(littleEndian(bytes, 32 + (s * slices + t) * width, width));
            }
            all += "\n";
        }
    }
    return all;
}


void testBinaryMatchesCsv()
{
    // volumes below 65536 are stored in 2 bytes, larger ones in 4
    for (long volume : { 200L, 700000L })
    {
        std::string csv = makeTempDir(), binary = makeTempDir();
        CHECK(!csv.empty() && !binary.empty(), "could not create temporary directories");
        if (csv.empty() || binary.empty()) { return; }

        runChain(csv,    23, 10, 4, 99, Format::Csv,    volume);
        runChain(binary, 23, 10, 4, 99, Format::Binary, volume);

        std::string a = readAll(csv), b = readAllBinary(binary, volume < 65536 ? 2 : 4);
        CHECK(!a.empty(), "csv chain wrote no samples");
        CHECK(a == b, "binary files do not hold the csv files' samples, volume " + std::to_string(volume));
        CHECK(filesEnding(binary, ".bin.gz").size() == 3, "expected 3 binary files");
        CHECK(filesEnding(binary, ".partial").empty() && filesEnding(csv, ".partial").empty(),
              "a .partial file was left behind");

        removeDir(csv);
        removeDir(binary);
    }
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
double distributionDistance(long volume, int slices, int minVolume, double x, double y,
                            long matrixDimension, long long samples, unsigned long long seed,
                            std::size_t & stateCount)
{
    std::vector<std::vector<long>> states;
    std::vector<long> prefix;
    compositions(volume, slices, minVolume, prefix, states);
    stateCount = states.size();

    std::vector<double> logWeights;
    for (auto const & n : states)
    {
        double logWeight = 0.0;
        for (int t = 0; t < slices; ++t) { logWeight += weight(n[t], n[(t + 1) % slices], x, y); }
        logWeights.push_back(logWeight);
    }
    double maxLog = *std::max_element(logWeights.begin(), logWeights.end());
    double norm = 0.0;
    for (double lw : logWeights) { norm += std::exp(lw - maxLog); }

    // sample after many moves per slice, so successive samples are nearly independent
    long const period = 4L * slices;
    Random engine { seed };
    TransferFactors factors { x, y, matrixDimension };
    Chain chain { volume, slices, minVolume, factors, engine };
    std::map<std::vector<long>, long long> counts;
    for (long long s = 0; s < samples; ++s)
    {
        for (long m = 0; m < period; ++m) { chain.step(); }
        ++counts[chain.volumes()];
    }

    double distance = 0.0;
    std::size_t visited = 0;
    for (std::size_t s = 0; s < states.size(); ++s)
    {
        auto found = counts.find(states[s]);
        long long count = (found == counts.end()) ? 0 : found->second;
        if (found != counts.end()) { ++visited; }
        double exact = std::exp(logWeights[s] - maxLog) / norm;
        double empirical = static_cast<double>(count) / samples;
        distance += std::fabs(empirical - exact);
    }
    // a state outside the enumeration would be a violated constraint
    CHECK(visited == counts.size(), "chain visited a configuration outside the state space");
    return 0.5 * distance;
}


void testExactDistribution()
{
    struct Case { long volume; int slices; int minVolume; double x, y; long matrixDimension; char const * what; };
    std::vector<Case> cases
    {
        // three slices: every move is between neighbours, including across
        // the periodic boundary
        {  7, 3, 1,  0.5,  0.5, 50, "T=3" },
        // four and five slices: neighbouring and non-neighbouring moves
        {  9, 4, 1,  0.3,  1.0, 50, "T=4" },
        { 10, 5, 1,  1.0, -0.5, 50, "T=5" },
        // minimum volume above 1
        { 12, 4, 2,  0.5,  2.0, 50, "T=4, minimum volume 2" },
        // a weight table smaller than the volumes: some factors looked up,
        // the rest computed each time
        {  9, 4, 1,  0.3,  1.0,  4, "T=4, small weight table" },
    };

    long long const samples = 1200000;
    // the sampling noise in the distance is well below this for these
    // state counts; errors in the acceptance probability give far more
    double const tolerance = 0.01;

    for (auto const & c : cases)
    {
        std::size_t states = 0;
        double distance = distributionDistance(c.volume, c.slices, c.minVolume, c.x, c.y,
                                               c.matrixDimension, samples, 2027, states);
        std::cout << "  exact distribution, " << c.what << ": " << states
                  << " states, total variation distance " << distance << "\n";
        CHECK(distance < tolerance,
              std::string("chain does not sample the exact distribution (") + c.what + ")");
    }
}


int main()
{
    testGenerator();
    testInitialVolume();
    testInitialUniform();
    testWriterKeepsAllSamples();
    testReproducibleFromSeed();
    testBinaryMatchesCsv();
    testFlushWritesShortFiles();
    testExactDistribution();

    if (failures)
    {
        std::cerr << failures << " C++ check(s) failed\n";
        return 1;
    }
    std::cout << "C++ tests passed\n";
    return 0;
}
