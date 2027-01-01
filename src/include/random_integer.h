// random_integer.h
//
// generates a random integer
//

#ifndef RANDOM_INTEGER_H
#define RANDOM_INTEGER_H

#include "random_engine.h"
#include <random>


class RandomInteger
{
    public:
        explicit RandomInteger(RandomEngine & engine) : engine_(engine) {}

        // uniform on [limitLower, limitUpper]
        long operator()(long limitLower, long limitUpper)
        {
            std::uniform_int_distribution<long> integerRandom(limitLower, limitUpper);
            return integerRandom(engine_);
        }

    private:
        RandomEngine & engine_;
};


#endif
