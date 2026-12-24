"""End-to-end tests. Run:  python3 tests/test_plus4py.py   (or pytest)"""
import array
import os
import sys
import tempfile
import wave

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "python"))
from plus4py import Plus4  # noqa: E402

CODE_ADDR = 0x100D  # = 4109, right after the BASIC stub "10 SYS4109"


def make_prg():
    """BASIC '10 SYS4109' + code: border red, 'HI' on screen, count in $D0."""
    stub = bytes([0x0B, 0x10, 10, 0, 0x9E]) + b"4109" + bytes([0, 0, 0])
    code = bytes([
        0xA9, 0x32, 0x8D, 0x19, 0xFF,   # LDA #$32 : STA $FF19 (border)
        0xA9, 0x08, 0x8D, 0x00, 0x0C,   # LDA #8   : STA $0C00 ('H')
        0xA9, 0x09, 0x8D, 0x01, 0x0C,   # LDA #9   : STA $0C01 ('I')
        0xE6, 0xD0,                     # loop: INC $D0
        0x4C, 0x1C, 0x10,               # JMP loop
    ])
    return bytes([0x01, 0x10]) + stub + code


def make_d64(name, prg):
    """Minimal D64 image holding one PRG file (fits in one sector)."""
    assert len(prg) <= 254
    spt = [21] * 17 + [19] * 7 + [18] * 6 + [17] * 5
    img = bytearray(sum(spt) * 256)
    off = lambda t, s: (sum(spt[:t - 1]) + s) * 256
    bam = off(18, 0)
    img[bam:bam + 4] = bytes([18, 1, 0x41, 0])
    for t in range(1, 36):
        n = spt[t - 1] - (t in (1, 18))  # rough: t1s0 + dir used
        img[bam + 4 * t:bam + 4 * t + 4] = bytes([n, 0xFF, 0xFF, 0x1F])
    img[bam + 144:bam + 171] = (b"TEST".ljust(16, b"\xA0") + b"\xA0\xA0" +
                                b"01\xA02A\xA0\xA0\xA0\xA0")
    d = off(18, 1)
    img[d:d + 2] = bytes([0, 0xFF])
    img[d + 2:d + 5] = bytes([0x82, 1, 0])
    img[d + 5:d + 21] = name.encode().ljust(16, b"\xA0")
    img[d + 30:d + 32] = bytes([1, 0])
    s = off(1, 0)
    img[s:s + 2] = bytes([0, len(prg) + 1])
    img[s + 2:s + 2 + len(prg)] = prg
    return bytes(img)


def test_boot_and_screen():
    with Plus4() as e:
        e.boot()
        assert "BASIC V3.5" in e.screen_text()
        assert len(e.screenshot()) == 384 * 288 * 3


def test_exact_cycles():
    with Plus4() as e:
        e.boot()
        for n in (1, 57, 12345):
            c = e.cycles
            assert e.run(n) is None
            assert e.cycles - c == n


def test_prg_sys_breakpoint_memory(tmp):
    prg = os.path.join(tmp, "t.prg")
    open(prg, "wb").write(make_prg())
    with Plus4() as e:
        e.boot()
        e.load_prg(prg)
        assert e.read(0x1001, 2) == bytes([0x0B, 0x10])
        e.run_basic()
        assert e.run_until(CODE_ADDR, max_cycles=2_000_000)
        assert e.regs["PC"] == CODE_ADDR    # stopped before the instruction
        e.run(100)
        assert e.read(0x0C00, 2) == bytes([8, 9])
        assert e.peek(0xFF19) & 0x7F == 0x32
        # counter at $D0 keeps running; poke it and see it continue
        e.poke(0xD0, 0)
        e.run(1000)
        assert e.peek(0xD0) > 0
        assert 0x101C <= e.regs["PC"] <= 0x1020
        e.run_frames(2)
        png = os.path.join(tmp, "shot.png")
        e.save_screenshot(png)
        assert os.path.getsize(png) > 500
        # snapshot round trip
        snap = os.path.join(tmp, "s.p4s")
        e.save_state(snap)
        e.poke(0x0C00, 1)
        e.load_state(snap)
        assert e.peek(0x0C00) == 8


def test_sys_command(tmp):
    with Plus4() as e:
        e.boot()
        e.write(0x2000, bytes([0xA9, 0x05, 0x8D, 0x19, 0xFF, 0x60]))
        e.add_breakpoint(0x2005, "exec")
        e.sys(0x2000)
        hit = e.run(2_000_000)
        assert hit and hit["addr"] == 0x2005
        e.clear_breakpoints()
        assert e.wait_for_text("READY.")


