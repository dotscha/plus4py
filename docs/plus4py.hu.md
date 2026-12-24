# plus4py

*[English version](plus4py.md)*

A `plus4py` Pythonból vezérli a [plus4emu](https://github.com/istvan-v/plus4emu) Commodore Plus/4 emulátort. Ablak nélkül (headless) fut, és órajelciklusra pontos. Segítségével:

- beállíthatod a gépet (Plus/4 vagy C16, PAL vagy NTSC, RAM mérete, SID kártya);
- betölthetsz PRG fájlokat, lemezképeket és kazettákat, és begépelheted a `RUN` vagy `SYS` parancsot;
- futtathatsz pontosan megadott számú ciklust, képkockát vagy másodpercet, vagy egy töréspontig;
- olvashatod és írhatod a memóriát és a CPU regisztereit, és visszafejtheted (disassemble) a kódot;
- készíthetsz képernyőképet, akár a még rajzolás alatt álló képkockáról is;
- rögzítheted a TED és a SID hangkimenetét WAV fájlba vagy a memóriába.

```python
from plus4py import Plus4

with Plus4() as emu:              # PAL Plus/4, 64 KB, 3-plus-1 ROM
    emu.boot()                    # futtatás a READY. megjelenéséig
    emu.load_prg("game.prg")
    emu.run_basic()               # begépeli: RUN<return>
    emu.run_seconds(2)
    print(emu.screen_text())
    emu.save_screenshot("game.png")
```

---

## Tartalom

1. [Fordítás és telepítés](#1-fordítás-és-telepítés)
2. [Fogalmak](#2-fogalmak)
3. [API-referencia](#3-api-referencia)
   - [Az emulátor létrehozása](#31-az-emulátor-létrehozása)
   - [Futtatás](#32-futtatás)
   - [Töréspontok](#33-töréspontok)
   - [Raszterpozíció és raszter-töréspontok](#34-raszterpozíció-és-raszter-töréspontok)
   - [Billentyűzet és képernyőszöveg](#35-billentyűzet-és-képernyőszöveg)
   - [Programok, lemezek, kazetták, pillanatképek](#36-programok-lemezek-kazetták-pillanatképek)
   - [Memória és CPU](#37-memória-és-cpu)
   - [Képernyőkép](#38-képernyőkép)
   - [Hang és SID](#39-hang-és-sid)
   - [Hibák](#310-hibák)
4. [Receptek](#4-receptek)
5. [Hogyan működik](#5-hogyan-működik)
6. [Korlátok és megjegyzések](#6-korlátok-és-megjegyzések)

---

## 1. Fordítás és telepítés

Telepítsd a rendszerednek megfelelő wheel csomagot:

```sh
pip install plus4py-0.1.0-py3-none-win_amd64.whl                  # Windows 10+, 64 bites Python
pip install plus4py-0.1.0-py3-none-manylinux2014_x86_64.whl       # Linux, glibc 2.17+
```

Mindent tartalmaz, a ROM-okat is. A `screenshot_image()` ezen felül a Pillow csomagot is igényli (`pip install Pillow`). A szakasz további része csak a saját fordításhoz kell.

A `plus4py` két részből áll:

- A `plus4py/__init__.py` tiszta Python, és a `ctypes` modult használja. Nem kell hozzá fordító sem Python fejlécfájlok, és bármelyik Python 3-mal működik.
- A `plus4py/libplus4emu.so` (Linux) vagy `plus4py/plus4emu.dll` (Windows) maga az emulátor: a plus4emu `plus4lib` könyvtára egy kis javítással (patch) és bővítménnyel. Mellette van a `roms/` mappa. A linuxos könyvtárhoz glibc 2.17 vagy újabb kell (musl nem, tehát Alpine sem); a DLL-hez 64 bites Windows 10 vagy újabb és 64 bites Python.

A fordítás Dockerrel történik, így a gazdagépre semmit nem kell telepíteni. WSL2-ből vagy bármely Dockert futtató Linux gépről indítsd:

```sh
./build.sh          # lefordítja a libplus4emu.so és plus4emu.dll fájlt a python/plus4py/ mappába,
                    # bemásolja a ROM-okat, és elkészíti a wheel csomagokat a dist/ mappába
./build.sh test     # fordítás, majd a linuxos wheel telepítése és a tesztek futtatása rajta
```

A fordítás a plus4emu `939e652` commitját használja, alkalmazza a `patches/plus4emu-runcycles.patch` javítást, és statikusan fordítja a libsndfile 1.2.2-t (csak WAV támogatással). Mindkét könyvtárat zig fordítja, így a windowsos DLL ugyanabban a linuxos konténerben készül keresztfordítással. A köztes fájlok a `plus4py-build` Docker kötetben maradnak.

Ha telepítés nélkül szeretnéd használni a csomagot, tedd a `python/` mappát a modulok keresési útvonalára:

```python
import sys; sys.path.insert(0, "/path/to/plus4py/python")
from plus4py import Plus4
```

A csomag mindig a futtató rendszernek megfelelő könyvtárat választja, így ugyanaz a `python/` mappa mindkét rendszeren működik. A DLL teszteléséhez futtasd a `python tests\test_plus4py.py` parancsot a Windows saját Pythonjával (nem WSL-ben).

---

## 2. Fogalmak

### Ciklusok

Minden időzítés **TED egyszeres órajelciklusban** számolódik: ez az az órajel, amellyel a TED a raszterciklusokat számolja.

| | PAL | NTSC |
|---|---|---|
| ciklus másodpercenként (`cycles_per_second`) | 886 723,75 | 894 886,25 |
| ciklus rasztersoronként | 57 | 57 |
| rasztersor képkockánként | 312 | 262 |
| ciklus képkockánként (`cycles_per_frame`) | 17 784 | 14 934 |

A CPU TED-ciklusonként 1 vagy 2 saját ciklust kap. A TED kapcsolja egyszeres órajel (amíg a megjelenítendő adatokat olvassa) és kétszeres órajel (a kereten) között. Az `emu.cycles` az emulátor létrehozása óta eltelt TED-ciklusokat számolja.

### Képkockák

Az `emu.frames` a teljes videó-képkockákat számolja, PAL esetén nagyjából másodpercenként 50-et. A `run_frames(n)` addig fut, amíg további `n` képkocka el nem készül.

### Koordináták

Két különböző koordináta-rendszer van:

- A **raszterpozíció** (`emu.raster`) azt mutatja, hol tart a TED elektronsugara:
  - x értéke 0–455 képpont, és 8-as lépésekben (ciklusonként) változik;
  - y a TED rasztersora: PAL esetén 0–311, NTSC esetén 0–261. Ez ugyanaz az érték, mint a `$FF1C/$FF1D`.
- A **képernyőkép képpontjai** (`emu.screenshot()`) a látható kép 384×288-as képét adják, a kerettel együtt. Az alapértelmezett 40×25-ös szöveges módban a 320×200-as szövegterület az **x 32–351, y 41–240** tartományban van.

### Memóriacímek

- A **CPU-címek** (`cpu=True`, ez az alapértelmezés) 16 bites címek, ahogy a CPU éppen látja őket: a lapozástól függően ROM vagy RAM, az I/O pedig a `$FD00–$FF3F` tartományban.
- A **fizikai címek** (`cpu=False`) 22 bitesek: `segment << 14 | offset`.
  - Az `a` RAM-bájt (64 KB-os gépen) a **`0x3F0000 + a`** címen van. Ezzel olvasható a ROM alatt rejtőző RAM is.
  - ROM szegmensek: 0 a BASIC, 1 a KERNAL, 2–3 a 3-plus-1, 4–7 a cartridge-ok. A KERNAL például a `0x004000` címen kezdődik.

---

## 3. API-referencia

### 3.1 Az emulátor létrehozása

```python
Plus4(ram_kb=64, ntsc=False, function_rom=True, cpu_multiplier=1,
      sid=False, sid_model="8580", acia=False, rom_dir=None,
      iec_dir=None, audio_file=None, lib_path=None)
```

| paraméter | alapérték | jelentés |
|---|---|---|
| `ram_kb` | `64` | RAM mérete: 16, 32, 64, 256 vagy 1024 KB. C16-hoz használd ezt: `ram_kb=16, function_rom=False`. |
| `ntsc` | `False` | NTSC KERNAL, NTSC órajel és NTSC paletta. |
| `function_rom` | `True` | A 3-plus-1 ROM betöltése. |
| `cpu_multiplier` | `1` | A CPU órajelének szorzója. |
| `sid` | `False` | A SID kártya emulációjának bekapcsolása. A SID magától is bekapcsol, amikor egy program ír rá. |
| `sid_model` | `"8580"` | `"8580"` vagy `"6581"`. További beállítások a `set_sid()`-ben. |
| `acia` | `False` | A 6551 ACIA emulálása. |
| `rom_dir` | a mellékelt `roms/` | A mappa, amely a `p4_basic.rom`, `p4kernal.rom`, `p4_ntsc.rom`, `3plus1.rom`, `dos1541.rom`, `dos1551.rom` és `dos1581.rom` fájlokat tartalmazza. |
| `iec_dir` | `"."` | A gazdagép mappája, amelyhez az IEC-szintű meghajtó hozzáférést ad (lásd `attach_disk`). |
| `audio_file` | `None` | A hang rögzítése azonnal elindul ebbe a WAV fájlba. |
| `lib_path` | a mellékelt | A `libplus4emu.so` vagy `plus4emu.dll` elérési útja. |

Az új gépen hidegindítás (cold reset) történt, és futtatásra kész. A BASIC prompt eléréséhez hívd meg a `boot()` metódust.

| tag | |
|---|---|
| `close()` | Felszabadítja az emulátort, és lezárja a nyitott WAV-felvételt. A `with Plus4() as emu:` és a szemétgyűjtés is meghívja. |
| `reset(cold=False)` | Újraindítja a gépet. A `cold=True` a TED regisztereit és a memórialapozást is alaphelyzetbe állítja. |
| `WIDTH`, `HEIGHT` | 384, 288: a képernyőkép mérete. |
| `ntsc` | Igaz, ha a gép NTSC. |
| `cycles_per_second`, `cycles_per_frame` | Lásd [Ciklusok](#ciklusok). |

Egy folyamatban több `Plus4` objektum is futhat; mindegyik külön gép. Egy objektumot nem szabad egyszerre több szálból használni.

### 3.2 Futtatás

| metódus / tulajdonság | visszatérési érték | leírás |
|---|---|---|
| `run(cycles)` | találat vagy `None` | **Pontosan** `cycles` TED-ciklust futtat, vagy amíg egy töréspont nem aktiválódik. A töréspont-találatot adja vissza (lásd `breakpoint_hit()`), vagy `None`-t. |
| `run_seconds(seconds)` | találat vagy `None` | `run(seconds × cycles_per_second)`. |
| `run_frames(n=1)` | találat vagy `None` | Addig fut, amíg további `n` képkocka el nem készül, vagy amíg egy töréspont nem aktiválódik. |
| `run_until(pc, max_cycles=10_000_000)` | `bool` | Addig fut, amíg a CPU a `pc` címen lévő utasítás végrehajtására nem készül. Időtúllépéskor `False`. |
| `boot(timeout=10.0)` | — | Addig fut, amíg a `READY.` meg nem jelenik a képernyőn (kb. 0,2 s). Időtúllépéskor `Plus4Error` kivételt dob. |
| `wait_for_text(text, timeout=10.0)` | `bool` | Képkockánként fut, amíg a `text` meg nem jelenik a `screen_text()` eredményében. |
| `cycles` | `int` | Az eddig lefutott TED-ciklusok száma. |
| `frames` | `int` | Az eddig kiadott teljes képkockák száma. |

```python
c = emu.cycles
emu.run(1000)
assert emu.cycles - c == 1000     # mindig pontos, hacsak egy töréspont meg nem állította
```

Az emuláció csak ezeken a hívásokon belül fut. A hívások között a gép áll, így bármit megvizsgálhatsz és megváltoztathatsz.

### 3.3 Töréspontok

| metódus | leírás |
|---|---|
| `add_breakpoint(addr, kind="exec", priority=3)` | A `kind` lehet `"exec"` (utasításkód beolvasása), `"read"`, `"write"`, `"any"` vagy `"video"` (lásd 3.4). |
| `remove_breakpoint(addr, kind="exec")` | Egy töréspont törlése. |
| `clear_breakpoints()` | Az összes töréspont törlése. |
| `breakpoint_hit()` | Az a töréspont, amely az utolsó `run*` hívást megállította, vagy `None`. |

A töréspont-találat egy dict:

```python
{"context": 0,          # 0 = fő CPU, 1-4 = 8-11-es meghajtó, 5 = nyomtató
 "type": "exec",        # "exec", "read", "write", "video" (vagy "step")
 "addr": 0x100D,        # cím ("video" esetén: y * 128 + x / 4)
 "value": 0xA9,         # az olvasott vagy írt bájt
 "x": ..., "y": ...}    # csak "video" esetén: a raszterpozíció
```

**Hol áll meg a végrehajtás:**

- **`exec`:** a gép az utasítás *végrehajtása előtt* áll meg. A `regs["PC"]` megegyezik a töréspont címével, és az utasításból még semmi nem történt meg. A `run()` újbóli hívása innen folytatja, anélkül hogy ugyanott újra megállna.
- **`read` / `write`:** a gép közvetlenül a hozzáférés után, az adott ciklus végén áll meg. A CPU lehet egy utasítás közepén.
- **Minden találatnál:** valahányszor a végrehajtás újra eléri a töréspontot, a `run()` újra megáll.

```python
emu.add_breakpoint(0x2000)                 # exec töréspont
hit = emu.run(1_000_000)
if hit:
    print(hex(hit["addr"]), emu.regs)
```

### 3.4 Raszterpozíció és raszter-töréspontok

| metódus / tulajdonság | leírás |
|---|---|
| `raster` | Az elektronsugár aktuális pozíciója `(x, y)`; lásd [Koordináták](#koordináták). |
| `add_raster_breakpoint(y, x=0)` | Megáll, amikor a sugár eléri az `y` sor `x` vízszintes pozícióját. Az `x` lefelé kerekedik 8 képpontra. Képkockánként egyszer aktiválódik. |
| `remove_raster_breakpoint(y, x=0)` | Törli. |
| `run_until_raster(y, x=0, max_cycles=1_000_000)` | Addig fut, amíg a sugár egyszer el nem éri az `(x, y)` pozíciót. `True`, ha odaért. |

A megállás után a `raster` már egy ciklussal (8 képponttal) későbbi pozíciót mutat, mert a találatot okozó ciklus befejeződik. A pontos pozíciót a találat dict `x` és `y` mezője adja meg. A CPU lehet egy utasítás közepén.

```python
emu.run_until_raster(100, 200)
emu.breakpoint_hit()      # {..., 'type': 'video', 'x': 200, 'y': 100}
emu.raster                # (208, 100)
emu.peek(0xFF1D)          # 100
```

### 3.5 Billentyűzet és képernyőszöveg

| metódus | leírás |
|---|---|
| `type_text(text)` | Szöveget ír be a KERNAL billentyűzetpufferén keresztül. A `"\n"` a RETURN. A szöveg az emuláció futása közben gépelődik be, ezért utána futtass néhány képkockát. BASIC-hez nagybetűket használj. |
| `run_basic()` | `type_text("RUN\n")`. |
| `sys(addr)` | `type_text("SYS<addr>\n")`. |
| `key(code, pressed)` | Nyers billentyűmátrix-esemény. A billentyűkódok a plus4emu `config/p4_keys.cfg` fájljában találhatók. |
| `press(code, frames=3)` | Lenyomja a `code` billentyűt, fut `frames` képkockát, felengedi, majd újra fut `frames` képkockát. |
| `screen_text()` | A 40×25-ös szöveges képernyő karakterláncként, a sorokat `"\n"` választja el, a sorvégi szóközök levágva. |

### 3.6 Programok, lemezek, kazetták, pillanatképek

| metódus | leírás |
|---|---|
| `load_prg(path)` | Egy PRG vagy P00 fájlt közvetlenül a memóriába tölt a betöltési címére, és beállítja a BASIC mutatókat. Nem kell hozzá meghajtó. |
| `save_prg(path)` | A memóriában lévő BASIC programot PRG fájlba menti. |
| `attach_disk(path, unit=8, drive="1541")` | D64 vagy D81 lemezképet csatlakoztat a 8–11-es egységhez. A `drive` értéke `"1541"` vagy `"1551"`; az `"1551"` csak a 8–9-es egységgel működik. D81 képekhez mindig 1581 tartozik. A `path=None` leválasztja a lemezképet. |
| `load_from_disk(name="*", unit=8, timeout=60.0)` | Begépeli a `LOAD"name",unit` parancsot, és megvárja a `READY.` megjelenését. Egy frissen csatlakoztatott meghajtónak kb. 1 s emulált időre van szüksége az önteszthez; ez a metódus kivárja. |
| `attach_tape(path, play=True)` | Megnyit egy kazettaképet (plus4emu `.tap` vagy WAV fájl), és megnyomja a PLAY gombot. |
| `save_state(path)` / `load_state(path)` | plus4emu pillanatkép: RAM, ROM és az összes hardverregiszter. Az órajel-beállítások, a kazetta, a lemez és a töréspontok nem mentődnek. |

**Gazdagép mappája meghajtóként.** Az IEC-szintű emuláció közvetlen hozzáférést ad a gépnek az `iec_dir` mappában lévő fájlokhoz:

```python
emu = Plus4(iec_dir="/path/to/files")
emu.boot()
emu.attach_disk(None, unit=8, drive="1551")   # nincs lemezkép + 1551 = IEC-szintű hozzáférés
emu.type_text('LOAD"HELLO",8\n')               # betölti a /path/to/files/hello.prg fájlt
```

### 3.7 Memória és CPU

| metódus / tulajdonság | leírás |
|---|---|
| `read(addr, n=1, cpu=True)` | `n` bájt `bytes` típusként. A `cpu=False` esetét lásd: [Memóriacímek](#memóriacímek). |
| `write(addr, data, cpu=True)` | Egy bájt (`int`) vagy bájtsorozat írása. `cpu=True` esetén a `$FD00–$FF3F` tartományba írás az I/O regiszterekbe kerül (TED, SID kártya stb.). |
| `peek(addr)` / `poke(addr, value)` | Egyetlen bájt. |
| `regs` | A fő CPU regiszterei: `{"PC", "SR", "AC", "XR", "YR", "SP"}`. |
| `set_regs(**kw)` | Például `set_regs(PC=0x2000, AC=0)`. A meg nem adott regiszterek megmaradnak. Az új PC az aktuális utasítás után lép érvénybe. |
| `disassemble(addr, count=10)` | `count` utasítás szövegként, soronként egy. |

```python
emu.write(0x2000, bytes([0xA9, 0x05, 0x8D, 0x19, 0xFF, 0x60]))  # LDA #5 / STA $FF19 / RTS
emu.sys(0x2000)
emu.run_frames(5)
print(emu.disassemble(0x2000, 3))
print(emu.read(0x3F0000 + 0xD000, 16, cpu=False).hex())       # a KERNAL ROM alatti RAM
```

### 3.8 Képernyőkép

| metódus | visszatérési érték |
|---|---|
| `screenshot(live=False)` | `bytes`: 384×288-as tömörített RGB, 331 776 bájt, a sorok fentről lefelé. |
| `screenshot_image(live=False)` | `PIL.Image` RGB módban. Pillow kell hozzá. |
| `save_screenshot(path, live=False)` | PNG fájlt ír. Nem kell hozzá további modul. |

Az `(x, y)` képpont a `(y * 384 + x) * 3` indexen kezdődik. NumPy-jal:

```python
import numpy as np
img = np.frombuffer(emu.screenshot(), np.uint8).reshape(288, 384, 3)
```

- **`live=False`** az utolsó teljes képkockát adja.
- **`live=True`** a rajzolás alatt álló képkockát adja, ciklusra pontosan:
  - a sugár fölött, és a sugár saját során tőle balra az új képkocka látszik;
  - alatta még az előző képkocka látszik;
  - minden `run(1)` 8 új képpontot ad hozzá.

  Így ciklusról ciklusra követheted, ahogy a kép felépül:

  ```python
  emu.run_until_raster(150)
  for i in range(57):                       # egy rasztersor, ciklusról ciklusra
      emu.run(1)
      emu.save_screenshot(f"cycle_{i:02}.png", live=True)
  ```

A színek a plus4emu PAL (vagy NTSC) palettadekóderéből származnak. NTSC esetén a 288 soros kép alja nem frissül.

### 3.9 Hang és SID

| metódus / tulajdonság | leírás |
|---|---|
| `set_sid(enabled=True, model="8580", d400=False, c64_clock=False, digiblaster=False, volume_db=0)` | SID kártya emulációja, regiszterek a `$FD40–$FD5F` tartományban. A `d400=True` a SID-et a `$D400` címre is leképezi. A `c64_clock=True` a C64 órajelén futtatja a SID-et; enélkül a TED egyszeres órajelén fut. A `volume_db` értéke −8 és +2 között lehet. |
| `record_audio_start(path, sample_rate=48000, high_quality=True)` | A kevert TED- és SID-kimenetet WAV fájlba írja: mono, 16 bites. |
| `record_audio_stop()` | Leállítja és lezárja a WAV fájlt. Az elérési útját adja vissza. |
| `recording_audio` | Igaz, ha WAV-felvétel fut. |
| `capture_audio_start(sample_rate=48000, high_quality=True)` | A hangot a memóriába gyűjti. |
| `capture_audio_read()` | Az előző olvasás óta keletkezett minták `array('h')` típusként: mono, előjeles 16 bites. A pufferből eltávolítódnak. |
| `capture_audio_stop()` | Leállítja a gyűjtést. A még ki nem olvasott mintákat adja vissza. |
| `audio_sample_rate` | A használt mintavételi frekvencia, vagy `None`. |

Amit a hangról tudni érdemes:

- **Emulált idő:** hang csak az emuláció futása közben keletkezik. Egy emulált másodperc egy másodpercnyi hangot ad, akármilyen gyorsan fut is az emulátor.
- **WAV és memória egyszerre:** WAV-felvétel és memóriába gyűjtés egyszerre is futhat, és azonos mintákat kapnak. Ilyenkor közös a mintavételi frekvenciájuk; eltérő frekvencia kérése `Plus4Error` kivételt dob.
- **Elveszett vég:** a legvégéről néhány ezredmásodperc hiányozhat, mert a mintavételi frekvencia átalakítója a pufferében tartja őket.

```python
emu.capture_audio_start()
emu.run_seconds(1)
samples = emu.capture_audio_read()          # kb. 48 000 minta
emu.capture_audio_stop()
```

### 3.10 Hibák

Az emulátor hibái `plus4py.Plus4Error(RuntimeError)` kivételt dobnak a plus4emu hibaüzenetével. Ilyen például a hiányzó ROM, az olvashatatlan lemezkép vagy a hibás pillanatkép-fájl.

---

## 4. Receptek

### Program futtatása és a visszatérés megvárása

```python
emu.load_prg("tool.prg")
emu.sys(4109)
emu.run_frames(2)                     # a KERNAL feldolgozza a SYS parancsot
assert emu.wait_for_text("READY.", timeout=5)
```

### Egy rutin ciklusigényének mérése

```python
emu.add_breakpoint(0x2000)            # a rutin eleje
emu.sys(0x2000)
emu.run(5_000_000)
start = emu.cycles
emu.clear_breakpoints()
emu.add_breakpoint(0x2050)            # a rutin RTS utasítása
emu.run(5_000_000)
print("TED cycles:", emu.cycles - start)
```

### Képernyőkimenet tesztelése

```python
emu.load_prg("hello.prg"); emu.run_basic(); emu.run_frames(10)
assert "HELLO WORLD" in emu.screen_text()
assert emu.peek(0x0C00) == 8          # képernyő-RAM, első karakter
```

### Egy dallam felvétele

```python
emu = Plus4()
emu.boot()
emu.load_prg("tune.prg")
emu.run_basic()
emu.record_audio_start("tune.wav")
emu.run_seconds(140)
emu.record_audio_stop()
```

### Videó készítése egy demóról

```python
for i in range(500):
    emu.run_frames(1)
    emu.save_screenshot(f"frames/f{i:04}.png")
# ffmpeg -framerate 50 -i frames/f%04d.png -vf scale=768:576:flags=neighbor out.mp4
```

### Egy effekt képfrissítési ütemének ellenőrzése

```python
emu.add_breakpoint(0xFF14, "write")   # pl. a program minden új képnél átírja a $FF14-et
last = None
for _ in range(100):
    emu.run(200_000)
    if last: print((emu.cycles - last) / emu.cycles_per_frame, "frames")
    last = emu.cycles
```

---

## 5. Hogyan működik

```
Python (plus4py/__init__.py, ctypes)
   │
   ▼
libplus4emu.so / plus4emu.dll
   ├── plus4lib/plus4api.cpp   eredeti C API (Plus4VM_*)
   ├── native/plus4ext.cpp     bővítmény (Plus4X_*)
   └── plus4emu mag            javítva: patches/plus4emu-runcycles.patch
```

**A bővítmény (`Plus4X_*`) ezeket adja hozzá:**

| függvény | cél |
|---|---|
| `Plus4X_Create/Destroy/GetVM/GetVideoDecoder` | VM létrehozása csatolt videódekóderrel, töréspont-visszahívással és hang-visszahívással |
| `Plus4X_RunCycles` | pontosan N TED-ciklus futtatása, vagy egy töréspontig |
| `Plus4X_GetCycleCounter`, `Plus4X_GetFrameCount` | számlálók |
| `Plus4X_GetBreakPoint` | az utolsó töréspont-találat |
| `Plus4X_GetScreen` | a 384×288-as RGB képkocka, teljesen vagy élőben (a félig megrajzolt aktuális sorral együtt) |
| `Plus4X_SetAudioCapture`, `Plus4X_ReadAudio` | a memóriabeli hangpuffer |

**A mag javítása:**

- **TED:** ciklusszámláló és megállásjelző. A videókimeneti puffere minden futás végén kiürül, így az élő képernyőképek ciklusra pontosak.
- **CPU:** megálláskérés esetén az utasításkód beolvasásánál várakozik. Az utasítás-töréspont ezért az utasítás *előtt* áll meg. A `breakSkipPC` gondoskodik arról, hogy a folytatás ne aktiválja újra ugyanazt a töréspontot.
- **`plus4api.cpp`:** az `AudioOutput_::sendAudioData` most már meghívja az ősosztályt. Enélkül az eredeti `Plus4VM_SetAudioOutputFile` soha nem írt adatot.
- **`soundio.cpp`:** Windowson a WAV fájlnevek is UTF-8-ként kezelődnek, mint az összes többi fájlnév, így az ékezetes útvonalak is működnek.

A `plus4lib/plus4emu.h` teljes `Plus4VM_*` API-ja elérhető Pythonból `emu._lib.Plus4VM_...(emu._vm, ...)` formában mindenhez, amit a burkoló (wrapper) nem fed le. Ilyenkor a függvény `argtypes` beállítását magadnak kell elvégezned.

---

## 6. Korlátok és megjegyzések

- **Sebesség:** kb. a valós idő 30-szorosa egy magon, képernyőképekkel együtt.
- **Nincs ablak:** nincs megjelenítő ablak és valós idejű hanglejátszás. Csak képernyőképek, WAV fájlok és memóriába gyűjtés.
- **Hang a platformok között:** a linuxos és a windowsos változat néhány 16 bites mintában 1-gyel eltérhet (lebegőpontos kerekítés miatt). A képernyő, a memória és az időzítés azonos.
- **Meghajtó indulása:** egy frissen csatlakoztatott 1541-nek kb. 1 s emulált időre van szüksége az önteszthez, mielőtt válaszolna. A `load_from_disk` ezt kivárja; a korábban begépelt nyers `LOAD` lefagy.
- **A `type_text` időzítése:** a KERNAL billentyűzetpufferére támaszkodik, ezért csak akkor működik, ha a KERNAL megszakítása fut (nem azután, hogy egy program `SEI`-t hajtott végre és átvette az irányítást). Ilyenkor használd a `key()` / `press()` metódust vagy közvetlen memóriaírást.
- **Töréspontok a meghajtók CPU-jában:** az egész gépet megállítják az aktuális TED-ciklus végén. A `context` mező mutatja, melyik CPU okozta a találatot.
- **SID hangmagasság:** a SID kártya frekvenciái az órajelétől függenek. A plus4emu alapértelmezése (`c64_clock=False`) a TED egyszeres órajelén futtatja a SID-et, ami PAL esetén kb. 886 kHz.
