---
description: Read the Super NES's controllers from portable code.
---

# Read the joypad

The console can read its controllers by itself once a frame. Portable code turns that on with `NMITIMEN_JOYPAD`, and then reads `joy1` to `joy4`.

You need glorp [installed](../install.md). Start from the [project of a new game](start-game.md#1-say-what-the-cartridge-is).

`program.glorp`:

```glorp
from snes.bits import HVBJOY_JOYPAD_BUSY, JOY_LEFT, JOY_RIGHT
from snes.bits import NMITIMEN_JOYPAD, NMITIMEN_NMI
from snes.entry import SnesEntry

place:UInt8 = 128

class Main(SnesEntry):
    @static
    def emulation_reset():
        start_variables()
        nmitimen = NMITIMEN_NMI | NMITIMEN_JOYPAD

        label wait
        goto wait

    @static
    def native_nmi():
        # The console reads the pads by itself. Wait until it has finished.
        while ((hvbjoy & HVBJOY_JOYPAD_BUSY) != 0):
            pass

        if ((joy1 & JOY_LEFT) != 0):
            place = place - 1

        if ((joy1 & JOY_RIGHT) != 0):
            place = place + 1
```

```powershell
glorp apply project.yaml -o out
```

- `joy1` has a bit set for each button that is down. The names are `JOY_B`, `JOY_Y`, `JOY_SELECT`, `JOY_START`, `JOY_UP`, `JOY_DOWN`, `JOY_LEFT`, `JOY_RIGHT`, `JOY_A`, `JOY_X`, `JOY_L` and `JOY_R`.
- `joy1` is read after `HVBJOY_JOYPAD_BUSY` clears. Before that the value is not ready.
- The test is true in every frame the button is down.

In a game you are patching, the game usually reads the pads already. You can read `joy1` in your own code, or [name the variable](name-variable.md) the game keeps its copy in.