def test_raster():
    with Plus4() as e:
        e.boot()
        assert e.run_until_raster(100, 200)
        hit = e.breakpoint_hit()
        assert (hit["x"], hit["y"]) == (200, 100)
        assert e.raster == (208, 100)          # stopped one cycle later
        assert e.peek(0xFF1D) == 100           # TED raster line register
        e.add_raster_breakpoint(50)
        e.run(40000)
        c = e.cycles
        e.run(40000)
        assert e.cycles - c == e.cycles_per_frame   # once per frame
        e.clear_breakpoints()


def _wav(path):
    w = wave.open(path)
    rate = w.getframerate()
    a = array.array("h", w.readframes(w.getnframes()))[rate // 5:]
    m = sum(a) / len(a)
    zc = sum(1 for i in range(1, len(a)) if a[i - 1] - m < 0 <= a[i] - m)
    return rate, max(a) - min(a), zc * rate / len(a)


def test_audio_and_sid(tmp):
    quiet, sid = os.path.join(tmp, "q.wav"), os.path.join(tmp, "sid.wav")
    with Plus4(sid=True) as e:
        e.boot()
        e.record_audio_start(quiet)
        e.run_seconds(0.5)
        assert e.record_audio_stop() == quiet
        assert _wav(quiet)[1] == 0                      # silence
        e.record_audio_start(sid, sample_rate=44100)
        e.write(0xFD40, bytes([0x00, 0x1D]))            # frequency $1D00
        e.write(0xFD45, bytes([0x00, 0xF0]))            # ADSR, sustain max
        e.write(0xFD58, 0x0F)                           # volume
        e.write(0xFD44, 0x11)                           # triangle + gate
        e.run_seconds(1.0)
        e.record_audio_stop()
    rate, amp, hz = _wav(sid)
    assert rate == 44100 and amp > 1000
    assert abs(hz - 0x1D00 * 886724 / 2 ** 24) < 3      # ~392 Hz


def test_audio_capture(tmp):
    wav = os.path.join(tmp, "a.wav")
    with Plus4(sid=True) as e:
        e.boot()
        e.capture_audio_start()
        e.write(0xFD40, bytes([0x00, 0x1D]))
        e.write(0xFD45, bytes([0x00, 0xF0]))
        e.write(0xFD58, 0x0F)
        e.write(0xFD44, 0x11)
        e.run_seconds(0.5)
        first = e.capture_audio_read()
        assert abs(len(first) - 24000) < 100 and max(first) > 500
        e.record_audio_start(wav)               # file and memory together
        e.run_seconds(0.5)
        mem = e.capture_audio_read()
        e.record_audio_stop()
        assert len(e.capture_audio_stop()) == 0
    w = wave.open(wav)
    assert array.array("h", w.readframes(w.getnframes())) == mem


def test_live_screenshot():
    with Plus4() as e:
        e.boot()
        e.run_frames(1)
        e.write(0xFF19, 0x55)                   # new border colour
        e.write(0xFF15, 0x32)                   # new background colour
        assert e.run_until_raster(150, 200)
        live, last = e.screenshot(live=True), e.screenshot()
        assert live[:3] != last[:3]             # top: new frame
        assert live[-3:] == last[-3:]           # bottom: previous frame
        prev = live
        for _ in range(3):                      # each cycle draws 8 pixels
            e.run(1)
            cur = e.screenshot(live=True)
            changed = [i for i in range(0, len(cur), 3)
                       if cur[i:i + 3] != prev[i:i + 3]]
            assert len(changed) == 8
            prev = cur


def test_d64(tmp):
    img = os.path.join(tmp, "t.d64")
    open(img, "wb").write(make_d64("HELLO", make_prg()))
    with Plus4() as e:
        e.boot()
        e.attach_disk(img)
        e.load_from_disk("HELLO")
        assert "SEARCHING FOR HELLO" in e.screen_text()
        assert "LOADING" in e.screen_text()
        e.run_basic()
        assert e.run_until(CODE_ADDR, max_cycles=2_000_000)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as d:
        for name, fn in list(globals().items()):
            if name.startswith("test_"):
                fn(*([d] if fn.__code__.co_argcount else []))
                print("ok ", name)
