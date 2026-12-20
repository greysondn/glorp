---
description: Start a Super NES program of your own, from an empty cartridge image.
---

# Start a game

This makes a Super NES game from nothing: no original, only your own [portable code](../../reference/language/portable.md). The program turns the screen blue and counts frames.

You need glorp [installed](../install.md).

## 1. Say what the cartridge is

`project.yaml`:

```yaml
include: [glorp:snes/map.yaml]
meta:
    game: made up
    platform: snes
    versions:
        built: {files: {}}
    images:
        -   name: rom
            made: {size: 0x20000, fill: 0, layout: LoROM}
    regions:
        rom:
            free:
                -   {start: 0x808000, end: 0x80FFB0, bank: rom,
                    grade: certain, evidence: made empty}
        wram:
            free:
                -   {start: 0x7E0000, end: 0x7E8000, ram: true,
                    grade: certain, evidence: a program of our own}
bodies:
    -   file: program.glorp
```

This is a 128 KB LoROM image, all free, with 32 KB of work RAM for your variables.

## 2. Write the program

`program.glorp`:

```glorp
from snes.bits import INIDISP_BLANK, NMITIMEN_NMI
from snes.entry import SnesEntry

frames:UInt16 = 0

def show_colour():
    inidisp = INIDISP_BLANK
    # The backdrop is colour 0, 15 bits, written low byte first.
    cgadd = 0
    cgdata = 0x00
    cgdata = 0x7C
    tm = 0
    inidisp = 0x0F

class Main(SnesEntry):
    @static
    def emulation_reset():
        start_variables()
        show_colour()
        nmitimen = NMITIMEN_NMI

        label wait
        goto wait

    @static
    def native_nmi():
        frames = frames + 1
```

[`Main`](../../reference/language/variables-platforms.md#main) says how the program is entered. `emulation_reset` runs first, and `native_nmi` once a frame, after `NMITIMEN_NMI` turns it on. `start_variables()` gives `frames` its starting value.

## 3. Build

```powershell
glorp apply project.yaml -o out
```

The image is `out\rom.sfc`.

## 4. Add a header

The image has its vectors and no cartridge header. Save the [`add_header.py` script](picture.md#6-add-a-header), change its title, and run it:

```powershell
python add_header.py out\rom.sfc
```

```text
LoROM: MADE UP GAME
```

Run `out\rom.sfc` in an emulator.

## Next

- [Read the joypad](joypad.md)
- [Show a picture](picture.md), [draw a sprite](sprite.md) or [display text](text.md)
- [Play a sound](sound.md)
