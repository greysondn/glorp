---
description: Find the functions of a NES program by following its calls, with a script.
---

# Find the functions in a NES program

Glorp has no command for this. It does follow code, and a script can ask it what is called.

The NES is a machine glorp reads and does not build for. A project for another machine, here the Super NES, names your NES file as an image of `platform: nes`. Only NROM cartridges (mapper 0, the board with no bank switching) are read.

You need glorp [installed](../install.md) and your own copy of the game. The addresses and bytes here are made up.

## 1. Describe the file

`glorp identify game.nes` prints the checksum for `versions`. It may also say the file loads into sound RAM, which you can ignore. This is `game.yaml`:

```yaml
meta:
    game: made up
    platform: snes
    versions:
        usa:
            files:
                main: "b78d096a5fe5fed298ae89a6d61b06005d0cba8c"
    images:
        -   name: game
            file: main
            platform: nes
```

## 2. Follow the code

`find_functions.py`:

```python
"""
Write what a NES program is known to call, as map entries.

    python find_functions.py game.yaml game.nes found.yaml
"""

import pathlib
import sys

from glorp.address import AddressRange
from glorp.analysis import Analysis

map_path, nes_path, out_path = sys.argv[1:4]
rom = pathlib.Path(nes_path).read_bytes()
project = Analysis(pathlib.Path(map_path), [rom]).project
cpu = project.machine_of("game").instruction_set
# Followed from the vectors, what the map names and its jump tables.
code = project.source_code("game")
starts = code.starts()


def decoded(here):
    """
    Decode a known instruction.

    Args:
        here: where it starts

    Returns:
        its mnemonic and its length
    """
    held = project.original.read(
        AddressRange(here, min(here.offset + 3, 0x10000)),
    )
    node, length = cpu.decode(held, here, code.state_at(here), lambda _: None)

    return (node.mnemonic, length)


found = {}
for address, name in project.machine_of("game").entries(rom, "game"):
    if address in starts:
        found.setdefault(address, []).append(name)
for source, target in code.references():
    if (decoded(source)[0] == "jsr") and (target in starts):
        found.setdefault(target, []).append(f"called at {source.offset:#x}")

mapped = {f["found"].start for f in project.source_functions.get("game", [])}
lines = ["functions:"]
for start in sorted(found, key=lambda address: address.offset):
    if start not in mapped:
        # A guess: what runs on from here, up to the next function.
        here = start
        while (here in starts) and ((here == start) or (here not in found)):
            here = here.plus(decoded(here)[1])
        lines.append(f"    # {', '.join(sorted(found[start]))}")
        lines.append(f"    -   name: sub_{start.offset:04x}")
        lines.append("        namespace: main")
        lines.append(f"        address: {start.offset:#x}")
        lines.append("        bank: game")
        lines.append(f"        length: {here.offset - start.offset:#x}")

# Mode x does not write over a file that someone may have edited.
with pathlib.Path(out_path).open("x", encoding="utf-8") as stream:
    stream.write("\n".join(lines) + "\n")

print(f"wrote {out_path}")
print(f"followed everything: {code.is_whole()}")
for span in code.unfollowed():
    print(f"not all followed: the function at {span.start}")
```

```powershell
python find_functions.py game.yaml game.nes found.yaml
```

```text
wrote found.yaml
followed everything: True
```

`found.yaml` starts:

```yaml
functions:
    # the reset vector
    -   name: sub_c000
        namespace: main
        address: 0xc000
        bank: game
        length: 0x15
    # called at 0xc00a
    -   name: sub_c020
        namespace: main
        address: 0xc020
        bank: game
        length: 0x10
```

Include it in the map:

```yaml
include: [found.yaml]
```

To read one of the functions, use the script on [Lift a function](lift-function.md). `glorp list` and `glorp decode` do not work on a project that has a NES image.

## Read the result with suspicion

- Each `length` is a guess: the known instructions from the start up to the next function found.
- A function reached only through a pointer or a table is missed. Declare the [jump table](../../reference/files/annotations.md), with `bank: game`, and run again.
- `followed everything: False` means some way on was not followed, such as an indirect jump with no table.
- A 16 KB program shows at both 0x8000 and 0xC000. Code that calls it at both is listed twice.
- The script will not write over a file.
