#!/bin/sh
# Build plus4py inside Docker. Run from WSL2 (or any Linux with Docker):
#   ./build.sh          build libplus4emu.so (Linux) and plus4emu.dll (Windows)
#                       into python/plus4py/ (+ ROMs), and the installable
#                       wheels into dist/
#   ./build.sh test     build, then install the Linux wheel and test it
# Intermediate files live in the docker volume "plus4py-build".
set -e
cd "$(dirname "$0")"
docker build -t plus4py-build .
docker run --rm -v "$PWD":/src -v plus4py-build:/work -e WORK=/work \
  -e HOST_UID="$(id -u)" -e HOST_GID="$(id -g)" plus4py-build sh -c '
    set -e
    sh docker/build_lib.sh linux windows
    sh docker/build_wheel.sh linux windows
    chown -R "$HOST_UID:$HOST_GID" python/plus4py dist
    if [ "$1" = test ]; then
      pip3 install -q dist/plus4py-*manylinux*.whl
      mkdir /tmp/t && cp tests/test_plus4py.py /tmp/t/    # away from python/
      python3 /tmp/t/test_plus4py.py
    fi' sh "$1"
