// writer.cpp

#include "writer.h"

#include <algorithm>
#include <cstdint>
#include <cstdio>
#include <fstream>
#include <stdexcept>

#include <cerrno>
#include <fcntl.h>
#include <unistd.h>

#include <zlib.h>


namespace
{
    // appends value as `bytes` little-endian bytes
    void putLittleEndian(std::vector<unsigned char> & out, std::uint64_t value, int bytes)
    {
        for (int b = 0; b < bytes; ++b)
        {
            out.push_back(static_cast<unsigned char>(value >> (8 * b)));
        }
    }

    // flushes a written file to disk; file systems that cannot (some network
    // mounts) are left to flush it themselves
    void syncFile(std::string const & path)
    {
        int fd = ::open(path.c_str(), O_RDONLY);
        if (fd < 0)
        {
            throw std::runtime_error { "cannot reopen output file " + path };
        }
        int const result = ::fsync(fd);
        int const error = errno;
        ::close(fd);
        if (result != 0 && error != EINVAL && error != ENOTSUP && error != ENOSYS)
        {
            throw std::runtime_error { "failed flushing output file " + path };
        }
    }

    // flushes a directory's entries to disk, so that a rename survives a
    // crash; where that is not possible it is skipped
    void syncDirectory(std::string const & directory)
    {
        int fd = ::open(directory.c_str(), O_RDONLY);
        if (fd >= 0)
        {
            ::fsync(fd);
            ::close(fd);
        }
    }
}


SampleWriter::SampleWriter(std::string const & directory, long long firstID, long long perFile, Format format) :
    directory_(directory), nextID_(firstID), perFile_(perFile), format_(format)
{}

void SampleWriter::add(std::vector<long> const & sample)
{
    buffer_.push_back(sample);
    if (static_cast<long long>(buffer_.size()) >= perFile_)
    {
        write();
    }
}

void SampleWriter::flush()
{
    if (!buffer_.empty())
    {
        write();
    }
}

void SampleWriter::finish()
{
    flush();
}

void SampleWriter::write()
{
    char name[32];
    std::snprintf(name, sizeof name, "/%012lld.%s", nextID_, format_ == Format::Binary ? "bin.gz" : "csv");
    std::string const path = directory_ + name;
    std::string const partial = path + ".partial";

    if (format_ == Format::Binary)
    {
        writeBinary(partial);
    }
    else
    {
        writeCsv(partial);
    }
    syncFile(partial);
    if (std::rename(partial.c_str(), path.c_str()) != 0)
    {
        throw std::runtime_error { "cannot rename " + partial + " to " + path };
    }
    syncDirectory(directory_);
    ++files_;
    nextID_ += static_cast<long long>(buffer_.size());
    buffer_.clear();
}

void SampleWriter::writeCsv(std::string const & path) const
{
    std::ofstream out { path };
    if (!out)
    {
        throw std::runtime_error { "cannot open output file " + path };
    }
    long long id = nextID_;
    for (auto const & sample : buffer_)
    {
        out << id++;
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
}

void SampleWriter::writeBinary(std::string const & path) const
{
    std::size_t const slices = buffer_.front().size();
    long largest = 0;
    for (auto const & sample : buffer_)
    {
        for (long v : sample)
        {
            largest = v > largest ? v : largest;
        }
    }
    int const width = largest < 65536 ? 2 : 4;

    std::vector<unsigned char> bytes;
    bytes.reserve(32 + buffer_.size() * slices * width);
    bytes.insert(bytes.end(), { 'B', 'I', 'B', 'S' });
    putLittleEndian(bytes, 1, 4);
    putLittleEndian(bytes, slices, 4);
    putLittleEndian(bytes, width, 4);
    putLittleEndian(bytes, static_cast<std::uint64_t>(nextID_), 8);
    putLittleEndian(bytes, buffer_.size(), 8);
    for (auto const & sample : buffer_)
    {
        for (long v : sample)
        {
            putLittleEndian(bytes, static_cast<std::uint64_t>(v), width);
        }
    }

    // level 1: writing is then faster than csv, and the files barely larger
    // than at higher levels
    gzFile out = gzopen(path.c_str(), "wb1");
    if (!out)
    {
        throw std::runtime_error { "cannot open output file " + path };
    }
    // gzwrite takes at most UINT_MAX bytes at a time
    std::size_t written = 0;
    while (written < bytes.size())
    {
        unsigned chunk = static_cast<unsigned>(std::min<std::size_t>(bytes.size() - written, 1u << 30));
        if (gzwrite(out, bytes.data() + written, chunk) != static_cast<int>(chunk))
        {
            gzclose(out);
            throw std::runtime_error { "failed writing output file " + path };
        }
        written += chunk;
    }
    if (gzclose(out) != Z_OK)
    {
        throw std::runtime_error { "failed writing output file " + path };
    }
}
