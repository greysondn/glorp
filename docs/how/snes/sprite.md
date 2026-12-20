---
description: Draw a sprite on the Super NES from portable code and move it with the joypad.
---

# Draw a sprite

A sprite is a small picture placed anywhere on the screen. This draws one ball and moves it with the joypad.

You need glorp [installed](../install.md). Start from the [project of a new game](start-game.md#1-say-what-the-cartridge-is).

`program.glorp`:

```glorp
from snes.bits import HVBJOY_JOYPAD_BUSY, INIDISP_BLANK, JOY_DOWN, JOY_LEFT
from snes.bits import JOY_RIGHT, JOY_UP, NMITIMEN_JOYPAD, NMITIMEN_NMI
from snes.bits import TM_OBJ, VMAIN_STEP_ON_HIGH
from snes.entry import SnesEntry

across:UInt8 = 120
down:UInt8 = 104

# A 4 bit tile is 16 words. The first 8 are the rows of the low two planes,
# so with the other words 0 a set bit is a pixel of colour 1.
@constant()
BALL:UInt16[16] = [
    0x3C, 0x7E, 0xFF, 0xFF, 0xFF, 0xFF, 0x7E, 0x3C,
    0, 0, 0, 0, 0, 0, 0, 0
]

def place_ball():
    # Sprite 0 is the first 4 bytes of the sprite table.
    oamaddl = 0
    oamaddh = 0
    oamdata = across
    oamdata = down
    # Tile 0, palette 0, in front of the backgrounds.
    oamdata = 0
    oamdata = 0x30

def set_up_screen():
    inidisp = INIDISP_BLANK

    # 8 by 8 sprites, with tiles from video RAM word 0x2000.
    obsel = 0x01
    vmain = VMAIN_STEP_ON_HIGH
    vmadd = 0x2000

    for (i:UInt16 = 0; (i < 16); i = i + 1):
        vmdata = BALL[i]

    # Sprite colours start at 128. Colour 129 is white.
    cgadd = 129
    cgdata = 0xFF
    cgdata = 0x7F
    cgadd = 0
    cgdata = 0x00
    cgdata = 0x00

    # Put all 128 sprites below the screen, then clear the second table.
    oamaddl = 0
    oamaddh = 0

    for (n:UInt8 = 0; (n < 128); n = n + 1):
        oamdata = 0
        oamdata = 240
        oamdata = 0
        oamdata = 0

    for (k:UInt8 = 0; (k < 32); k = k + 1):
        oamdata = 0

    place_ball()

    cgwsel = 0
    cgadsub = 0
    tmw = 0
    ts = 0
    setini = 0

    tm = TM_OBJ
    inidisp = 0x0F

class Main(SnesEntry):
    @static
    def emulation_reset():
        start_variables()
        set_up_screen()
        nmitimen = NMITIMEN_NMI | NMITIMEN_JOYPAD

        label wait
        goto wait

    @static
    def native_nmi():
        # The sprite table can be written in the vertical blank.
        place_ball()

        while ((hvbjoy & HVBJOY_JOYPAD_BUSY) != 0):
            pass

        if ((joy1 & JOY_LEFT) != 0):
            across = across - 1

        if ((joy1 & JOY_RIGHT) != 0):
            across = across + 1

        if ((joy1 & JOY_UP) != 0):
            down = down - 1

        if ((joy1 & JOY_DOWN) != 0):
            down = down + 1
```

```powershell
glorp apply project.yaml -o out
```

| Part | Is written through | Holds |
| --- | --- | --- |
| tiles, the sprite's pixels | `vmadd`, `vmdata` | 16 words for an 8 by 8 tile of 16 colours |
| colours | `cgadd`, `cgdata` | sprite colours are 128 to 255 |
| the sprite table (OAM) | `oamaddl`, `oamaddh`, `oamdata` | across, down, tile and attributes for 128 sprites, then 32 bytes more |

- Video RAM and the colours are written with the screen off. The sprite table is written again in each vertical blank.
- A sprite that is not placed still shows somewhere, which is why all 128 start below the screen.
- A sprite appears one line lower than its `down`.

For art of your own, [`glorp.machine.tiles`](../../api/glorp.machine.tiles.md) encodes tiles of `SNES_4BPP`. [Add a picture](picture.md) shows a script that uses it.
