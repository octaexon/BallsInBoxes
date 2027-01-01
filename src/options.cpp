// options.cpp

#include "options.h"

#include <cerrno>
#include <cmath>
#include <cstdlib>
#include <functional>
#include <limits>
#include <map>
#include <numeric>
#include <set>


namespace
{
    template <typename T> T parseInteger(std::string const & name, std::string const & text)
    {
        errno = 0;
        char * end = nullptr;
        long long value = std::strtoll(text.c_str(), &end, 10);
        if (text.empty() || *end != '\0' || errno == ERANGE
            || value < static_cast<long long>(std::numeric_limits<T>::min())
            || value > static_cast<long long>(std::numeric_limits<T>::max()))
        {
            throw UsageError { "--" + name + " takes an integer, not '" + text + "'" };
        }
        return static_cast<T>(value);
    }

    unsigned long long parseSeed(std::string const & text)
    {
        errno = 0;
        char * end = nullptr;
        unsigned long long value = std::strtoull(text.c_str(), &end, 10);
        if (text.empty() || text[0] == '-' || *end != '\0' || errno == ERANGE)
        {
            throw UsageError { "--seed takes a non-negative integer, not '" + text + "'" };
        }
        return value;
    }

    double parseReal(std::string const & name, std::string const & text)
    {
        errno = 0;
        char * end = nullptr;
        double value = std::strtod(text.c_str(), &end);
        if (text.empty() || *end != '\0' || errno == ERANGE || !std::isfinite(value))
        {
            throw UsageError { "--" + name + " takes a number, not '" + text + "'" };
        }
        return value;
    }

    std::vector<long> parseVolumes(std::string const & text)
    {
        std::vector<long> volumes;
        std::size_t begin = 0;
        while (true)
        {
            std::size_t comma = text.find(',', begin);
            volumes.push_back(parseInteger<long>("start", text.substr(begin, comma - begin)));
            if (comma == std::string::npos)
            {
                return volumes;
            }
            begin = comma + 1;
        }
    }

    Format parseFormat(std::string const & text)
    {
        if (text == "binary") { return Format::Binary; }
        if (text == "csv")    { return Format::Csv; }
        throw UsageError { "--format takes binary or csv, not '" + text + "'" };
    }

    void require(bool condition, std::string const & message)
    {
        if (!condition)
        {
            throw UsageError { message };
        }
    }
}


Options parseOptions(int argc, char ** argv)
{
    Options o;
    std::map<std::string, std::function<void(std::string const &)>> const setters
    {
        { "volume",      [&](std::string const & v) { o.volume        = parseInteger<long>("volume", v); } },
        { "slices",      [&](std::string const & v) { o.slices        = parseInteger<int>("slices", v); } },
        { "period",      [&](std::string const & v) { o.period        = parseInteger<long>("period", v); } },
        { "x",           [&](std::string const & v) { o.x             = parseReal("x", v); } },
        { "y",           [&](std::string const & v) { o.y             = parseReal("y", v); } },
        { "samples",     [&](std::string const & v) { o.samples       = parseInteger<long long>("samples", v); } },
        { "min-volume",  [&](std::string const & v) { o.minimumVolume = parseInteger<long>("min-volume", v); } },
        { "per-file",    [&](std::string const & v) { o.perFile       = parseInteger<long long>("per-file", v); } },
        { "flush-seconds", [&](std::string const & v) { o.flushSeconds = parseReal("flush-seconds", v); } },
        { "seed",        [&](std::string const & v) { o.seed          = parseSeed(v); } },
        { "output",      [&](std::string const & v) { o.output        = v; } },
        { "format",      [&](std::string const & v) { o.format        = parseFormat(v); } },
        { "start-id",    [&](std::string const & v) { o.startID       = parseInteger<long long>("start-id", v); } },
        { "start",       [&](std::string const & v) { o.start         = parseVolumes(v); } },
    };

    std::set<std::string> given;
    for (int i = 1; i < argc; ++i)
    {
        std::string arg = argv[i];
        if (arg == "-h" || arg == "--help")
        {
            o.help = true;
            return o;
        }
        if (arg == "--version")
        {
            o.version = true;
            return o;
        }
        require(arg.size() > 2 && arg.compare(0, 2, "--") == 0, "unexpected argument '" + arg + "'");

        // --name value, or --name=value
        std::string name = arg.substr(2), value;
        std::size_t equals = name.find('=');
        if (equals != std::string::npos)
        {
            value = name.substr(equals + 1);
            name  = name.substr(0, equals);
        }
        else
        {
            require(i + 1 < argc, "--" + name + " needs a value");
            value = argv[++i];
        }

        auto setter = setters.find(name);
        require(setter != setters.end(), "unknown option --" + name);
        require(given.insert(name).second, "--" + name + " given twice");
        setter->second(value);
    }

    for (char const * name : { "volume", "slices", "period", "x", "y", "samples", "seed", "output" })
    {
        require(given.count(name) == 1, std::string("--") + name + " is required");
    }
    require(o.slices >= 3, "--slices must be at least 3");
    require(o.minimumVolume >= 1, "--min-volume must be at least 1");
    require(o.volume >= o.slices * o.minimumVolume, "--volume must be at least slices x min-volume");
    require(o.period >= 1, "--period must be at least 1");
    require(o.samples >= 1, "--samples must be at least 1");
    require(o.perFile >= 1, "--per-file must be at least 1");
    require(o.flushSeconds >= 0, "--flush-seconds must be at least 0");
    require(o.startID >= 0, "--start-id must be at least 0");
    require(!given.count("start-id") || given.count("start"), "--start-id needs --start");

    if (!o.start.empty())
    {
        require(static_cast<int>(o.start.size()) == o.slices, "--start must give one volume per slice");
        for (long v : o.start)
        {
            require(v >= o.minimumVolume, "--start has a slice below --min-volume");
        }
        require(std::accumulate(o.start.begin(), o.start.end(), 0L) == o.volume,
                "--start volumes must add up to --volume");
    }
    return o;
}


std::string usage(std::string const & program)
{
    return "usage: " + program + " --volume V --slices T --period P --x B1 --y B2 --samples N\n"
           "       --seed S --output DIR [options]\n"
           "\n"
           "Runs a balls-in-boxes Markov chain and writes a sample every P attempted moves\n"
           "to files in DIR, which must exist.\n"
           "\n"
           "  --volume V       total volume\n"
           "  --slices T       number of slices, at least 3\n"
           "  --period P       attempted moves between samples\n"
           "  --x B1, --y B2   the couplings b1 and b2\n"
           "  --samples N      samples to write\n"
           "  --seed S         seed of the random number generator (xoshiro256++)\n"
           "  --output DIR     directory for the sample files\n"
           "  --min-volume M   least volume of a slice (default 1)\n"
           "  --per-file K     samples per file (default 100000)\n"
           "  --flush-seconds S  also end a file once S seconds have passed since the\n"
           "                   last, so that a killed run loses at most S seconds of\n"
           "                   samples (default 0: only when it holds K samples)\n"
           "  --format F       binary (gzip-compressed; see src/writer.h) or csv\n"
           "                   (default binary)\n"
           "  --start V1,...   start configuration, one volume per slice (default: random)\n"
           "  --start-id I     ID of the start configuration; samples are numbered from\n"
           "                   I + 1 (default 0)\n"
           "  --version        show the version and random number generator\n"
           "  -h, --help       show this help\n";
}
