// writer.h
//
// Writes samples to files in a directory, a fixed number per file. Sample
// IDs count up from firstID, and each file is named by the ID of its first
// sample, zero-padded to 12 digits, so that the names are unique within a
// chain and sort in order. Two formats:
//
// binary: NNNNNNNNNNNN.bin.gz, gzip-compressed. A 32-byte header, then the
//   slice volumes, sample after sample. All integers are little-endian.
//       bytes  0-3    "BIBS"
//       bytes  4-7    format version, 1
//       bytes  8-11   number of slices
//       bytes 12-15   bytes per volume: 2 (unsigned 16-bit) if every volume
//                     in the file is below 65536, else 4 (unsigned 32-bit)
//       bytes 16-23   ID of the first sample; the rest follow consecutively
//       bytes 24-31   number of samples
//
// csv: NNNNNNNNNNNN.csv, one line per sample: its ID, then the volumes.

#ifndef WRITER_H
#define WRITER_H

#include <string>
#include <vector>

enum class Format { Binary, Csv };

class SampleWriter
{
    public:
        SampleWriter(std::string const & directory, long long firstID, long long perFile,
                     Format format = Format::Binary);

        // buffers a sample, writing a file once perFile samples are buffered
        void add(std::vector<long> const & sample);
        // writes any samples still buffered
        void finish();

    private:
        void write();
        void writeCsv(std::string const & path) const;
        void writeBinary(std::string const & path) const;

        std::string directory_;
        long long   nextID_;
        long long   perFile_;
        Format      format_;
        std::vector<std::vector<long>> buffer_;
};

#endif
