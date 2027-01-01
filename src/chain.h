// chain.h
//
// The Markov chain: T slices in periodic time sharing a total volume V, each
// slice holding at least a minimum volume. A move picks two distinct slices at
// random and moves one unit of volume from the first (the loser) to the second
// (the gainer), accepted with the Metropolis probability.

#ifndef CHAIN_H
#define CHAIN_H

#include "random.h"

#include <memory>
#include <vector>


// Ratios of neighbour weights, exp(weight(i', j') - weight(i, j)), for the
// four ways a move can change a neighbouring pair (i, j). They are kept in a
// table for volumes below `limit`, each entry computed the first time a move
// needs it. The table is allocated as untouched zeroed memory, so only the
// pages holding the pairs a chain visits are ever used. Factors of larger
// volumes are computed each time.
class TransferFactors
{
    public:
        // the largest table allowed: 4096 x 4096 entries, 512 MiB of address
        // space, of which a chain uses a few MiB
        static constexpr long MAXIMUM_LIMIT = 4096;

        TransferFactors(double x, double y, long limit = MAXIMUM_LIMIT);

        double alpha(long i, long j) { return factors(i, j).alpha; } // j loses one
        double beta (long i, long j) { return factors(i, j).beta;  } // i loses one
        double gamma(long i, long j) { return factors(i, j).gamma; } // i gives one to j
        double delta(long i, long j) { return factors(i, j).delta; } // j gives one to i

    private:
        struct Factors { double alpha, beta, gamma, delta; };

        // the hints keep the rare paths out of the way: without them a move
        // takes half as long again (gcc and clang)
        Factors const & factors(long i, long j)
        {
            if (__builtin_expect(i < limit_ && j < limit_, 1))
            {
                Factors & entry = table_.get()[i * limit_ + j];
                // alpha is positive once computed
                if (__builtin_expect(entry.alpha == 0.0, 0))
                {
                    entry = compute(i, j);
                }
                return entry;
            }
            overflow_ = compute(i, j);
            return overflow_;
        }
        __attribute__((noinline)) Factors compute(long i, long j) const;

        struct Free { void operator()(void * p) const; };

        double  x_;
        double  y_;
        long    limit_;
        std::unique_ptr<Factors, Free> table_;
        Factors overflow_;                  // factors computed beyond the limit
};


class Chain
{
    public:
        // start: the initial slice volumes; if empty, a configuration drawn
        // uniformly from all those allowed
        Chain(long volume, int slices, long minimumVolume, TransferFactors & factors,
              Random & random, std::vector<long> const & start = {});

        // attempted moves
        void run(long moves);
        void step() { run(1); }

        std::vector<long> const & volumes() const { return volumes_; }

    private:
        void randomStart(long volume);
        double acceptance(int loser, int gainer);
        // volume of slice t, in periodic time, for -slices <= t < 2 slices:
        // moves look at most two slices away
        long at(int t) const { return volumes_[t + (t < 0 ? slices_ : 0) - (t >= slices_ ? slices_ : 0)]; }

        int    slices_;
        long   minimumVolume_;
        TransferFactors & factors_;
        Random & random_;
        std::vector<long> volumes_;
};

#endif
