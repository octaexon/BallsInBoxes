// writer.h
//
// Writes samples to csv files in a directory, a fixed number per file. Each
// line is a sample ID followed by the slice volumes; IDs count up from
// firstID, and each file is named by the ID of its first sample, zero-padded
// to 12 digits, so that the names are unique within a chain and sort in order.

#ifndef WRITER_H
#define WRITER_H

#include <string>
#include <vector>

class SampleWriter
{
    public:
        SampleWriter(std::string const & directory, long long firstID, long long perFile);

        // buffers a sample, writing a file once perFile samples are buffered
        void add(std::vector<long> const & sample);
        // writes any samples still buffered
        void finish();

    private:
        void write();

        std::string directory_;
        long long   nextID_;
        long long   perFile_;
        std::vector<std::vector<long>> buffer_;
};

#endif
