// random_bool.h
//
// generates a random boolean
//

#ifndef RANDOM_BOOL_H
#define RANDOM_BOOL_H

#include "random_engine.h"
#include <random>


class RandomBool
{
    public:
        explicit RandomBool(RandomEngine & engine) : engine_(engine) {}

        bool operator()(double probability)
        {
            std::bernoulli_distribution boolRandom(probability);
            return boolRandom(engine_);
        }

    private:
        RandomEngine & engine_;
};


#endif
