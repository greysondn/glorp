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
            made:
                size: 0x20000
                fill: 0
                layout: LoROM
                header: {title: MY GAME}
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

This is a 128 KB LoROM image with 32 KB of work RAM for your variables. `header` is the cartridge's own label, which emulators and flash carts read. The free space stops at `0x80FFB0`, short of it.

## 2. Write the program

`program.glorp`:

```glorp
from snes.bits import NMITIMEN_NMI
from snes.entry import SnesEntry
from snes.screen import reset_screen, show_screen

frames:UInt16 = 0

def show_colour():
    reset_screen()
    # The backdrop is colour 0, 15 bits, written low byte first.
    cgadd = 0
    cgdata = 0x00
    cgdata = 0x7C
    show_screen(15)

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

`reset_screen()` turns the screen off and clears the picture chip: its registers, video RAM, colours and sprites, which hold anything at all after power on. Load what you want seen, then `show_screen` with a brightness of 0 to 15.

## 3. Build

```powershell
glorp apply project.yaml -o out
```

The image is `out\rom.sfc`, with its vectors, header and checksum.

The header takes these keys. Only `title` is required.

| Key | Meaning | If not said |
| --- | --- | --- |
| `title` | up to 21 plain ASCII characters | |
| `region` | the destination code: 0 Japan, 1 North America, 2 Europe | 1 |
| `sram` | bytes of battery RAM: a power of two from `0x800` to `0x20000` | 0 |
| `version` | the version byte | 0 |
| `fast` | `true` for a cartridge of fast ROM | `false` |

## Next

- [Read the joypad](joypad.md)
- [Work with the stack](stack.md)
