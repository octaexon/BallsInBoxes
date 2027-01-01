// chain.cpp

#include "chain.h"
#include "weight.h"

#include <cmath>


TransferFactors::TransferFactors(double x, double y, long size) :
    x_(x), y_(y), size_(size),
    alpha_(size * size), beta_(size * size), gamma_(size * size), delta_(size * size)
{
    // volumes are at least 1, so the tables cover [1, size - 1] x [1, size - 1]
    for (long i = 1; i < size; ++i)
    {
        for (long j = 1; j < size; ++j)
        {
            double w = weight(i, j, x, y);
            alpha_[i * size + j] = std::exp(weight(i,     j - 1, x, y) - w);
            beta_ [i * size + j] = std::exp(weight(i - 1, j,     x, y) - w);
            gamma_[i * size + j] = std::exp(weight(i - 1, j + 1, x, y) - w);
            delta_[i * size + j] = std::exp(weight(i + 1, j - 1, x, y) - w);
        }
    }
}

double TransferFactors::factor(std::vector<double> const & table, long i, long j, long di, long dj) const
{
    if (i < size_ && j < size_)
    {
        return table[i * size_ + j];
    }
    return std::exp(weight(i + di, j + dj, x_, y_) - weight(i, j, x_, y_));
}


Chain::Chain(long volume, int slices, long minimumVolume, TransferFactors const & factors,
             RandomEngine & engine, std::vector<long> const & start) :
    slices_(slices),
    minimumVolume_(minimumVolume),
    factors_(factors),
    engine_(engine),
    volumes_(start)
{
    if (volumes_.empty())
    {
        volumes_.resize(slices_);
        randomStart(volume);
    }
}

long Chain::uniform(long lower, long upper)
{
    return std::uniform_int_distribution<long> { lower, upper }(engine_);
}

// Draws uniformly from the ways to share `volume` among the slices, each
// slice holding at least the minimum volume. Remove (minimum - 1) from every
// slice; lay the remaining balls in a line; of the gaps between neighbouring
// balls, choose (slices - 1) at random to hold dividers. Each set of gaps is
// equally likely, and the dividers cut the line into the slices' volumes.
void Chain::randomStart(long volume)
{
    long const extra      = minimumVolume_ - 1;
    long const gapCount   = volume - extra * slices_ - 1;
    int  const dividers   = slices_ - 1;
    std::vector<bool> divider(gapCount, false);

    // place each divider in the k-th still empty gap, k uniform
    for (long emptyGaps = gapCount; emptyGaps > gapCount - dividers; --emptyGaps)
    {
        long k = uniform(0, emptyGaps - 1);
        long gap = 0;
        while (k >= 0)
        {
            if (!divider[gap])
            {
                --k;
            }
            ++gap;
        }
        divider[gap - 1] = true;
    }

    // each slice holds the balls up to its divider; the last holds the rest
    long gap = 0;
    long previous = -1;
    for (int t = 0; t < slices_ - 1; ++t)
    {
        while (!divider[gap])
        {
            ++gap;
        }
        volumes_[t] = gap - previous + extra;
        previous = gap;
        ++gap;
    }
    volumes_[slices_ - 1] = volume - extra * slices_ - (previous + 1) + extra;
}

// Metropolis acceptance probability of moving one unit from loser to gainer:
// the ratio of the configuration weights after and before the move, at most 1.
// Only the pairs containing the two slices change; when they are neighbours
// the pair they share changes differently.
double Chain::acceptance(int loser, int gainer) const
{
    TransferFactors const & f = factors_;
    double quotient;

    if (gainer == loser + 1 || gainer == loser + 1 - slices_)
    {
        // gainer is the next slice
        quotient = f.alpha(at(loser - 1), at(loser))
                   * f.gamma(at(loser), at(loser + 1))
                   / f.beta(at(loser + 1) + 1, at(loser + 2));
    }
    else if (gainer == loser - 1 || gainer == loser - 1 + slices_)
    {
        // gainer is the previous slice
        quotient = f.delta(at(loser - 1), at(loser))
                   * f.beta(at(loser), at(loser + 1))
                   / f.alpha(at(loser - 2), at(loser - 1) + 1);
    }
    else
    {
        quotient = f.alpha(at(loser - 1), at(loser))
                   * f.beta(at(loser), at(loser + 1))
                   / (f.alpha(at(gainer - 1), at(gainer) + 1)
                      * f.beta(at(gainer) + 1, at(gainer + 1)));
    }
    return quotient < 1.0 ? quotient : 1.0;
}

void Chain::step()
{
    int loser, gainer;
    do
    {
        loser  = uniform(0, slices_ - 1);
        gainer = uniform(0, slices_ - 1);
    }
    while (loser == gainer);

    // a slice at the minimum volume cannot lose any
    if (volumes_[loser] <= minimumVolume_)
    {
        return;
    }
    if (std::bernoulli_distribution { acceptance(loser, gainer) }(engine_))
    {
        --volumes_[loser];
        ++volumes_[gainer];
    }
}
