// main.cpp
//
// bib3d: runs a balls-in-boxes Markov chain for (2+1)-dimensional causal
// dynamical triangulations and writes its samples; see usage() in options.cpp

#include "chain.h"
#include "options.h"
#include "writer.h"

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
            // version 2: the xoshiro256++ generator; version 1 used mt19937_64
            std::cout << "bib3d 2 " << Random::NAME << "\n";
            return EXIT_SUCCESS;
        }

        Random random { o.seed };
        // a slice holds at most the volume the others leave it; moves look up
        // volumes one above that
        TransferFactors factors { o.x, o.y, o.volume - (o.slices - 1) * o.minimumVolume + 2 };
        Chain chain { o.volume, o.slices, o.minimumVolume, factors, random, o.start };
        SampleWriter writer { o.output, o.startID + 1, o.perFile, o.format };

        for (long long sample = 0; sample < o.samples; ++sample)
        {
            chain.run(o.period);
            writer.add(chain.volumes());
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
