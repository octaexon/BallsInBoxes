// random.h
//
// The run's only source of randomness: the xoshiro256++ generator of
// Blackman and Vigna (https://prng.di.unimi.it), seeded through SplitMix64 as
// they recommend, with exact (unbiased) integers in a range by Lemire's
// method. It is written out here, rather than taken from the C++ standard
// library, because it is several times faster, and so that a seed gives the
// same random numbers with any compiler on any platform (the standard
// library's distributions differ between implementations).

#ifndef RANDOM_H
#define RANDOM_H

#include <cstdint>

class Random
{
    public:
        static constexpr char const * NAME = "xoshiro256++";

        explicit Random(std::uint64_t seed)
        {
            for (std::uint64_t & word : state_)
            {
                word = splitMix64(seed);
            }
        }

        // the state itself, for testing against published outputs
        Random(std::uint64_t a, std::uint64_t b, std::uint64_t c, std::uint64_t d) : state_ { a, b, c, d } {}

        // 64 random bits
        std::uint64_t next()
        {
            std::uint64_t * s = state_;
            std::uint64_t const result = rotl(s[0] + s[3], 23) + s[0];
            std::uint64_t const t = s[1] << 17;
            s[2] ^= s[0];
            s[3] ^= s[1];
            s[1] ^= s[2];
            s[0] ^= s[3];
            s[2] ^= t;
            s[3] = rotl(s[3], 45);
            return result;
        }

        // uniform on 0, 1, ..., n - 1, for n >= 1: the high word of a random
        // 64-bit number times n, redrawn in the rare cases that would make
        // some values more likely than others
        std::uint64_t below(std::uint64_t n)
        {
            unsigned __int128 product = static_cast<unsigned __int128>(next()) * n;
            std::uint64_t low = static_cast<std::uint64_t>(product);
            if (low < n)
            {
                std::uint64_t const threshold = -n % n;     // 2^64 mod n
                while (low < threshold)
                {
                    product = static_cast<unsigned __int128>(next()) * n;
                    low = static_cast<std::uint64_t>(product);
                }
            }
            return static_cast<std::uint64_t>(product >> 64);
        }

        // uniform on [0, 1), in steps of 2^-53
        double unit()
        {
            return static_cast<double>(next() >> 11) * 0x1.0p-53;
        }

        // the SplitMix64 generator, one step: advances x and returns its output
        static std::uint64_t splitMix64(std::uint64_t & x)
        {
            std::uint64_t z = (x += 0x9e3779b97f4a7c15);
            z = (z ^ (z >> 30)) * 0xbf58476d1ce4e5b9;
            z = (z ^ (z >> 27)) * 0x94d049bb133111eb;
            return z ^ (z >> 31);
        }

    private:
        static std::uint64_t rotl(std::uint64_t x, int k) { return (x << k) | (x >> (64 - k)); }

        std::uint64_t state_[4];
};

#endif
