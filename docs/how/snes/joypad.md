---
description: Read the Super NES's controllers from portable code.
---

# Read the joypad

The console can read its controllers by itself once a frame. `snes.pad` waits for that read, and tells the buttons that are down from the ones that have just gone down.

You need glorp [installed](../install.md). Start from the [project of a new game](start-game.md#1-say-what-the-cartridge-is).

`program.glorp`:

```glorp
from snes.bits import JOY_A, JOY_LEFT, JOY_RIGHT
from snes.bits import NMITIMEN_JOYPAD, NMITIMEN_NMI
from snes.entry import SnesEntry
from snes.pad import pad_held, pad_pressed, read_pads

place:UInt8 = 128
jumps:UInt8 = 0

class Main(SnesEntry):
    @static
    def emulation_reset():
        start_variables()
        nmitimen = NMITIMEN_NMI | NMITIMEN_JOYPAD

        label wait
        goto wait

    @static
    def native_nmi():
        read_pads()

        if ((pad_held[0] & JOY_LEFT) != 0):
            place = place - 1

        if ((pad_held[0] & JOY_RIGHT) != 0):
            place = place + 1

        if ((pad_pressed[0] & JOY_A) != 0):
            jumps = jumps + 1
```

```powershell
glorp apply project.yaml -o out
```

- `NMITIMEN_JOYPAD` turns the automatic read on.
- Call `read_pads()` once a frame, in `native_nmi`.
- `pad_held` has a bit set for each button that is down. It suits moving.
- `pad_pressed` has a bit set only in the frame a button goes down. It suits menus and jumping.
- The entries 0 to 3 are `joy1` to `joy4`.
- The names are `JOY_B`, `JOY_Y`, `JOY_SELECT`, `JOY_START`, `JOY_UP`, `JOY_DOWN`, `JOY_LEFT`, `JOY_RIGHT`, `JOY_A`, `JOY_X`, `JOY_L` and `JOY_R`.

In a game you are patching, the game usually reads the pads already. You can read `joy1` in your own code, or [name the variable](name-variable.md) the game keeps its copy in.
