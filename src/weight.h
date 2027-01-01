// weight.h
//
// The model. Two neighbouring slices with volumes i and j contribute a factor
// exp(weight(i, j)) to a configuration's probability; a configuration's
// probability is proportional to the product of these factors over every
// neighbouring pair, in periodic time. x and y are the couplings b1 and b2 of
// the (2+1)-dimensional model. This is the one place to change the model.

#ifndef WEIGHT_H
#define WEIGHT_H

inline double weight(long i, long j, double x, double y)
{
    double kinetic = 2.0 * (i - j) * (i - j) * x / (i + j);
    double potential = (-2.0) * y / (i + j);

    return (-1.0) * (kinetic + potential);
}

#endif
