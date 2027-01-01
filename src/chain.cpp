// chain.cpp

#include "chain.h"
#include "weight.h"

#include <algorithm>
#include <cmath>
#include <cstdlib>
#include <new>


TransferFactors::TransferFactors(double x, double y, long limit) :
    x_(x), y_(y), limit_(std::min(limit, MAXIMUM_LIMIT)),
    // calloc takes fresh zeroed pages from the operating system without
    // touching them
    table_(static_cast<Factors *>(std::calloc(limit_ * limit_, sizeof(Factors))))
{
    if (!table_)
    {
        throw std::bad_alloc {};
    }
}

void TransferFactors::Free::operator()(void * p) const
{
    std::free(p);
}

TransferFactors::Factors TransferFactors::compute(long i, long j) const
{
    double const w = weight(i, j, x_, y_);
    return { std::exp(weight(i,     j - 1, x_, y_) - w),
             std::exp(weight(i - 1, j,     x_, y_) - w),
             std::exp(weight(i - 1, j + 1, x_, y_) - w),
             std::exp(weight(i + 1, j - 1, x_, y_) - w) };
}


Chain::Chain(long volume, int slices, long minimumVolume, TransferFactors & factors,
             Random & random, std::vector<long> const & start) :
    slices_(slices),
    minimumVolume_(minimumVolume),
    factors_(factors),
    random_(random),
    volumes_(start)
{
    if (volumes_.empty())
    {
        volumes_.resize(slices_);
        randomStart(volume);
    }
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
        long k = static_cast<long>(random_.below(emptyGaps));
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
double Chain::acceptance(int loser, int gainer)
{
    TransferFactors & f = factors_;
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

void Chain::run(long moves)
{
    for (long move = 0; move < moves; ++move)
    {
        // a pair of distinct slices, each of the T(T - 1) equally likely:
        // the gainer is drawn from the T - 1 slices other than the loser
        int const loser = static_cast<int>(random_.below(slices_));
        int gainer = static_cast<int>(random_.below(slices_ - 1));
        gainer += gainer >= loser;

        // a slice at the minimum volume cannot lose any
        if (volumes_[loser] <= minimumVolume_)
        {
            continue;
        }
        // accepted with probability min(1, acceptance): a random number is
        // always drawn, and the volumes changed without a branch, because
        // mispredicted branches cost more than the arithmetic
        long const accept = random_.unit() < acceptance(loser, gainer);
        volumes_[loser]  -= accept;
        volumes_[gainer] += accept;
    }
}
