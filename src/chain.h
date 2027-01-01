// chain.h
//
// The Markov chain: T slices in periodic time sharing a total volume V, each
// slice holding at least a minimum volume. A move picks two distinct slices at
// random and moves one unit of volume from the first (the loser) to the second
// (the gainer), accepted with the Metropolis probability.

#ifndef CHAIN_H
#define CHAIN_H

#include <random>
#include <vector>

// the run's only source of randomness. The standard distributions are
// implemented differently by different C++ standard libraries (libstdc++,
// libc++), so a seed reproduces a run exactly only with the same library.
using RandomEngine = std::mt19937_64;


// Ratios of neighbour weights, exp(weight(i', j') - weight(i, j)), for the
// four ways a move can change a neighbouring pair (i, j). Precomputed for
// volumes below `size`, computed when needed above it.
class TransferFactors
{
    public:
        TransferFactors(double x, double y, long size);

        double alpha(long i, long j) const { return factor(alpha_, i, j,  0, -1); } // j loses one
        double beta (long i, long j) const { return factor(beta_ , i, j, -1,  0); } // i loses one
        double gamma(long i, long j) const { return factor(gamma_, i, j, -1,  1); } // i gives one to j
        double delta(long i, long j) const { return factor(delta_, i, j,  1, -1); } // j gives one to i

    private:
        double factor(std::vector<double> const & table, long i, long j, long di, long dj) const;

        double x_;
        double y_;
        long   size_;
        std::vector<double> alpha_, beta_, gamma_, delta_;
};


class Chain
{
    public:
        // start: the initial slice volumes; if empty, a configuration drawn
        // uniformly from all those allowed
        Chain(long volume, int slices, long minimumVolume, TransferFactors const & factors,
              RandomEngine & engine, std::vector<long> const & start = {});

        // one attempted move
        void step();

        std::vector<long> const & volumes() const { return volumes_; }

    private:
        void randomStart(long volume);
        double acceptance(int loser, int gainer) const;
        // volume of slice t, in periodic time
        long at(int t) const { return volumes_[(t % slices_ + slices_) % slices_]; }
        long uniform(long lower, long upper);

        int    slices_;
        long   minimumVolume_;
        TransferFactors const & factors_;
        RandomEngine & engine_;
        std::vector<long> volumes_;
};

#endif
