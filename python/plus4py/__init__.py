"""plus4py - drive the plus4emu Commodore Plus/4 emulator from Python.

    from plus4py import Plus4
    emu = Plus4()                      # PAL Plus/4, 64K, 1541 drive
    emu.boot()                         # run until READY.
    emu.load_prg("game.prg")
    emu.run_basic()                    # types RUN<return>
    emu.run_frames(50)
    emu.save_screenshot("shot.png")
"""

import array
import ctypes as C
import os
import struct
import sys
import zlib

__all__ = ["Plus4", "Plus4Error"]
__version__ = "0.1.0"

_HERE = os.path.dirname(os.path.abspath(__file__))
_LIBNAME = "plus4emu.dll" if sys.platform == "win32" else "libplus4emu.so"

PAL_CLOCK = 17734475            # TED input clock (Hz)
NTSC_CLOCK = 14318180
CYCLES_PER_LINE = 57            # single clock cycles per raster line
BP_TYPES = {"any": 0, "read": 1, "write": 2, "video": 4, "exec": 6}
DRIVE_TYPES = {"1541": 0, "1551": 1, "1581": 0}


class Plus4Error(RuntimeError):
    pass


class CPURegisters(C.Structure):
    _fields_ = [("PC", C.c_uint16), ("SR", C.c_uint8), ("AC", C.c_uint8),
                ("XR", C.c_uint8), ("YR", C.c_uint8), ("SP", C.c_uint8)]


def _load_lib(path=None):
    lib = C.CDLL(path or os.path.join(_HERE, _LIBNAME))
    P, I, U8, U16, U32, U64, S = (C.c_void_p, C.c_int, C.c_uint8, C.c_uint16,
                                  C.c_uint32, C.c_uint64, C.c_char_p)
    sigs = {
        # extension
        "Plus4X_Create": (P,), "Plus4X_Destroy": (None, P),
        "Plus4X_GetVM": (P, P), "Plus4X_GetVideoDecoder": (P, P),
        "Plus4X_RunCycles": (C.c_int64, P, U64),
        "Plus4X_GetCycleCounter": (U64, P), "Plus4X_GetFrameCount": (U64, P),
        "Plus4X_GetBreakPoint": (I, P, C.POINTER(I)),
        "Plus4X_GetScreen": (None, P, C.c_char_p, I),
        "Plus4X_SetAudioCapture": (None, P, I),
        "Plus4X_ReadAudio": (C.c_size_t, P, C.c_void_p, C.c_size_t),
        # upstream plus4lib API
        "Plus4VM_GetLastErrorMessage": (S, P),
        "Plus4VM_Reset": (None, P, I),
        "Plus4VM_SetRAMConfiguration": (I, P, C.c_size_t, U64),
        "Plus4VM_LoadROM": (I, P, U8, S, C.c_size_t),
        "Plus4VM_SetEnableAudioOutput": (None, P, I),
        "Plus4VM_SetAudioOutputFile": (I, P, S),
        "Plus4VM_SetAudioSampleRate": (I, P, C.c_float),
        "Plus4VM_SetAudioOutputQuality": (I, P, I),
        "Plus4VM_SetEnableDisplay": (None, P, I),
        "Plus4VM_SetCPUFrequency": (None, P, C.c_size_t),
        "Plus4VM_SetVideoClockFrequency": (None, P, C.c_size_t),
        "Plus4VM_SetEnableACIAEmulation": (None, P, I),
        "Plus4VM_SetSIDConfiguration": (None, P, I, I, I),
        "Plus4VM_SetEnableSIDEmulation": (None, P, I),
        "Plus4VM_KeyboardEvent": (I, P, I, I),
        "Plus4VM_CopyText": (C.c_long, P, C.c_char_p, C.c_size_t, I, I),
        "Plus4VM_PasteText": (I, P, S, I, I),
        "Plus4VM_SetDiskImageFile": (I, P, I, S, I),
        "Plus4VM_SetWorkingDirectory": (I, P, S),
        "Plus4VM_SetIECDriveReadOnlyMode": (None, P, I),
        "Plus4VM_SetTapeFileName": (I, P, S),
        "Plus4VM_TapePlay": (I, P), "Plus4VM_TapeStop": (I, P),
        "Plus4VM_SetDebugContext": (None, P, I),
        "Plus4VM_AddBreakPoint": (I, P, I, U16, I),
        "Plus4VM_ClearBreakPoints": (None, P),
        "Plus4VM_ReadMemory": (U8, P, U32, I),
        "Plus4VM_WriteMemory": (None, P, U32, U8, I),
        "Plus4VM_GetCPURegisters": (None, P, C.POINTER(CPURegisters)),
        "Plus4VM_SetCPURegisters": (None, P, C.POINTER(CPURegisters)),
        "Plus4VM_DisassembleInstruction": (U32, P, C.c_char_p, U32, I,
                                           C.c_int32),
        "Plus4VM_GetVideoPosition": (None, P, C.POINTER(I), C.POINTER(I)),
        "Plus4VM_SaveState": (I, P, S), "Plus4VM_LoadState": (I, P, S),
        "Plus4VM_SaveProgram": (I, P, S), "Plus4VM_LoadProgram": (I, P, S),
        "Plus4VideoDecoder_SetNTSCMode": (None, P, I),
        "Plus4VideoDecoder_UpdatePalette": (None, P, I, I, I, I),
    }
    for name, (res, *args) in sigs.items():
        f = getattr(lib, name)
        f.restype, f.argtypes = res, args
    return lib


