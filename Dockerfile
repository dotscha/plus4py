# Toolchain image for building plus4py. Sources are mounted at /src at run
# time (see build.sh); nothing is installed on the host.
# zig is the C/C++ compiler for both targets (Linux .so and Windows DLL).
FROM ubuntu:22.04
RUN apt-get update \
 && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
      make cmake git ca-certificates python3 python3-pip \
 && rm -rf /var/lib/apt/lists/* \
 && pip3 install --no-cache-dir ziglang==0.17.1 setuptools==80.9.0 wheel==0.45.1
WORKDIR /src
