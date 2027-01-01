// main.cpp
//
// bib3d: runs a balls-in-boxes Markov chain for (2+1)-dimensional causal
// dynamical triangulations and writes its samples; see usage() in options.cpp

#include "chain.h"
#include "options.h"
#include "writer.h"

#include <algorithm>
#include <chrono>
#include <cstdlib>
#include <exception>
#include <iostream>

int main(int argc, char ** argv)
{
    std::string const program = argc > 0 ? argv[0] : "bib3d";
    try
    {
        Options const o = parseOptions(argc, argv);
        if (o.help)
        {
            std::cout << usage(program);
            return EXIT_SUCCESS;
        }
        if (o.version)
        {
            // version 3: files written whole (via .partial) and --flush-seconds;
            // version 2: the xoshiro256++ generator; version 1 used mt19937_64
            std::cout << "bib3d 3 " << Random::NAME << "\n";
            return EXIT_SUCCESS;
        }

        Random random { o.seed };
        // a slice holds at most the volume the others leave it; moves look up
        // volumes one above that
        TransferFactors factors { o.x, o.y, o.volume - (o.slices - 1) * o.minimumVolume + 2 };
        Chain chain { o.volume, o.slices, o.minimumVolume, factors, random, o.start };
        SampleWriter writer { o.output, o.startID + 1, o.perFile, o.format };

        // with --flush-seconds, the clock is read about once every 10^5
        // moves, which costs nothing measurable
        using Clock = std::chrono::steady_clock;
        std::chrono::duration<double> const flushAfter { o.flushSeconds };
        long long const checkEvery = std::max(1L, 100000L / o.period);
        auto lastFile = Clock::now();
        long long files = 0;

        for (long long sample = 0; sample < o.samples; ++sample)
        {
            chain.run(o.period);
            writer.add(chain.volumes());
            if (o.flushSeconds > 0 && (sample + 1) % checkEvery == 0)
            {
                auto const now = Clock::now();
                if (writer.files() != files)
                {
                    // add() wrote a full file since the last check
                    files = writer.files();
                    lastFile = now;
                }
                else if (now - lastFile >= flushAfter && writer.buffered() > 0)
                {
                    writer.flush();
                    files = writer.files();
                    lastFile = now;
                }
            }
        }
        writer.finish();
    }
    catch (UsageError const & e)
    {
        std::cerr << program << ": error: " << e.what() << "\n\n" << usage(program);
        return EXIT_FAILURE;
    }
    catch (std::exception const & e)
    {
        std::cerr << program << ": error: " << e.what() << "\n";
        return EXIT_FAILURE;
    }
    return EXIT_SUCCESS;
}