def _path(p):
    return os.fsencode(os.path.abspath(p)) if p else b""


class Plus4:
    """One emulated Commodore Plus/4 (or C16 with ram_kb=16)."""

    WIDTH, HEIGHT = 384, 288

    def __init__(self, ram_kb=64, ntsc=False, function_rom=True,
                 cpu_multiplier=1, sid=False, sid_model="8580", acia=False,
                 rom_dir=None,
                 iec_dir=None, audio_file=None, lib_path=None):
        self._lib = L = _load_lib(lib_path)
        self._x = L.Plus4X_Create()
        if not self._x:
            raise Plus4Error("cannot create emulator")
        self._vm = L.Plus4X_GetVM(self._x)
        self.ntsc = ntsc
        rom_dir = rom_dir or os.path.join(_HERE, "roms")
        rom = lambda name: os.fsencode(os.path.join(rom_dir, name))

        self._check(L.Plus4VM_SetRAMConfiguration(self._vm, ram_kb,
                                                  0x99999999))
        roms = [(0x00, "p4_basic.rom", 0),
                (0x01, "p4_ntsc.rom" if ntsc else "p4kernal.rom", 0),
                (0x10, "dos1541.rom", 0), (0x20, "dos1551.rom", 0),
                (0x30, "dos1581.rom", 0), (0x31, "dos1581.rom", 16384)]
        if function_rom:
            roms += [(0x02, "3plus1.rom", 0), (0x03, "3plus1.rom", 16384)]
        for seg, name, offs in roms:
            self._check(L.Plus4VM_LoadROM(self._vm, seg, rom(name), offs))

        L.Plus4VM_SetVideoClockFrequency(self._vm,
                                         NTSC_CLOCK if ntsc else PAL_CLOCK)
        L.Plus4VM_SetCPUFrequency(self._vm, cpu_multiplier)
        L.Plus4VM_SetEnableACIAEmulation(self._vm, int(acia))
        self.set_sid(sid, model=sid_model)
        vd = L.Plus4X_GetVideoDecoder(self._x)
        L.Plus4VideoDecoder_SetNTSCMode(vd, int(ntsc))
        L.Plus4VideoDecoder_UpdatePalette(vd, 0, 16, 8, 0)
        L.Plus4VM_SetEnableAudioOutput(self._vm, 0)
        self._audio_file = None
        self._capturing = False
        self.audio_sample_rate = None
        if audio_file:
            self.record_audio_start(audio_file)
        self._check(L.Plus4VM_SetWorkingDirectory(self._vm,
                                                  _path(iec_dir or ".")))
        self._drive_ready = 0
        self.reset(cold=True)

    # ---------------------------------------------------------------- basics

    def close(self):
        if self._x:
            self.record_audio_stop()
            self.capture_audio_stop()
            self._lib.Plus4X_Destroy(self._x)
            self._x = self._vm = None

    __del__ = close

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()

    def _check(self, err):
        if err != 0:
            msg = self._lib.Plus4VM_GetLastErrorMessage(self._vm)
            raise Plus4Error(msg.decode(errors="replace") if msg
                             else "plus4emu error %d" % err)

    def reset(self, cold=False):
        self._lib.Plus4VM_Reset(self._vm, int(cold))

    @property
    def cycles_per_second(self):
        return NTSC_CLOCK / 16 if self.ntsc else PAL_CLOCK / 20

    @property
    def cycles_per_frame(self):
        return CYCLES_PER_LINE * (262 if self.ntsc else 312)

    # ------------------------------------------------------------- execution

    @property
    def cycles(self):
        """Total TED single clock cycles (~886 kHz) run so far."""
        return self._lib.Plus4X_GetCycleCounter(self._x)

    @property
    def frames(self):
        """Number of complete video frames output so far."""
        return self._lib.Plus4X_GetFrameCount(self._x)

    def run(self, cycles):
        """Run exactly 'cycles' single clock cycles, or until a breakpoint.
        Returns the breakpoint hit as a dict, or None."""
        if self._lib.Plus4X_RunCycles(self._x, int(cycles)) < 0:
            self._check(-1)
        return self.breakpoint_hit()

    def run_seconds(self, seconds):
        return self.run(int(seconds * self.cycles_per_second))

    def run_frames(self, n=1):
        """Run until 'n' more frames have been completed (or a breakpoint)."""
        target = self.frames + n
        while self.frames < target:
            left = (target - self.frames) * self.cycles_per_frame
            hit = self.run(max(CYCLES_PER_LINE, left - self.cycles_per_frame))
            if hit:
                return hit
        return None

    def run_until(self, pc, max_cycles=10_000_000):
        """Run until the CPU executes the instruction at 'pc'.
        Returns True if reached, False on timeout."""
        self.add_breakpoint(pc, "exec")
        try:
            hit = self.run(max_cycles)
        finally:
            self.remove_breakpoint(pc, "exec")
        return bool(hit and hit["addr"] == pc)

    # ----------------------------------------------------------- breakpoints

    def add_breakpoint(self, addr, kind="exec", priority=3):
        """kind: 'exec', 'read', 'write', 'any' or 'video'."""
        self._check(self._lib.Plus4VM_AddBreakPoint(
            self._vm, BP_TYPES[kind], addr, priority))

    def remove_breakpoint(self, addr, kind="exec"):
        self._check(self._lib.Plus4VM_AddBreakPoint(
            self._vm, BP_TYPES[kind], addr, -1))

    def _raster_addr(self, y, x):
        lines = 262 if self.ntsc else 312
        if not (0 <= y < lines and 0 <= x < 456):
            raise ValueError("raster position out of range: (%d, %d)" % (x, y))
        return (y << 7) | ((x & ~7) >> 2)

    def add_raster_breakpoint(self, y, x=0):
        """Stop when the raster beam reaches line 'y' (0-311 PAL, 0-261 NTSC),
        horizontal position 'x' (0-455, rounded down to 8 pixels = 1 cycle).
        Triggers once per frame."""
        self.add_breakpoint(self._raster_addr(y, x), "video")

    def remove_raster_breakpoint(self, y, x=0):
        self.remove_breakpoint(self._raster_addr(y, x), "video")

    def run_until_raster(self, y, x=0, max_cycles=1_000_000):
        """Run until the beam reaches (x, y). Returns True if reached.
        Afterwards 'raster' reads one cycle (8 pixels) later, and the CPU may
        be in the middle of an instruction."""
        self.add_raster_breakpoint(y, x)
        try:
            hit = self.run(max_cycles)
        finally:
            self.remove_raster_breakpoint(y, x)
        return bool(hit and hit["type"] == "video")

    def clear_breakpoints(self):
        self._lib.Plus4VM_ClearBreakPoints(self._vm)

    def breakpoint_hit(self):
        out = (C.c_int * 4)()
        if not self._lib.Plus4X_GetBreakPoint(self._x, out):
            return None
        kinds = {0: "exec", 1: "read", 2: "write", 3: "step", 4: "video"}
        hit = {"context": out[0], "type": kinds.get(out[1], out[1]),
               "addr": out[2], "value": out[3]}
        if hit["type"] == "video":      # addr = y * 128 + x / 4
            hit["x"], hit["y"] = (out[2] & 0x7F) << 2, out[2] >> 7
        return hit

    # -------------------------------------------------------------- keyboard

    def type_text(self, text):
        """Paste text into the keyboard buffer ('\\n' = RETURN).
        Needs some emulation time to be processed."""
        self._check(self._lib.Plus4VM_PasteText(self._vm, text.encode(),
                                                -1, -1))

    def key(self, code, pressed):
        """Raw key event; codes are listed in plus4emu config/p4_keys.cfg."""
        self._check(self._lib.Plus4VM_KeyboardEvent(self._vm, code,
                                                    int(pressed)))

    def press(self, code, frames=3):
        self.key(code, True)
        self.run_frames(frames)
        self.key(code, False)
        self.run_frames(frames)

    def screen_text(self):
        """Text on the 40x25 screen, as lines separated by '\\n'."""
        buf = C.create_string_buffer(4096)
        n = self._lib.Plus4VM_CopyText(self._vm, buf, len(buf), 0, -2)
        if n < 0:
            self._check(n)
        return buf.value.decode(errors="replace")

    def wait_for_text(self, text, timeout=10.0):
        """Run frame by frame until 'text' appears on screen."""
        for _ in range(int(timeout * 50) + 1):
            if text in self.screen_text():
                return True
            self.run_frames(1)
        return False

    def boot(self, timeout=10.0):
        """Run until the BASIC READY. prompt is shown."""
        if not self.wait_for_text("READY.", timeout):
            raise Plus4Error("machine did not boot")

    def run_basic(self):
        self.type_text("RUN\n")

    def sys(self, addr):
        self.type_text("SYS%d\n" % addr)

    # ------------------------------------------------------------ files/media

    def load_prg(self, path):
        """Load a PRG/P00 file directly into memory (like LOAD ...,1)."""
        self._check(self._lib.Plus4VM_LoadProgram(self._vm, _path(path)))

    def save_prg(self, path):
        self._check(self._lib.Plus4VM_SaveProgram(self._vm, _path(path)))

    def attach_disk(self, path, unit=8, drive="1541"):
        """Attach a D64/D81 image to unit 8-11 (None detaches)."""
        self._check(self._lib.Plus4VM_SetDiskImageFile(
            self._vm, unit - 8, _path(path), DRIVE_TYPES[drive]))
        # a freshly powered drive needs ~1 s for its self test
        self._drive_ready = self.cycles + int(1.5 * self.cycles_per_second)

    def load_from_disk(self, name="*", unit=8, timeout=60.0):
        """Type LOAD"name",unit and wait for READY."""
        if self.cycles < self._drive_ready:
            self.run(self._drive_ready - self.cycles)
        self.type_text('LOAD"%s",%d\n' % (name, unit))
        self.run_frames(10)
        start = self.frames
        while self.frames - start < timeout * 50:
            lines = self.screen_text().rstrip().split("\n")
            if lines and lines[-1].strip() == "READY.":
                return
            self.run_frames(5)
        raise Plus4Error("load timed out")

    def attach_tape(self, path, play=True):
        self._check(self._lib.Plus4VM_SetTapeFileName(self._vm, _path(path)))
        if play:
            self._check(self._lib.Plus4VM_TapePlay(self._vm))

    def save_state(self, path):
        self._check(self._lib.Plus4VM_SaveState(self._vm, _path(path)))

    def load_state(self, path):
        self._check(self._lib.Plus4VM_LoadState(self._vm, _path(path)))

    # ----------------------------------------------------------------- memory

    def read(self, addr, n=1, cpu=True):
        """Read n bytes as the CPU sees them (cpu=False: 22-bit physical
        address, see plus4emu README)."""
        rd = self._lib.Plus4VM_ReadMemory
        mask = 0xFFFF if cpu else 0x3FFFFF
        return bytes(rd(self._vm, (addr + i) & mask, int(cpu))
                     for i in range(n))

    def write(self, addr, data, cpu=True):
        if isinstance(data, int):
            data = bytes([data])
        wr = self._lib.Plus4VM_WriteMemory
        mask = 0xFFFF if cpu else 0x3FFFFF
        for i, b in enumerate(data):
            wr(self._vm, (addr + i) & mask, b, int(cpu))

    def peek(self, addr):
        return self.read(addr)[0]

    def poke(self, addr, value):
        self.write(addr, value & 0xFF)

    @property
    def regs(self):
        r = CPURegisters()
        self._lib.Plus4VM_GetCPURegisters(self._vm, C.byref(r))
        return {k: getattr(r, k) for k, _ in CPURegisters._fields_}

    def set_regs(self, **kw):
        """e.g. set_regs(PC=0x1001, AC=0). Unspecified registers are kept."""
        r = CPURegisters(**{**self.regs, **kw})
        self._lib.Plus4VM_SetCPURegisters(self._vm, C.byref(r))

    def disassemble(self, addr, count=10):
        buf = C.create_string_buffer(64)
        lines = []
        for _ in range(count):
            addr = self._lib.Plus4VM_DisassembleInstruction(
                self._vm, buf, addr, 1, 0) & 0xFFFF
            lines.append(buf.value.decode().strip())
        return "\n".join(lines)

    @property
    def raster(self):
        """Current raster beam position (x, y): x = 0-455 pixels in steps of
        8 (one cycle), y = TED raster line 0-311 (PAL) / 0-261 (NTSC)."""
        x, y = C.c_int(), C.c_int()
        self._lib.Plus4VM_GetVideoPosition(self._vm, C.byref(x), C.byref(y))
        return x.value, y.value

    # -------------------------------------------------------------- sound/SID

    def set_sid(self, enabled=True, model="8580", d400=False,
                c64_clock=False, digiblaster=False, volume_db=0):
        """Configure the SID card emulation (registers at $FD40-$FD5F).
        model: "8580" or "6581"; d400: also map the SID at $D400 (C64
        style); c64_clock: run the SID at the C64 clock; volume_db: -8..+2.
        The SID is also enabled automatically when a program writes to it."""
        flags = ((1 if model == "6581" else 0) | (2 if d400 else 0) |
                 (4 if c64_clock else 0))
        self._lib.Plus4VM_SetSIDConfiguration(self._vm, flags,
                                              int(digiblaster), volume_db)
        self._lib.Plus4VM_SetEnableSIDEmulation(self._vm, int(enabled))

    def _audio_on(self, sample_rate, high_quality):
        if self._audio_file or self._capturing:
            if sample_rate != self.audio_sample_rate:
                raise Plus4Error("audio is already running at %d Hz"
                                 % self.audio_sample_rate)
            return
        L = self._lib
        self._check(L.Plus4VM_SetAudioSampleRate(self._vm, sample_rate))
        self._check(L.Plus4VM_SetAudioOutputQuality(self._vm,
                                                    int(high_quality)))
        self.audio_sample_rate = sample_rate
        L.Plus4VM_SetEnableAudioOutput(self._vm, 1)

    def _audio_off(self):
        if not (self._audio_file or self._capturing):
            self._lib.Plus4VM_SetEnableAudioOutput(self._vm, 0)

    def record_audio_start(self, path, sample_rate=48000, high_quality=True):
        """Start writing the sound output (TED + SID, mono 16-bit) to a WAV
        file. Sound is produced only while the emulation runs."""
        self.record_audio_stop()
        self._audio_on(sample_rate, high_quality)
        self._check(self._lib.Plus4VM_SetAudioOutputFile(self._vm,
                                                         _path(path)))
        self._audio_file = path

    def record_audio_stop(self):
        """Stop recording and close the WAV file. Returns its path."""
        path, self._audio_file = self._audio_file, None
        if path:
            self._check(self._lib.Plus4VM_SetAudioOutputFile(self._vm, b""))
            self._audio_off()
        return path

    def capture_audio_start(self, sample_rate=48000, high_quality=True):
        """Start collecting the sound output in memory; fetch the samples
        with capture_audio_read(). Can run together with record_audio_*
        (then both use the same sample rate)."""
        self._audio_on(sample_rate, high_quality)
        self._lib.Plus4X_SetAudioCapture(self._x, 1)
        self._capturing = True

    def capture_audio_read(self):
        """Return the samples captured since the last read (and remove them
        from the buffer) as array('h'): mono, signed 16-bit, at
        audio_sample_rate. numpy: np.frombuffer(samples, np.int16)."""
        n = self._lib.Plus4X_ReadAudio(self._x, None, 0)
        out = array.array("h", bytes(2 * n))
        if n:
            addr, _ = out.buffer_info()
            self._lib.Plus4X_ReadAudio(self._x, addr, n)
        return out

    def capture_audio_stop(self):
        """Stop capturing; returns the samples not read yet."""
        if not self._capturing:
            return array.array("h")
        self._lib.Plus4X_SetAudioCapture(self._x, 0)
        self._capturing = False
        self._audio_off()
        return self.capture_audio_read()

    @property
    def recording_audio(self):
        return self._audio_file is not None

    # ----------------------------------------------------------------- screen

    def screenshot(self, live=False):
        """Return the screen as 384x288 packed RGB bytes.
        live=False: the last complete frame.
        live=True: the frame being drawn right now, exact to the cycle: what
        the beam has drawn so far (including the current line), and the
        previous frame below it."""
        buf = C.create_string_buffer(self.WIDTH * self.HEIGHT * 3)
        self._lib.Plus4X_GetScreen(self._x, buf, int(live))
        return buf.raw

    def screenshot_image(self, live=False):
        """Screen as a PIL.Image (requires Pillow)."""
        from PIL import Image
        return Image.frombytes("RGB", (self.WIDTH, self.HEIGHT),
                               self.screenshot(live))

    def save_screenshot(self, path, live=False):
        """Write the screen to a PNG file (no dependencies)."""
        rgb, w = self.screenshot(live), self.WIDTH * 3
        raw = b"".join(b"\0" + rgb[y * w:(y + 1) * w]
                       for y in range(self.HEIGHT))
        chunk = lambda t, d: (struct.pack(">I", len(d)) + t + d +
                              struct.pack(">I", zlib.crc32(t + d)))
        with open(path, "wb") as f:
            f.write(b"\x89PNG\r\n\x1a\n" +
                    chunk(b"IHDR", struct.pack(">IIBBBBB", self.WIDTH,
                                               self.HEIGHT, 8, 2, 0, 0, 0)) +
                    chunk(b"IDAT", zlib.compress(raw, 6)) +
                    chunk(b"IEND", b""))
