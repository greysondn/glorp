---
description: Put words on the Super NES's screen from portable code.
---

# Display text

Glorp has no font and no print routine. Text on the screen is a background whose tiles are letters, so you supply the letters and write their numbers where you want them.

You need glorp [installed](../install.md). Start from the [project of a new game](start-game.md#1-say-what-the-cartridge-is).

`program.glorp`:

```glorp
from snes.bits import INIDISP_BLANK, TM_BG1, VMAIN_STEP_ON_HIGH
from snes.entry import SnesEntry

class Text:
    @static
    CHARS = " HELOWRD"

@constant()
MESSAGE:Text[] = "HELLO WORLD"

@constant()
MESSAGE_LENGTH:UInt16 = 11

# A 2 bit tile is 8 words, one for each row. With the high byte 0, the low
# byte is the row: a set bit is a pixel of colour 1.
@constant()
FONT:UInt16[64] = [
    0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
    0x42, 0x42, 0x42, 0x7E, 0x42, 0x42, 0x42, 0x00,
    0x7E, 0x40, 0x40, 0x7C, 0x40, 0x40, 0x7E, 0x00,
    0x40, 0x40, 0x40, 0x40, 0x40, 0x40, 0x7E, 0x00,
    0x3C, 0x42, 0x42, 0x42, 0x42, 0x42, 0x3C, 0x00,
    0x42, 0x42, 0x42, 0x5A, 0x5A, 0x66, 0x42, 0x00,
    0x7C, 0x42, 0x42, 0x7C, 0x48, 0x44, 0x42, 0x00,
    0x78, 0x44, 0x42, 0x42, 0x42, 0x44, 0x78, 0x00
]

def show_text():
    inidisp = INIDISP_BLANK

    # Mode 0, background 1: map at word 0, tiles at word 0x1000.
    bgmode = 0
    bg1sc = 0x00
    bg12nba = 0x01
    vmain = VMAIN_STEP_ON_HIGH

    vmadd = 0x1000

    for (i:UInt16 = 0; (i < 64); i = i + 1):
        vmdata = FONT[i]

    # Fill the 32 by 32 map with tile 0, which is the space.
    vmadd = 0x0000

    for (i:UInt16 = 0; (i < 1024); i = i + 1):
        vmdata = 0

    # Row 12, column 10.
    vmadd = 12 * 32 + 10

    for (i:UInt16 = 0; (i < MESSAGE_LENGTH); i = i + 1):
        vmdata = UInt16(MESSAGE[i])

    # Colour 0 is black and colour 1 white.
    cgadd = 0
    cgdata = 0x00
    cgdata = 0x00
    cgdata = 0xFF
    cgdata = 0x7F

    bg1hofs = 0
    bg1hofs = 0
    bg1vofs = 0xFF
    bg1vofs = 0x03

    mosaic = 0
    cgwsel = 0
    cgadsub = 0
    tmw = 0
    ts = 0
    setini = 0

    tm = TM_BG1
    inidisp = 0x0F

class Main(SnesEntry):
    @static
    def emulation_reset():
        show_text()

        label stop
        goto stop
```

```powershell
glorp apply project.yaml -o out
```

`Text` is a [charset](../../reference/language/arrays.md#charsets-and-text): a character's byte is its place in `CHARS`. The font is written in the same order, so the byte is also the tile's number. A character that `CHARS` lacks fails the build.

To add a letter, add it to the end of `CHARS`, add its 8 rows to `FONT`, and raise each `64` by 8.

In a game you are patching, the game has a print routine of its own. [Call it](use-function.md) instead, once you have found what it takes.
