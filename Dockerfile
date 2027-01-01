# The simulator and the Python pipeline in one image, for Google Cloud Batch.
#
#   docker build --platform linux/amd64 -t bib .               the image
#   docker build --platform linux/amd64 --target test .        also run the tests
#   docker run --rm bib                                        the benchmark
#   docker run --rm -v "$PWD/runs:/runs" bib simulate --project /runs/p --config /runs/p/config
#
# Built for x86-64 with the Makefile's default flags (-O2, no -march), so one
# image runs on every machine family in the benchmark (C2D, C3D, C4D, T2D) and
# its numerics match the Linux builds in CI.

ARG DEBIAN=trixie

# --- build: compile bin/bib3d and the C++ test binary ----------------------
FROM debian:${DEBIAN}-slim AS build
RUN apt-get update \
 && apt-get install -y --no-install-recommends g++ make zlib1g-dev \
 && rm -rf /var/lib/apt/lists/*
WORKDIR /src
COPY Makefile ./
COPY src ./src
COPY tests/test_simulator.cpp ./tests/
RUN make bin/bib3d bin/test_simulator

# --- test: the whole suite, against the compiled binaries -------------------
# Only built when asked for with --target test. Run it natively (on an Arm
# Mac: --platform linux/arm64): under x86-64 emulation a missing executable
# exits with status 127 instead of raising OSError, so two tests in
# test_errors.py fail there though nothing is wrong.
FROM debian:${DEBIAN}-slim AS test
RUN apt-get update \
 && apt-get install -y --no-install-recommends make python3 python3-numpy python3-matplotlib \
 && rm -rf /var/lib/apt/lists/*
WORKDIR /opt/bib
COPY . .
COPY --from=build /src/bin ./bin
# run_tests would rebuild with make; the binaries are already newer than the
# sources, so make does nothing and needs no compiler.
ENV MPLBACKEND=Agg
RUN ./tests/run_tests

# --- runtime: the simulator, bibtools and the benchmark ---------------------
FROM debian:${DEBIAN}-slim
RUN apt-get update \
 && apt-get install -y --no-install-recommends zlib1g python3 python3-numpy \
 && rm -rf /var/lib/apt/lists/* \
 && useradd --create-home --uid 1000 bib
WORKDIR /opt/bib
COPY bib ./
COPY bibtools ./bibtools
COPY tools ./tools
COPY --from=build /src/bin/bib3d ./bin/bib3d
ENV PATH=/opt/bib:$PATH \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1
USER bib
# `docker run bib` runs the benchmark; `docker run bib <command> ...` runs
# ./bib <command>, e.g. simulate or analyse.
ENTRYPOINT ["/opt/bib/tools/entrypoint"]
CMD ["benchmark"]
