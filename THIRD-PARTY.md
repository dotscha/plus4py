# Third-party parts of plus4py

plus4py is licensed under the GNU GPL, version 2 or later (see `LICENSE`), because it contains plus4emu.

The compiled library (`libplus4emu.so` / `plus4emu.dll`) contains:

| part | license | source |
|---|---|---|
| plus4emu by Istvan Varga, with our patch (`patches/`) and extension (`native/`) | GPL v2 or later | https://github.com/istvan-v/plus4emu, commit 939e65233b227a47e5523eca149de8247176e28f |
| reSID by Dag Lem (part of plus4emu) | GPL v2 or later | same |
| dotconf (part of plus4emu) | see `licenses/dotconf.txt` | same |
| libsndfile 1.2.2 | LGPL v2.1 or later | https://github.com/libsndfile/libsndfile |
| libc++, libc++abi, libunwind | Apache 2.0 with LLVM exception | https://llvm.org (shipped with zig) |
| mingw-w64 runtime (Windows only) | see `licenses/mingw-w64.txt` | https://www.mingw-w64.org (shipped with zig) |

`docker/build_lib.sh` fetches these sources and builds the library from them.

The files in `roms/` are the original Commodore Plus/4 and disk drive ROM images, copied from the plus4emu repository. They are not covered by the GPL; their copyright belongs to their owners.
