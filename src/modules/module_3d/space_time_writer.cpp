//
// space_time_writer.cpp
//
// writes space time(s) to disk
//

#include "space_time_writer.h"
#include <sstream>
#include <fstream>
#include <iomanip>
#include <stdexcept>

SpaceTimeWriter::SpaceTimeWriter(ISpaceTime * st, long writePeriod, std::string const & outputDir, long long zeroCount) :
    st_(st),
    writeCounter_(0LL),
    writeTime_(writePeriod),
    writeZeroCount_(zeroCount),
    writePeriod_(writePeriod),
    outputDir_(outputDir)
{
    // needed for correct filename
    writeRemainder_ = st_->count() % writePeriod_;

    if (writeRemainder_ == 0)
    {
        writeCount_     = st_->count() / writePeriod_;
    }
    else
    {
        writeCount_     = st_->count() / writePeriod_ + 1;
    }
}

// transforms the slices
void SpaceTimeWriter::transform(int loser, int gainer, double probability)
{
    st_->transform(loser, gainer, probability);

    if ((st_->counter() == writeTime_) || st_->acquired())
    {
        // update time to next write
        writeTime_ += writePeriod_;

        // ID of the first sample in this file
        long long sampleID = writeZeroCount_ + writeCounter_ * writePeriod_ + 1;

        // name the file by its first sample ID: unique within a chain, unlike a
        // timestamp, which collides for writes within the same second
        std::stringstream ss;
        ss << outputDir_;
        ss << "/" << std::setw(12) << std::setfill('0') << sampleID;
        ss << "." << extension_;
        std::string fileName = ss.str();

        // open a file
        std::ofstream data;
        data.open(fileName);
        if (!data)
        {
            throw std::runtime_error { "cannot open output file " + fileName };
        }

        // write samples to file
        for (auto i : st_->data())
        {
            data << sampleID;
            for (auto j : i)
            {
            data << "," << j;
            }
            data << std::endl;
            ++sampleID;
        }
        data.close();
        if (!data)
        {
            throw std::runtime_error { "failed writing output file " + fileName };
        }

        // record that samples have been written
        ++writeCounter_;
        // perform some cleaning
        st_->tidyup();

    }
}

// tests if goal is reached
bool SpaceTimeWriter::acquired() const
{
    if (writeCounter_ >= writeCount_)
    {
        return true;
    }
    return false;
}
