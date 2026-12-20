---
description: Make a debug build, and find where glorp put your code, to debug it in an emulator.
---

# Debug code

Glorp has no debugger and writes no symbol file. Debugging is done in an emulator's debugger. Glorp can help with two things: code that exists only in a debug build, and the addresses of what it placed.

You need glorp [installed](../install.md). Start from the [project of a new game](start-game.md#1-say-what-the-cartridge-is), and add:

```yaml
settings:
    debug: 1
```

## Code for debug builds

`program.glorp`:

```glorp
from snes.entry import SnesEntry

frames:UInt16 = 0
checkpoint:UInt8 = 0

@inline
@env_if(env.debug != 0)
def mark(number):
    checkpoint = number

def step():
    mark(1)
    frames = frames + 1
    mark(2)

class Main(SnesEntry):
    @static
    def emulation_reset():
        start_variables()
        step()

        label stop
        goto stop
```

```powershell
glorp apply project.yaml -o out
```

`mark` leaves a number in `checkpoint`, so a memory viewer shows how far the program got. With `debug: 0`, [`@env_if`](../../reference/language/functions.md#decorators) drops it and its calls.

## Addresses, for breakpoints

`where.py` prints what a build placed. It uses [`glorp.analysis`](../../reference/python.md), and writes nothing:

```python
"""
Print the address of everything a build places or names.

    python where.py project.yaml [GAME.sfc ...]
"""

import pathlib
import sys

from glorp.analysis import Analysis


def main() -> None:
    """
    Build in memory, then list each name by address. Nothing is written.
    """
    files:list[bytes] = [pathlib.Path(path).read_bytes() for path in sys.argv[2:]]
    analysis:Analysis = Analysis(pathlib.Path(sys.argv[1]), files)
    analysis.build()
    symbols = analysis.project.symbols

    for name in sorted(symbols, key=lambda each: symbols[each].offset):
        # Below here are the registers.
        if (symbols[name].offset < 0x700000):
            continue

        print(f"{symbols[name].offset:06X}  {name}")


# main guard
if (__name__ == "__main__"):
    main()
```

```powershell
python where.py project.yaml
```

```text
7E0000  program.checkpoint
7E0002  program.frames
80FF43  snes.entry.start_up
80FF5D  snes.entry.reset_game
80FF7D  snes.entry.SnesEntry_idle
80FF88  program.step
```

Set a breakpoint at `80FF88`, or watch `7E0000`. The addresses change when the code does, so run it again after each build.

For a game you are patching, give its file as well: `python where.py game.yaml game.sfc`.
