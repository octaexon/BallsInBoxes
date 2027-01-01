//
// main.cpp
//
// drives an MCMC for a BIB model of spacetime
//

#include "input_handler.h"

#include "weight.h"
#include "transfer_factors.h"
#include "acceptance_probability.h"

#include "space_time.h"
#include "space_time_sampler.h"
#include "space_time_writer.h"

#include "metropolis_hastings.h"
#include "random_engine.h"

#include <string>
#include <iostream>
#include <exception>
#include <cstdlib>

int main(int argc, char ** argv)
{

    try
    {
        InputHandler ih { argc, argv };

        // the run's only source of randomness
        RandomEngine engine { ih.getSeed() };

        // create acceptance probability calculator object
        AcceptanceProbability ap 
        { 
            new TransferFactors 
            { 
                new Weight
                { 
                    ih.getPoint() 
                }, 
                    ih.getMatrixDimension() 
            } 
        };

        // create a space time sampler writer
        SpaceTimeWriter sw 
        { 
            new SpaceTimeSampler 
            { 
                new SpaceTime 
                { 
                    ih.getTotalVolume(), ih.getSliceCount(), ih.getMinimumVolume(),
                        ih.getTransformCount(), ih.getData(), engine
                },
                    ih.getSamplePeriod() 
            },
                ih.getWritePeriod(), ih.getOutputDir(), ih.getSampleID() 
        };

        // run simulation
        metropolisHastings(sw, ap, engine);
    }
    catch(ArgumentException const & ie)
    {
        std::cerr << "\n";
        std::cerr << ie.what() << " ---> ";
        std::cerr << ie.getReason() << std::endl;
        return EXIT_FAILURE;
    }
    catch(std::exception const & e)
    {
        std::cerr << "\n\033[1;31merror:\033[0m ---> " << e.what() << std::endl;
        return EXIT_FAILURE;
    }
    return EXIT_SUCCESS;
}
