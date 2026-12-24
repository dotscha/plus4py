"""Boot, load a PRG (or D64), run it, step, inspect memory, screenshot.

    python3 examples/demo.py                 # built-in tiny test program
    python3 examples/demo.py game.prg
    python3 examples/demo.py disk.d64 [NAME]
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "python"))
from plus4py import Plus4  # noqa: E402

with Plus4(ram_kb=64, ntsc=False) as emu:
    emu.boot()
    arg = sys.argv[1] if len(sys.argv) > 1 else None
    if arg and arg.lower().endswith((".d64", ".d81")):
        emu.attach_disk(arg)
        emu.load_from_disk(sys.argv[2] if len(sys.argv) > 2 else "*")
    elif arg:
        emu.load_prg(arg)
    else:   # 10 SYS4109 : INC $FF19 / JMP loop  (flashing border)
        emu.write(0x1001, bytes([0x0B, 0x10, 10, 0, 0x9E]) + b"4109" +
                  bytes([0, 0, 0, 0xEE, 0x19, 0xFF, 0x4C, 0x0D, 0x10]))
        emu.write(0x2D, bytes([0x0D, 0x10]))    # end of BASIC program
    emu.run_basic()                              # or: emu.sys(4109)
    emu.run_seconds(2)

    print("cycles run:", emu.cycles, " frames:", emu.frames)
    emu.run(1000)                                # exactly 1000 cycles
    print("registers:", emu.regs)
    print(emu.disassemble(emu.regs["PC"], 4))
    print("zero page:", emu.read(0x00, 16).hex(" "))
    print(emu.screen_text())
    emu.save_screenshot("screenshot.png")
    print("saved screenshot.png")
