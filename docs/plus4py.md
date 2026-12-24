# plus4py

*[Magyar változat](https://github.com/dotscha/plus4py/blob/main/docs/plus4py.hu.md)*

`plus4py` drives the [plus4emu](https://github.com/istvan-v/plus4emu) Commodore Plus/4 emulator from Python. It runs headless and is precise to the clock cycle. With it you can:

- configure the machine (Plus/4 or C16, PAL or NTSC, RAM size, SID card);
- load PRG files, disk images and tapes, and type `RUN` or `SYS`;
- run an exact number of cycles, frames or seconds, or until a breakpoint;
- read and write memory and CPU registers, and disassemble code;
- take screenshots, including the frame that is still being drawn;
- record the TED and SID sound output to a WAV file or to memory.

```python
from plus4py import Plus4

with Plus4() as emu:              # PAL Plus/4, 64 KB, 3-plus-1 ROM
    emu.boot()                    # run until READY.
    emu.load_prg("game.prg")
    emu.run_basic()               # types RUN<return>
    emu.run_seconds(2)
    print(emu.screen_text())
    emu.save_screenshot("game.png")
```

---

## Contents

1. [Building and installing](#1-building-and-installing)
2. [Concepts](#2-concepts)
3. [API reference](#3-api-reference)
   - [Creating an emulator](#31-creating-an-emulator)
   - [Running](#32-running)
   - [Breakpoints](#33-breakpoints)
   - [Raster position and raster breakpoints](#34-raster-position-and-raster-breakpoints)
   - [Keyboard and screen text](#35-keyboard-and-screen-text)
   - [Programs, disks, tapes, snapshots](#36-programs-disks-tapes-snapshots)
   - [Memory and CPU](#37-memory-and-cpu)
   - [Screen capture](#38-screen-capture)
   - [Sound and SID](#39-sound-and-sid)
   - [Errors](#310-errors)
4. [Recipes](#4-recipes)
5. [How it works](#5-how-it-works)
6. [Limitations and notes](#6-limitations-and-notes)

---

## 1. Building and installing

Install the wheel for your system:

```sh
pip install plus4py-0.1.0-py3-none-win_amd64.whl                  # Windows 10+, 64-bit Python
pip install plus4py-0.1.0-py3-none-manylinux2014_x86_64.whl       # Linux, glibc 2.17+
```

It contains everything, including the ROMs. `screenshot_image()` also needs Pillow (`pip install Pillow`). The rest of this section is only for building it yourself.

`plus4py` has two parts:

- `plus4py/__init__.py` is pure Python and uses `ctypes`. It needs no compiler and no Python headers, and works with any Python 3.
- `plus4py/libplus4emu.so` (Linux) or `plus4py/plus4emu.dll` (Windows) is the emulator: plus4emu's `plus4lib` with a small patch and extension. The `roms/` folder sits next to it. The Linux library needs glibc 2.17 or newer (not musl, so not Alpine); the DLL needs 64-bit Windows 10 or newer and a 64-bit Python.

Build it with Docker, so nothing is installed on the host. Run this from WSL2 or any Linux machine with Docker:

```sh
./build.sh          # builds libplus4emu.so and plus4emu.dll into python/plus4py/, copies the ROMs,
                    # and packs the wheels into dist/
./build.sh test     # builds, then installs the Linux wheel and runs the tests on it
```

The build pins plus4emu to commit `939e652`, applies `patches/plus4emu-runcycles.patch`, and builds libsndfile 1.2.2 statically (WAV only). Both libraries are compiled with zig, so the Windows DLL is cross-compiled in the same Linux container. Intermediate files are kept in the Docker volume `plus4py-build`.

To use the package without installing it, put the `python/` folder on the module path:

```python
import sys; sys.path.insert(0, "/path/to/plus4py/python")
from plus4py import Plus4
```

The package picks the library for the system it runs on, so the same `python/` folder works on both. To test the DLL, run `python tests\test_plus4py.py` with Windows' own Python (not in WSL).

---

## 2. Concepts

### Cycles

All timing is counted in **TED single clock cycles**: the clock that the TED uses to count raster cycles.

| | PAL | NTSC |
|---|---|---|
| cycles per second (`cycles_per_second`) | 886 723.75 | 894 886.25 |
| cycles per raster line | 57 | 57 |
| raster lines per frame | 312 | 262 |
| cycles per frame (`cycles_per_frame`) | 17 784 | 14 934 |

The CPU gets 1 or 2 of its own cycles per TED cycle. The TED switches it between single clock (while it fetches display data) and double clock (in the borders). `emu.cycles` counts TED cycles since the emulator was created.

### Frames

`emu.frames` counts complete video frames, at about 50 per second on PAL. `run_frames(n)` runs until `n` more frames have been completed.

### Coordinates

There are two different coordinate systems:

- **Raster position** (`emu.raster`) is where the TED's beam is:
  - x is 0–455 pixels and changes in steps of 8 (one cycle);
  - y is the TED raster line: 0–311 on PAL, 0–261 on NTSC. This is the same value as `$FF1C/$FF1D`.
- **Screenshot pixels** (`emu.screenshot()`) form a 384×288 image of the visible picture, borders included. In the default 40×25 text mode, the 320×200 text area is at **x 32–351, y 41–240**.

### Memory addresses

- **CPU addresses** (`cpu=True`, the default) are 16-bit addresses as the CPU sees them right now: ROM or RAM depending on banking, and I/O at `$FD00–$FF3F`.
- **Physical addresses** (`cpu=False`) are 22-bit: `segment << 14 | offset`.
  - RAM byte `a` (64 KB machine) is at **`0x3F0000 + a`**. Use this to read RAM that is hidden under ROM.
  - ROM segments: 0 is BASIC, 1 is KERNAL, 2–3 are 3-plus-1, 4–7 are cartridges. For example, the KERNAL starts at `0x004000`.

---

## 3. API reference

### 3.1 Creating an emulator

```python
Plus4(ram_kb=64, ntsc=False, function_rom=True, cpu_multiplier=1,
      sid=False, sid_model="8580", acia=False, rom_dir=None,
      iec_dir=None, audio_file=None, lib_path=None)
```

| argument | default | meaning |
|---|---|---|
| `ram_kb` | `64` | RAM size: 16, 32, 64, 256 or 1024 KB. Use `ram_kb=16, function_rom=False` for a C16. |
| `ntsc` | `False` | NTSC KERNAL, NTSC clock and NTSC palette. |
| `function_rom` | `True` | Load the 3-plus-1 ROM. |
| `cpu_multiplier` | `1` | CPU clock multiplier. |
| `sid` | `False` | Enable SID card emulation. The SID also turns on by itself when a program writes to it. |
| `sid_model` | `"8580"` | `"8580"` or `"6581"`. More options are in `set_sid()`. |
| `acia` | `False` | Emulate the 6551 ACIA. |
| `rom_dir` | bundled `roms/` | Folder with `p4_basic.rom`, `p4kernal.rom`, `p4_ntsc.rom`, `3plus1.rom`, `dos1541.rom`, `dos1551.rom` and `dos1581.rom`. |
| `iec_dir` | `"."` | Host folder that the IEC-level drive gives access to (see `attach_disk`). |
| `audio_file` | `None` | Start recording sound to this WAV file right away. |
| `lib_path` | bundled | Path to `libplus4emu.so` or `plus4emu.dll`. |

The new machine has had a cold reset and is ready to run. Call `boot()` to get to the BASIC prompt.

| member | |
|---|---|
| `close()` | Free the emulator, and close any open WAV recording. Also called by `with Plus4() as emu:` and on garbage collection. |
| `reset(cold=False)` | Reset the machine. `cold=True` also resets TED registers and memory banking. |
| `WIDTH`, `HEIGHT` | 384, 288: the screenshot size. |
| `ntsc` | Whether the machine is NTSC. |
| `cycles_per_second`, `cycles_per_frame` | See [Cycles](#cycles). |

You can run several `Plus4` objects in one process; each is a separate machine. A single object must not be used from several threads at once.

### 3.2 Running

| method / property | returns | description |
|---|---|---|
| `run(cycles)` | hit or `None` | Runs **exactly** `cycles` TED cycles, or until a breakpoint triggers. Returns the breakpoint hit (see `breakpoint_hit()`) or `None`. |
| `run_seconds(seconds)` | hit or `None` | `run(seconds × cycles_per_second)`. |
| `run_frames(n=1)` | hit or `None` | Runs until `n` more frames have been completed, or until a breakpoint triggers. |
| `run_until(pc, max_cycles=10_000_000)` | `bool` | Runs until the CPU is about to execute the instruction at `pc`. Returns `False` on timeout. |
| `boot(timeout=10.0)` | — | Runs until `READY.` is on screen (about 0.2 s). Raises `Plus4Error` on timeout. |
| `wait_for_text(text, timeout=10.0)` | `bool` | Runs frame by frame until `text` appears in `screen_text()`. |
| `cycles` | `int` | TED cycles run so far. |
| `frames` | `int` | Complete frames output so far. |

```python
c = emu.cycles
emu.run(1000)
assert emu.cycles - c == 1000     # always exact unless a breakpoint stopped it
```

Emulation runs only inside these calls. Between calls the machine is frozen, so you can inspect and change anything.

### 3.3 Breakpoints

| method | description |
|---|---|
| `add_breakpoint(addr, kind="exec", priority=3)` | `kind` is `"exec"` (opcode fetch), `"read"`, `"write"`, `"any"` or `"video"` (see 3.4). |
| `remove_breakpoint(addr, kind="exec")` | Remove one breakpoint. |
| `clear_breakpoints()` | Remove all breakpoints. |
| `breakpoint_hit()` | The breakpoint that stopped the last `run*` call, or `None`. |

A breakpoint hit is a dict:

```python
{"context": 0,          # 0 = main CPU, 1-4 = drive 8-11, 5 = printer
 "type": "exec",        # "exec", "read", "write", "video" (or "step")
 "addr": 0x100D,        # address (for "video": y * 128 + x / 4)
 "value": 0xA9,         # byte read or written
 "x": ..., "y": ...}    # only for "video": the raster position
```

**Where execution stops:**

- **`exec`:** the machine stops *before* the instruction runs. `regs["PC"]` equals the breakpoint address, and nothing of the instruction has happened yet. Calling `run()` again continues from there without stopping again at the same place.
- **`read` / `write`:** the machine stops right after the access, at the end of that cycle. The CPU may be in the middle of an instruction.
- **Every hit:** each time execution reaches the breakpoint again, `run()` stops again.

```python
emu.add_breakpoint(0x2000)                 # exec breakpoint
hit = emu.run(1_000_000)
if hit:
    print(hex(hit["addr"]), emu.regs)
```

### 3.4 Raster position and raster breakpoints

| method / property | description |
|---|---|
| `raster` | Current beam position `(x, y)`; see [Coordinates](#coordinates). |
| `add_raster_breakpoint(y, x=0)` | Stop when the beam reaches line `y` at horizontal position `x`. `x` is rounded down to 8 pixels. Triggers once per frame. |
| `remove_raster_breakpoint(y, x=0)` | Remove it. |
| `run_until_raster(y, x=0, max_cycles=1_000_000)` | Run until the beam is at `(x, y)` once. Returns `True` if it got there. |

After the stop, `raster` already shows one cycle (8 pixels) later, because the cycle that hit is completed. The hit dict's `x` and `y` give the exact position. The CPU may be mid-instruction.

```python
emu.run_until_raster(100, 200)
emu.breakpoint_hit()      # {..., 'type': 'video', 'x': 200, 'y': 100}
emu.raster                # (208, 100)
emu.peek(0xFF1D)          # 100
```

### 3.5 Keyboard and screen text

| method | description |
|---|---|
| `type_text(text)` | Paste text through the KERNAL keyboard buffer. `"\n"` is RETURN. The text is typed while the emulation runs, so run some frames afterwards. Use upper case for BASIC. |
| `run_basic()` | `type_text("RUN\n")`. |
| `sys(addr)` | `type_text("SYS<addr>\n")`. |
| `key(code, pressed)` | Raw key matrix event. Key codes are listed in plus4emu's `config/p4_keys.cfg`. |
| `press(code, frames=3)` | Press `code`, run `frames` frames, release it, run `frames` frames. |
| `screen_text()` | The 40×25 text screen as a string, with lines separated by `"\n"` and trailing spaces trimmed. |

### 3.6 Programs, disks, tapes, snapshots

| method | description |
|---|---|
| `load_prg(path)` | Load a PRG or P00 file straight into memory at its load address, and set the BASIC pointers. No drive is needed. |
| `save_prg(path)` | Save the BASIC program in memory as a PRG file. |
| `attach_disk(path, unit=8, drive="1541")` | Attach a D64 or D81 image to unit 8–11. `drive` is `"1541"` or `"1551"`; `"1551"` only works for units 8–9. D81 images always use a 1581. `path=None` detaches the image. |
| `load_from_disk(name="*", unit=8, timeout=60.0)` | Type `LOAD"name",unit` and wait for `READY.`. A newly attached drive needs about 1 s of emulated time for its self-test; this method waits for that. |
| `attach_tape(path, play=True)` | Open a tape image (plus4emu `.tap` or a WAV file) and press PLAY. |
| `save_state(path)` / `load_state(path)` | plus4emu snapshot: RAM, ROM and all hardware registers. Clock settings, tape, disk and breakpoints are not saved. |

**Host folder as a drive.** The IEC-level emulation gives the machine direct access to the files in `iec_dir`:

```python
emu = Plus4(iec_dir="/path/to/files")
emu.boot()
emu.attach_disk(None, unit=8, drive="1551")   # no image + 1551 = IEC-level access
emu.type_text('LOAD"HELLO",8\n')               # loads /path/to/files/hello.prg
```

### 3.7 Memory and CPU

| method / property | description |
|---|---|
| `read(addr, n=1, cpu=True)` | `n` bytes as `bytes`. See [Memory addresses](#memory-addresses) for `cpu=False`. |
| `write(addr, data, cpu=True)` | Write a byte (`int`) or a sequence of bytes. With `cpu=True`, writes to `$FD00–$FF3F` go to the I/O registers (TED, SID card and so on). |
| `peek(addr)` / `poke(addr, value)` | Single byte. |
| `regs` | `{"PC", "SR", "AC", "XR", "YR", "SP"}` of the main CPU. |
| `set_regs(**kw)` | For example `set_regs(PC=0x2000, AC=0)`. Registers you don't give are kept. A new PC takes effect after the current instruction. |
| `disassemble(addr, count=10)` | `count` instructions as text, one per line. |

```python
emu.write(0x2000, bytes([0xA9, 0x05, 0x8D, 0x19, 0xFF, 0x60]))  # LDA #5 / STA $FF19 / RTS
emu.sys(0x2000)
emu.run_frames(5)
print(emu.disassemble(0x2000, 3))
print(emu.read(0x3F0000 + 0xD000, 16, cpu=False).hex())       # RAM under the KERNAL ROM
```

### 3.8 Screen capture

| method | returns |
|---|---|
| `screenshot(live=False)` | `bytes`: 384×288 packed RGB, 331 776 bytes, rows top to bottom. |
| `screenshot_image(live=False)` | `PIL.Image` in RGB mode. Needs Pillow. |
| `save_screenshot(path, live=False)` | Writes a PNG file. No extra modules are needed. |

The pixel `(x, y)` starts at index `(y * 384 + x) * 3`. With NumPy:

```python
import numpy as np
img = np.frombuffer(emu.screenshot(), np.uint8).reshape(288, 384, 3)
```

- **`live=False`** gives the last complete frame.
- **`live=True`** gives the frame that is being drawn, exact to the cycle:
  - above the beam, and to the left of it on the beam's own line, you see the new frame;
  - below it you still see the previous frame;
  - each `run(1)` adds 8 new pixels.

  This lets you watch a picture being built up cycle by cycle:

  ```python
  emu.run_until_raster(150)
  for i in range(57):                       # one raster line, cycle by cycle
      emu.run(1)
      emu.save_screenshot(f"cycle_{i:02}.png", live=True)
  ```

Colours come from plus4emu's PAL (or NTSC) palette decoder. On NTSC the bottom of the 288-line image is not updated.

### 3.9 Sound and SID

| method / property | description |
|---|---|
| `set_sid(enabled=True, model="8580", d400=False, c64_clock=False, digiblaster=False, volume_db=0)` | SID card emulation, with registers at `$FD40–$FD5F`. `d400=True` also maps the SID at `$D400`. `c64_clock=True` runs the SID at the C64 clock; without it, it runs at the TED single clock. `volume_db` is −8 to +2. |
| `record_audio_start(path, sample_rate=48000, high_quality=True)` | Write the mixed TED and SID output to a WAV file: mono, 16-bit. |
| `record_audio_stop()` | Stop and close the WAV file. Returns its path. |
| `recording_audio` | Whether a WAV recording is running. |
| `capture_audio_start(sample_rate=48000, high_quality=True)` | Collect the sound in memory. |
| `capture_audio_read()` | Samples since the last read, as `array('h')`: mono, signed 16-bit. They are removed from the buffer. |
| `capture_audio_stop()` | Stop capturing. Returns the samples not read yet. |
| `audio_sample_rate` | The sample rate in use, or `None`. |

Things to know about sound:

- **Emulated time:** sound is produced only while the emulation runs. One emulated second gives one second of audio, however fast the emulator runs.
- **WAV and memory together:** a WAV recording and a memory capture can run at the same time and get identical samples. They then share one sample rate; asking for a different rate raises `Plus4Error`.
- **Lost tail:** a few milliseconds at the very end may be missing, because the sample rate converter keeps them in its buffer.

```python
emu.capture_audio_start()
emu.run_seconds(1)
samples = emu.capture_audio_read()          # about 48 000 samples
emu.capture_audio_stop()
```

### 3.10 Errors

Failures in the emulator raise `plus4py.Plus4Error(RuntimeError)` with plus4emu's message. Examples are a missing ROM, an unreadable disk image, or a wrong snapshot file.

---

## 4. Recipes

### Run a program and wait until it returns

```python
emu.load_prg("tool.prg")
emu.sys(4109)
emu.run_frames(2)                     # let the KERNAL process the SYS
assert emu.wait_for_text("READY.", timeout=5)
```

### Measure how many cycles a routine takes

```python
emu.add_breakpoint(0x2000)            # start of the routine
emu.sys(0x2000)
emu.run(5_000_000)
start = emu.cycles
emu.clear_breakpoints()
emu.add_breakpoint(0x2050)            # its RTS
emu.run(5_000_000)
print("TED cycles:", emu.cycles - start)
```

### Test screen output

```python
emu.load_prg("hello.prg"); emu.run_basic(); emu.run_frames(10)
assert "HELLO WORLD" in emu.screen_text()
assert emu.peek(0x0C00) == 8          # screen RAM, first character
```

### Record a tune

```python
emu = Plus4()
emu.boot()
emu.load_prg("tune.prg")
emu.run_basic()
emu.record_audio_start("tune.wav")
emu.run_seconds(140)
emu.record_audio_stop()
```

### Make a video of a demo

```python
for i in range(500):
    emu.run_frames(1)
    emu.save_screenshot(f"frames/f{i:04}.png")
# ffmpeg -framerate 50 -i frames/f%04d.png -vf scale=768:576:flags=neighbor out.mp4
```

### Check the frame rate of an effect

```python
emu.add_breakpoint(0xFF14, "write")   # e.g. the program flips $FF14 once per new picture
last = None
for _ in range(100):
    emu.run(200_000)
    if last: print((emu.cycles - last) / emu.cycles_per_frame, "frames")
    last = emu.cycles
```

---

## 5. How it works

```
Python (plus4py/__init__.py, ctypes)
   │
   ▼
libplus4emu.so / plus4emu.dll
   ├── plus4lib/plus4api.cpp   upstream C API (Plus4VM_*)
   ├── native/plus4ext.cpp     extension (Plus4X_*)
   └── plus4emu core           patched: patches/plus4emu-runcycles.patch
```

**The extension (`Plus4X_*`) adds:**

| function | purpose |
|---|---|
| `Plus4X_Create/Destroy/GetVM/GetVideoDecoder` | create a VM with the video decoder, breakpoint callback and audio callback attached |
| `Plus4X_RunCycles` | run exactly N TED cycles, or until a breakpoint |
| `Plus4X_GetCycleCounter`, `Plus4X_GetFrameCount` | counters |
| `Plus4X_GetBreakPoint` | the last breakpoint hit |
| `Plus4X_GetScreen` | the 384×288 RGB frame, either complete or live (including the partly drawn current line) |
| `Plus4X_SetAudioCapture`, `Plus4X_ReadAudio` | the memory audio buffer |

**The core patch:**

- **TED:** a cycle counter and a stop flag. Its video output buffer is flushed when a run ends, so live screenshots are exact to the cycle.
- **CPU:** stalls at the opcode fetch while a stop is pending. An opcode breakpoint therefore stops *before* the instruction. `breakSkipPC` makes sure that resuming does not trigger the same breakpoint again.
- **`plus4api.cpp`:** `AudioOutput_::sendAudioData` now calls the base class. Without this, upstream `Plus4VM_SetAudioOutputFile` never wrote any data.
- **`soundio.cpp`:** on Windows, WAV file names are treated as UTF-8 like all other file names, so accented paths work.

The whole `Plus4VM_*` API of `plus4lib/plus4emu.h` is available from Python as `emu._lib.Plus4VM_...(emu._vm, ...)` for anything the wrapper doesn't cover. If you do this, you have to set the function's `argtypes` yourself.

---

## 6. Limitations and notes

- **Speed:** about 30× real time on one core, with screen capture.
- **No window:** there is no display window or real-time audio playback. Only screenshots, WAV files and memory capture.
- **Sound across platforms:** the Linux and Windows builds can differ by 1 in a few 16-bit samples (floating-point rounding). Screen, memory and timing are the same.
- **Drive start-up:** a newly attached 1541 needs about 1 s of emulated time for its self-test before it answers. `load_from_disk` waits for this; raw `LOAD` typed earlier hangs.
- **`type_text` timing:** it relies on the KERNAL keyboard buffer, so it only works while the KERNAL's interrupt is running (not after a program has done `SEI` and taken over). Use `key()` / `press()` or memory writes in that case.
- **Breakpoints in drive CPUs:** they stop the whole machine at the end of the current TED cycle. The `context` field tells which CPU hit.
- **SID pitch:** SID card frequencies depend on its clock. plus4emu's default (`c64_clock=False`) runs the SID at the TED single clock, about 886 kHz on PAL.
