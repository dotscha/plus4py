# plus4py

*[Magyar változat](README.hu.md)*

Drive the [plus4emu](https://github.com/istvan-v/plus4emu) Commodore Plus/4 emulator from Python, headless.

- Python side: `python/plus4py/` is a single pure-Python module that uses `ctypes`. It needs no compiler and no Python headers, and works with any Python 3.
- Native side: `libplus4emu.so` (Linux) or `plus4emu.dll` (Windows) is the upstream `plus4lib` C API plus a small extension (`native/plus4ext.cpp`) and a small patch to the emulator core (`patches/`). The patch adds exact cycle stepping and breakpoints that stop before the instruction runs. The library is self-contained and depends only on the system's C runtime.

## Install

Download the wheel for your system from the project's GitHub Releases page and install it. No compiler, Docker or other package is needed:

```sh
pip install plus4py-0.1.0-py3-none-win_amd64.whl                  # Windows 10+, 64-bit Python
pip install plus4py-0.1.0-py3-none-manylinux2014_x86_64.whl       # Linux, glibc 2.17+
```

## Build

The build runs in Docker, so nothing needs to be installed on the host.

From Linux (or WSL2):

```sh
cd plus4py
./build.sh          # -> python/plus4py/: libplus4emu.so, plus4emu.dll, roms/
                    #    dist/: the wheels for Windows and Linux
./build.sh test     # build, then install the Linux wheel and test it
```

Both libraries are compiled with zig (`zig cc` / `zig c++`, from the `ziglang` pip package in the image). The first build compiles libsndfile for both targets and takes several minutes; later ones are quick.

On Windows the package then works with a normal 64-bit Python 3, without WSL. To check it, run this in PowerShell or cmd:

```bat
cd plus4py
python tests\test_plus4py.py
```

The build pins plus4emu to commit `939e652` and builds libsndfile 1.2.2 statically (WAV support only). Intermediate files are kept in the Docker volume `plus4py-build`. Run `docker volume rm plus4py-build` to do a clean build.

## Use

Full documentation of the Python API is in **[docs/plus4py.md](docs/plus4py.md)**: concepts, the complete API reference, recipes and internals.

```python
import sys; sys.path.insert(0, "python")
from plus4py import Plus4

emu = Plus4()                 # PAL Plus/4, 64K, 3-plus-1 ROM
emu.boot()                    # run until READY.

emu.load_prg("game.prg")      # or: emu.attach_disk("disk.d64"); emu.load_from_disk("*")
emu.run_basic()               # types RUN<return>     (emu.sys(4109) types SYS4109)

emu.run(10_000)               # exactly 10000 cycles, then paused
emu.run_frames(50)            # or whole frames / emu.run_seconds(1.5)
emu.run_until(0x100D)         # run until the CPU is about to execute $100D
emu.run_until_raster(100, 200)  # run until the beam is at line 100, x=200
print(emu.raster)             # current beam position (x, y)

emu.read(0x0C00, 40)          # bytes as the CPU sees them
emu.write(0xFF19, 0x32)       # poke (also emu.peek / emu.poke)
emu.regs; emu.set_regs(PC=0x2000)
print(emu.disassemble(0x100D, 5))
print(emu.screen_text())      # 40x25 text screen as a string

emu.set_sid(model="6581")         # SID card at $FD40 (also: d400=True, c64_clock=True)
emu.record_audio_start("out.wav") # TED + SID sound -> mono 16-bit WAV (48 kHz)
emu.run_seconds(3)
emu.record_audio_stop()
emu.capture_audio_start()         # sound into memory instead of / besides a file
emu.run_frames(50)
samples = emu.capture_audio_read()  # array('h'), mono int16; np.frombuffer(samples, np.int16)
emu.capture_audio_stop()

emu.save_screenshot("shot.png")   # 384x288 PNG, no dependencies
emu.screenshot()                  # raw RGB bytes (emu.screenshot_image() -> PIL)
emu.save_screenshot("mid.png", live=True)  # frame being drawn, exact to the cycle
```

The full example is in `examples/demo.py`, and `tests/test_plus4py.py` covers PRG, SYS, D64, breakpoints and snapshots.

### Configuration (`Plus4(...)` arguments)

| argument | default | meaning |
|---|---|---|
| `ram_kb` | 64 | 16, 32, 64, 256 or 1024 (16 + `function_rom=False` = C16) |
| `ntsc` | False | NTSC kernal, clock and palette |
| `function_rom` | True | load the 3-plus-1 ROM |
| `cpu_multiplier` | 1 | CPU clock multiplier |
| `sid` | False | SID card emulation (also turns on automatically when the SID is written) |
| `sid_model` | `"8580"` | `"8580"` or `"6581"`; more options in `set_sid()` |
| `acia` | False | 6551 ACIA emulation |
| `iec_dir` | `.` | host directory for IEC-level drive emulation |
| `audio_file` | None | start recording to this WAV file right away (same as `record_audio_start`) |
| `rom_dir` | bundled | alternative ROM directory |

Media and state: `attach_disk(path, unit=8, drive="1541"|"1551"|"1581")`, `attach_tape(path)`, `save_state` / `load_state`, `save_prg`.

Input: `type_text("LIST\n")` pastes text through the keyboard buffer. `key(code, pressed)` and `press(code)` send raw key events, with key codes as listed in plus4emu's `config/p4_keys.cfg`.

### Timing and breakpoints

- A cycle is one TED single-clock cycle: about 886,724 per second on PAL and 894,886 on NTSC. That is 57 cycles per raster line, and 17,784 per PAL frame. In the TED's fast mode the CPU runs 2 cycles per tick.
- `add_breakpoint(addr, kind)` takes `kind` = `exec`, `read`, `write`, `any` or `video`. After that, `run()` returns the hit as a dict, or `None` if no breakpoint was hit.
  - An `exec` breakpoint stops before the instruction runs, with PC equal to the breakpoint address. Calling `run()` again continues from there.
  - A `read` or `write` breakpoint stops right after the access, so the CPU may be mid-instruction.
- Raster: `emu.raster` returns the beam position `(x, y)`. Here x runs from 0 to 455 pixels in steps of 8 (one cycle), and y is the TED raster line (0–311 on PAL, 0–261 on NTSC, the same as `$FF1C/$FF1D`).
  - `add_raster_breakpoint(y, x=0)` stops when the beam reaches that position, once per frame. `run_until_raster(y, x)` runs until it gets there once.
  - After the stop, `raster` shows a position one cycle (8 pixels) later, and the CPU may be mid-instruction. `breakpoint_hit()` gives the hit position in `x` and `y`.
- Sound: `record_audio_start(path, sample_rate=48000)` / `record_audio_stop()` write TED and SID sound as a mono 16-bit WAV file. Sound is only produced while the emulation runs, so a recording runs on emulated time, not wall time. The upstream `Plus4VM_SetAudioOutputFile` never wrote any data; the patch fixes this.
- Memory capture: `capture_audio_start()` / `capture_audio_read()` / `capture_audio_stop()` collect the same samples in memory instead of a file. `read()` returns what has arrived since the last read. It can run alongside a WAV recording, but both then share one sample rate (`audio_sample_rate`).
- Mid-frame screenshots: `screenshot(live=True)` (also `save_screenshot(..., live=True)` and `screenshot_image(live=True)`) returns the frame currently being drawn, exact to the cycle.
  - Above the beam, and to the left of it in its current line, you get the new frame; below it, the previous one.
  - Each `run(1)` adds 8 new pixels, so you can follow how the picture is built up cycle by cycle.
  - Screen coordinates differ from raster coordinates: the screenshot shows only the visible area.
- SID: `set_sid(enabled, model, d400, c64_clock, digiblaster, volume_db)`. The SID card's registers are at `$FD40–$FD5F`, plus `$D400` with `d400=True`.
- A freshly attached 1541 needs about 1 s of emulated time to finish its self test. `load_from_disk()` waits for this.
- Speed: about 30× real time on one core, including screen capture.

## Layout

```
Dockerfile, build.sh        toolchain image + host entry point
pyproject.toml              package metadata (the version is in python/plus4py/__init__.py)
docs/plus4py.md             plus4py documentation
docker/build_lib.sh         build steps run inside the container (Linux + Windows, zig)
docker/build_wheel.sh       packs the wheels into dist/
patches/                    patch to the plus4emu core
native/                     extension source + plus4.mk (make -f plus4.mk)
python/plus4py/             the Python package (the build adds the .so, the .dll and the ROMs)
examples/, tests/
```

## Release

1. Set `__version__` in `python/plus4py/__init__.py`.
2. Run `./build.sh test`.
3. On GitHub create a release for that version and attach the two files from `dist/`. `dist/` itself is not committed.

## License

GPL v2 or later (`LICENSE`), because plus4py contains plus4emu. The other parts and the ROM images are listed in `THIRD-PARTY.md`.

## Next steps

- Optional live window: feed `screenshot()` frames to a small viewer.
