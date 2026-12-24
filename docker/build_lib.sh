#!/bin/sh
# Runs inside the build container (see ../build.sh).
#   build_lib.sh [linux] [windows]      (default: both)
# Fetches plus4emu + libsndfile, applies our patch, and builds with zig:
#   linux    libplus4emu.so  (this machine's CPU type, glibc >= 2.17)
#   windows  plus4emu.dll    (x86_64, Windows 10 or newer)
# The libraries and the ROMs are copied into python/plus4py/.
set -e

ROOT=$(cd "$(dirname "$0")/.." && pwd)
WORK=${WORK:-$ROOT/build}
PKG="$ROOT/python/plus4py"
PLUS4EMU_REF=939e65233b227a47e5523eca149de8247176e28f
SNDFILE_REF=1.2.2
export ZIG_GLOBAL_CACHE_DIR="$WORK/zig-cache" ZIG_LOCAL_CACHE_DIR="$WORK/zig-cache"

mkdir -p "$WORK" "$PKG/roms"
cd "$WORK"

# Re-fetch plus4emu whenever the patch changes.
PATCH="$ROOT/patches/plus4emu-runcycles.patch"
if [ ! -f plus4emu/.patched ] || ! cmp -s "$PATCH" plus4emu/.patched; then
  rm -rf plus4emu linux/obj windows/obj
  git clone -q https://github.com/istvan-v/plus4emu.git
  git -C plus4emu checkout -q $PLUS4EMU_REF
  git -C plus4emu apply "$PATCH"
  cp "$PATCH" plus4emu/.patched
fi
if [ ! -d libsndfile ]; then
  git clone -q --depth 1 -b $SNDFILE_REF https://github.com/libsndfile/libsndfile.git
fi

for OS in ${*:-linux windows}; do
  case $OS in
    linux)   TARGET=$(uname -m)-linux-gnu.2.17; SYSTEM=Linux; LIB=libplus4emu.so
             DEFS=; LDFLAGS="-shared -s -Wl,--version-script=$ROOT/native/exports.map" ;;
    windows) TARGET=x86_64-windows-gnu; SYSTEM=Windows; LIB=plus4emu.dll
             DEFS=-DBUILDING_PLUS4EMU_LIBRARY; LDFLAGS="-shared -s" ;;
    *)       echo "unknown target: $OS" >&2; exit 1 ;;
  esac
  OUT="$WORK/$OS"
  mkdir -p "$OUT/bin"

  # cmake wants single-word tool names
  tool() { printf '#!/bin/sh\nexec python3 -m ziglang %s "$@"\n' "$2" > "$OUT/bin/$1"; chmod +x "$OUT/bin/$1"; }
  tool cc "cc -target $TARGET"
  tool c++ "c++ -target $TARGET"
  tool ar ar
  tool ranlib ranlib
  tool rc rc

  # Static libsndfile with WAV/AIFF support only (no external codecs).
  if [ ! -f "$OUT/sndfile/lib/libsndfile.a" ]; then
    echo "Building libsndfile for $OS (takes a few minutes, only once)"
    rm -rf "$OUT/sndfile-build"
    cmake -S libsndfile -B "$OUT/sndfile-build" -DCMAKE_BUILD_TYPE=Release \
      -DCMAKE_SYSTEM_NAME=$SYSTEM -DCMAKE_SYSTEM_PROCESSOR="${TARGET%%-*}" \
      -DCMAKE_C_COMPILER="$OUT/bin/cc" -DCMAKE_CXX_COMPILER="$OUT/bin/c++" \
      -DCMAKE_AR="$OUT/bin/ar" -DCMAKE_RANLIB="$OUT/bin/ranlib" \
      -DCMAKE_RC_COMPILER="$OUT/bin/rc" \
      -DBUILD_SHARED_LIBS=OFF -DCMAKE_POSITION_INDEPENDENT_CODE=ON \
      -DENABLE_EXTERNAL_LIBS=OFF -DENABLE_MPEG=OFF -DBUILD_PROGRAMS=OFF \
      -DBUILD_EXAMPLES=OFF -DBUILD_TESTING=OFF -DENABLE_CPACK=OFF \
      -DINSTALL_MANPAGES=OFF -DCMAKE_INSTALL_LIBDIR=lib \
      -DCMAKE_INSTALL_PREFIX="$OUT/sndfile" > /dev/null
    cmake --build "$OUT/sndfile-build" -j"$(nproc)" > /dev/null
    cmake --install "$OUT/sndfile-build" > /dev/null
  fi

  make -C "$ROOT/native" -f plus4.mk -j"$(nproc)" P4="$WORK/plus4emu" \
    SNDFILE="$OUT/sndfile" OBJ="$OUT/obj" LIB="$OUT/obj/$LIB" \
    CC="$OUT/bin/cc" CXX="$OUT/bin/c++" DEFS="$DEFS" LDFLAGS="$LDFLAGS"
  cp "$OUT/obj/$LIB" "$PKG/"
  echo "Built $PKG/$LIB"
done
cp "$WORK/plus4emu/roms/"*.rom "$PKG/roms/"
