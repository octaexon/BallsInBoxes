# builds the simulator, bin/bib3d, and runs the tests
#
#   make               build bin/bib3d
#   make test          build and run every test
#   make clean         remove bin/
#   make CXX=g++-14    use another compiler

CXX      ?= c++
CXXFLAGS ?= -std=c++17 -O2 -Wall -Wextra

SOURCES  := src/chain.cpp src/options.cpp src/writer.cpp
HEADERS  := $(wildcard src/*.h)

.PHONY: all test clean

all: bin/bib3d

bin/bib3d: src/main.cpp $(SOURCES) $(HEADERS)
	@mkdir -p bin
	$(CXX) $(CXXFLAGS) -I src src/main.cpp $(SOURCES) -o $@

bin/test_simulator: tests/test_simulator.cpp $(SOURCES) $(HEADERS)
	@mkdir -p bin
	$(CXX) $(CXXFLAGS) -I src tests/test_simulator.cpp $(SOURCES) -o $@

test: bin/bib3d bin/test_simulator
	./tests/run_tests

clean:
	rm -rf bin
