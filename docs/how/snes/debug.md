---
description: Make a build with code that exists only while you debug.
---

# Debug code

Glorp has no debugger and writes no symbol file. Debugging is done in an emulator's debugger. Glorp helps with code that exists only in a debug build.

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
