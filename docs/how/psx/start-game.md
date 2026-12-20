---
description: Start a PlayStation program of your own from an empty executable.
---

# Start a game

Glorp builds no PlayStation program from nothing: it has no made images, header writer or entry class for this machine. It patches executables, so you can make an empty one and replace what is at its start.

The result is a PS-X EXE that starts in your code with a stack. It sets up no screen, sound or controller, has no SDK libraries linked in, and is not a disc image. It has not been run on a console or an emulator.

## 1. Make the empty executable

`make_blank.py`:

```python
"""
Write an empty PS-X EXE to put your own program in.

    python make_blank.py blank.exe
"""

import pathlib
import struct
import sys

LOAD:int = 0x80010000
"""
Where it loads, and where it starts.
"""

SIZE:int = 0x4000
"""
How many bytes follow the header. A multiple of 0x800.
"""

STACK:int = 0x801FFFF0
"""
The stack pointer it starts with.
"""


def main() -> None:
    """
    Write the header and the empty space.
    """
    header:bytearray = bytearray(0x800)
    header[0:8] = b"PS-X EXE"
    struct.pack_into("<I", header, 0x10, LOAD)
    struct.pack_into("<II", header, 0x18, LOAD, SIZE)
    struct.pack_into("<I", header, 0x30, STACK)
    pathlib.Path(sys.argv[1]).write_bytes(bytes(header) + bytes(SIZE))


# main guard
if (__name__ == "__main__"):
    main()
```

```powershell
python make_blank.py blank.exe
glorp identify blank.exe
```

```text
versions:
    <release>:
        files:
            "main": "b4a990582cb7ea8be489fec5162c5009c63d4578"
# blank.exe loads at psx 0x80010000 to 0x80014000
# blank.exe loads at apu 0x0 to 0x4800
```

## 2. Write the program

`program.glorp`:

```glorp
frames:UInt32 = 0

def start():
    start_variables()

    label again
    frames = frames + 1
    goto again
```

## 3. Say where it goes

`project.yaml`:

```yaml
include: [glorp:psx/map.yaml]
meta:
    game: made up
    platform: psx
    versions:
        built:
            files:
                main: "b4a990582cb7ea8be489fec5162c5009c63d4578"
    regions:
        mainram:
            free:
                -   {start: 0x80010100, end: 0x80014000, grade: certain,
                     evidence: a blank of our own}
                -   {start: 0x80020000, end: 0x80021000, ram: true,
                     grade: certain, evidence: a program of our own}
functions:
    -   {name: start, namespace: main, address: 0x80010000, length: 0x100}
bodies:
    -   file: program.glorp
patches:
    -   name: our program
        what: main::start
        to: program::start
```

`start` is the first `0x100` bytes, so the body has room there, and helpers and data go after.

```powershell
glorp apply project.yaml -g blank.exe -o out
```

```text
applied: project: our program (built)
wrote out
```

The program is `out\blank.exe`. It must never return from `start`, as there is nothing to return to.
