// writer.cpp

#include "writer.h"

#include <cstdio>
#include <fstream>
#include <stdexcept>


SampleWriter::SampleWriter(std::string const & directory, long long firstID, long long perFile) :
    directory_(directory), nextID_(firstID), perFile_(perFile)
{}

void SampleWriter::add(std::vector<long> const & sample)
{
    buffer_.push_back(sample);
    if (static_cast<long long>(buffer_.size()) >= perFile_)
    {
        write();
    }
}

void SampleWriter::finish()
{
    if (!buffer_.empty())
    {
        write();
    }
}

void SampleWriter::write()
{
    char name[32];
    std::snprintf(name, sizeof name, "/%012lld.csv", nextID_);
    std::string const path = directory_ + name;

    std::ofstream out { path };
    if (!out)
    {
        throw std::runtime_error { "cannot open output file " + path };
    }
    for (auto const & sample : buffer_)
    {
        out << nextID_++;
        for (long v : sample)
        {
            out << ',' << v;
        }
        out << '\n';
    }
    out.close();
    if (!out)
    {
        throw std::runtime_error { "failed writing output file " + path };
    }
    buffer_.clear();
}
