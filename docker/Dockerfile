ARG DEBIAN_BASE=debian:13-slim
FROM ${DEBIAN_BASE}

RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        binutils ca-certificates clang cmake g++ gcc git libclang-rt-19-dev linux-perf lld llvm \
        ninja-build procps python3 time util-linux \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /work
