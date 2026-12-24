# plus4py

*[English version](README.md)*

A [plus4emu](https://github.com/istvan-v/plus4emu) Commodore Plus/4 emulátor vezérlése Pythonból, ablak nélkül (headless).

- Python oldal: a `python/plus4py/` egyetlen tiszta Python modul, amely a `ctypes` modult használja. Nem kell hozzá fordító sem Python fejlécfájlok, és bármelyik Python 3-mal működik.
- Natív oldal: a `libplus4emu.so` (Linux) vagy `plus4emu.dll` (Windows) az eredeti `plus4lib` C API, kiegészítve egy kis bővítménnyel (`native/plus4ext.cpp`) és az emulátor magjának egy kis javításával (`patches/`). A javítás pontos ciklusléptetést ad, valamint olyan töréspontokat, amelyek az utasítás végrehajtása előtt állnak meg. A könyvtár önálló, és csak a rendszer C futtatókörnyezetétől függ.

## Telepítés

Töltsd le a rendszerednek megfelelő wheel csomagot a projekt GitHub Releases oldaláról, és telepítsd. Nem kell hozzá fordító, Docker vagy más csomag:

```sh
pip install plus4py-0.1.0-py3-none-win_amd64.whl                  # Windows 10+, 64 bites Python
pip install plus4py-0.1.0-py3-none-manylinux2014_x86_64.whl       # Linux, glibc 2.17+
```

## Fordítás

A fordítás Dockerben fut, így a gazdagépre semmit nem kell telepíteni.

Linuxról (vagy WSL2-ből):

```sh
cd plus4py
./build.sh          # -> python/plus4py/: libplus4emu.so, plus4emu.dll, roms/
                    #    dist/: a wheel csomagok Windowsra és Linuxra
./build.sh test     # fordítás, majd a linuxos wheel telepítése és tesztelése
```

Mindkét könyvtárat zig fordítja (`zig cc` / `zig c++`, a képben lévő `ziglang` pip csomagból). Az első fordítás mindkét célrendszerre lefordítja a libsndfile-t, és több percig tart; a későbbiek gyorsak.

Windowson ezután a csomag egy szokásos 64 bites Python 3-mal működik, WSL nélkül. Ellenőrzéshez futtasd ezt PowerShellben vagy cmd-ben:

```bat
cd plus4py
python tests\test_plus4py.py
```

A fordítás a plus4emu `939e652` commitját használja, és statikusan fordítja a libsndfile 1.2.2-t (csak WAV támogatással). A köztes fájlok a `plus4py-build` Docker kötetben maradnak. Tiszta fordításhoz futtasd a `docker volume rm plus4py-build` parancsot.

## Használat

A Python API teljes dokumentációja: **[docs/plus4py.hu.md](docs/plus4py.hu.md)** (angolul: [docs/plus4py.md](docs/plus4py.md)): fogalmak, teljes API-referencia, receptek és a belső működés.

```python
import sys; sys.path.insert(0, "python")
from plus4py import Plus4

emu = Plus4()                 # PAL Plus/4, 64K, 3-plus-1 ROM
emu.boot()                    # futtatás a READY. megjelenéséig

emu.load_prg("game.prg")      # vagy: emu.attach_disk("disk.d64"); emu.load_from_disk("*")
emu.run_basic()               # begépeli: RUN<return>     (emu.sys(4109) begépeli: SYS4109)

emu.run(10_000)               # pontosan 10000 ciklus, utána szünet
emu.run_frames(50)            # vagy egész képkockák / emu.run_seconds(1.5)
emu.run_until(0x100D)         # futtatás, amíg a CPU a $100D végrehajtására nem készül
emu.run_until_raster(100, 200)  # futtatás, amíg a sugár a 100. sor x=200 pontjára nem ér
print(emu.raster)             # a sugár aktuális pozíciója (x, y)

emu.read(0x0C00, 40)          # bájtok, ahogy a CPU látja őket
emu.write(0xFF19, 0x32)       # poke (emu.peek / emu.poke is van)
emu.regs; emu.set_regs(PC=0x2000)
print(emu.disassemble(0x100D, 5))
print(emu.screen_text())      # a 40x25-ös szöveges képernyő karakterláncként

emu.set_sid(model="6581")         # SID kártya a $FD40 címen (még: d400=True, c64_clock=True)
emu.record_audio_start("out.wav") # TED + SID hang -> mono 16 bites WAV (48 kHz)
emu.run_seconds(3)
emu.record_audio_stop()
emu.capture_audio_start()         # hang a memóriába, fájl helyett / mellett
emu.run_frames(50)
samples = emu.capture_audio_read()  # array('h'), mono int16; np.frombuffer(samples, np.int16)
emu.capture_audio_stop()

emu.save_screenshot("shot.png")   # 384x288-as PNG, függőségek nélkül
emu.screenshot()                  # nyers RGB bájtok (emu.screenshot_image() -> PIL)
emu.save_screenshot("mid.png", live=True)  # a rajzolás alatt álló képkocka, ciklusra pontosan
```

A teljes példa az `examples/demo.py` fájlban van, a `tests/test_plus4py.py` pedig lefedi a PRG-t, a SYS-t, a D64-et, a töréspontokat és a pillanatképeket.

### Beállítások (a `Plus4(...)` paraméterei)

| paraméter | alapérték | jelentés |
|---|---|---|
| `ram_kb` | 64 | 16, 32, 64, 256 vagy 1024 (16 + `function_rom=False` = C16) |
| `ntsc` | False | NTSC kernal, órajel és paletta |
| `function_rom` | True | a 3-plus-1 ROM betöltése |
| `cpu_multiplier` | 1 | a CPU órajelének szorzója |
| `sid` | False | SID kártya emulációja (magától is bekapcsol, amikor a SID-be írnak) |
| `sid_model` | `"8580"` | `"8580"` vagy `"6581"`; további beállítások a `set_sid()`-ben |
| `acia` | False | a 6551 ACIA emulációja |
| `iec_dir` | `.` | a gazdagép mappája az IEC-szintű meghajtóemulációhoz |
| `audio_file` | None | a felvétel azonnal indul ebbe a WAV fájlba (ugyanaz, mint a `record_audio_start`) |
| `rom_dir` | a mellékelt | másik ROM mappa |

Adathordozók és állapot: `attach_disk(path, unit=8, drive="1541"|"1551"|"1581")`, `attach_tape(path)`, `save_state` / `load_state`, `save_prg`.

Bevitel: a `type_text("LIST\n")` a billentyűzetpufferen keresztül ír be szöveget. A `key(code, pressed)` és a `press(code)` nyers billentyűeseményeket küld; a billentyűkódok a plus4emu `config/p4_keys.cfg` fájljában találhatók.

### Időzítés és töréspontok

- Egy ciklus egy TED egyszeres órajelciklus: PAL esetén kb. 886 724 másodpercenként, NTSC esetén 894 886. Ez rasztersoronként 57 ciklus, PAL képkockánként 17 784. A TED gyors módjában a CPU ütemenként 2 ciklust fut.
- Az `add_breakpoint(addr, kind)` `kind` paramétere lehet `exec`, `read`, `write`, `any` vagy `video`. Ezután a `run()` a találatot dictként adja vissza, vagy `None`-t, ha nem volt találat.
  - Az `exec` töréspont az utasítás végrehajtása előtt áll meg, a PC a töréspont címével egyezik. A `run()` újbóli hívása innen folytatja.
  - A `read` vagy `write` töréspont közvetlenül a hozzáférés után áll meg, így a CPU lehet egy utasítás közepén.
- Raszter: az `emu.raster` a sugár pozícióját adja `(x, y)` formában. Itt x 0-tól 455 képpontig fut 8-as lépésekben (egy ciklus), y pedig a TED rasztersora (PAL esetén 0–311, NTSC esetén 0–261, ugyanaz, mint a `$FF1C/$FF1D`).
  - Az `add_raster_breakpoint(y, x=0)` megáll, amikor a sugár eléri ezt a pozíciót, képkockánként egyszer. A `run_until_raster(y, x)` addig fut, amíg egyszer oda nem ér.
  - A megállás után a `raster` egy ciklussal (8 képponttal) későbbi pozíciót mutat, és a CPU lehet egy utasítás közepén. A `breakpoint_hit()` a találat pozícióját az `x` és `y` mezőben adja meg.
- Hang: a `record_audio_start(path, sample_rate=48000)` / `record_audio_stop()` a TED és a SID hangját mono 16 bites WAV fájlba írja. Hang csak az emuláció futása közben keletkezik, így a felvétel emulált időben halad, nem valós időben. Az eredeti `Plus4VM_SetAudioOutputFile` soha nem írt adatot; a javítás ezt rendbe teszi.
- Memóriába gyűjtés: a `capture_audio_start()` / `capture_audio_read()` / `capture_audio_stop()` ugyanazokat a mintákat a memóriába gyűjti fájl helyett. A `read()` az előző olvasás óta érkezett mintákat adja vissza. Futhat egy WAV-felvétel mellett is, de ilyenkor közös a mintavételi frekvenciájuk (`audio_sample_rate`).
- Képernyőkép képkocka közben: a `screenshot(live=True)` (valamint a `save_screenshot(..., live=True)` és a `screenshot_image(live=True)`) a rajzolás alatt álló képkockát adja vissza, ciklusra pontosan.
  - A sugár fölött, és az aktuális sorában tőle balra az új képkocka látszik; alatta az előző.
  - Minden `run(1)` 8 új képpontot ad hozzá, így ciklusról ciklusra követheted, ahogy a kép felépül.
  - A képernyőkép koordinátái eltérnek a raszterkoordinátáktól: a képernyőkép csak a látható területet mutatja.
- SID: `set_sid(enabled, model, d400, c64_clock, digiblaster, volume_db)`. A SID kártya regiszterei a `$FD40–$FD5F` tartományban vannak, `d400=True` esetén a `$D400` címen is.
- Egy frissen csatlakoztatott 1541-nek kb. 1 s emulált időre van szüksége az öntesztje befejezéséhez. A `load_from_disk()` ezt kivárja.
- Sebesség: kb. a valós idő 30-szorosa egy magon, képernyőképekkel együtt.

## Felépítés

```
Dockerfile, build.sh        a fordítókörnyezet képe + belépési pont a gazdagépen
pyproject.toml              csomag-metaadatok (a verziószám a python/plus4py/__init__.py-ban van)
docs/plus4py.md             a plus4py dokumentációja (magyarul: docs/plus4py.hu.md)
docker/build_lib.sh         a konténerben futó fordítási lépések (Linux + Windows, zig)
docker/build_wheel.sh       elkészíti a wheel csomagokat a dist/ mappába
patches/                    a plus4emu mag javítása
native/                     a bővítmény forrása + plus4.mk (make -f plus4.mk)
python/plus4py/             a Python csomag (a fordítás hozzáadja a .so, a .dll és a ROM fájlokat)
examples/, tests/
```

## Kiadás

1. Állítsd be a `__version__` értékét a `python/plus4py/__init__.py` fájlban.
2. Futtasd a `./build.sh test` parancsot.
3. A GitHubon hozz létre egy kiadást (release) ehhez a verzióhoz, és csatold a `dist/` mappa két fájlját. Maga a `dist/` nincs a repóban.

## Licenc

GPL v2 vagy újabb (`LICENSE`), mert a plus4py tartalmazza a plus4emu-t. A többi részt és a ROM képeket a `THIRD-PARTY.md` sorolja fel.

## Következő lépések

- Opcionális élő ablak: a `screenshot()` képkockáinak továbbítása egy kis megjelenítőnek.
