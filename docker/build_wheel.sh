#!/bin/sh
# Runs inside the build container after build_lib.sh (see ../build.sh).
#   build_wheel.sh [linux] [windows]      (default: both)
# Packs python/plus4py with one library and the ROMs into dist/*.whl.
# ctypes needs no Python headers, so one wheel per system fits any Python 3.
set -e

ROOT=$(cd "$(dirname "$0")/.." && pwd)
WORK=${WORK:-$ROOT/build}
ZIGLIB=$(python3 -c 'import os, ziglang; print(os.path.dirname(ziglang.__file__))')/lib

mkdir -p "$ROOT/dist"
rm -f "$ROOT/dist/"plus4py-*.whl

for OS in ${*:-linux windows}; do
  case $OS in
    linux)   LIB=libplus4emu.so; PLAT=manylinux2014_$(uname -m) ;;   # glibc 2.17
    windows) LIB=plus4emu.dll;   PLAT=win_amd64 ;;
    *)       echo "unknown target: $OS" >&2; exit 1 ;;
  esac
  STAGE="$WORK/wheel-$OS"
  rm -rf "$STAGE"
  mkdir -p "$STAGE/python/plus4py/roms" "$STAGE/docs" "$STAGE/licenses"
  cp "$ROOT/pyproject.toml" "$ROOT/LICENSE" "$ROOT/THIRD-PARTY.md" "$STAGE/"
  cp "$ROOT/docs/plus4py.md" "$STAGE/docs/"
  cp "$ROOT/python/plus4py/"*.py "$ROOT/python/plus4py/$LIB" "$STAGE/python/plus4py/"
  cp "$ROOT/python/plus4py/roms/"*.rom "$STAGE/python/plus4py/roms/"
  cp "$WORK/plus4emu/licenses/LICENSE.dotconf" "$STAGE/licenses/dotconf.txt"
  cp "$WORK/libsndfile/COPYING" "$STAGE/licenses/libsndfile.txt"
  cp "$ZIGLIB/libcxx/LICENSE.TXT" "$STAGE/licenses/llvm.txt"
  if [ $OS = windows ]; then
    cp "$ZIGLIB/libc/mingw/COPYING" "$STAGE/licenses/mingw-w64.txt"
  fi
  printf '[bdist_wheel]\nplat_name = %s\n' "$PLAT" > "$STAGE/setup.cfg"
  pip3 wheel -q --no-deps --no-build-isolation -w "$ROOT/dist" "$STAGE"
done
ls -l "$ROOT/dist/"
