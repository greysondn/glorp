---
description: Find the functions of a PlayStation executable with a short script.
---

# Find the functions in a binary

Glorp has no command for this. MIPS instructions are all four bytes long, so a script can read every word of an executable and list where each `jal` (call) goes. This one writes them as map entries.

You need glorp [installed](../install.md), your own copy of the game, and a map that has its header. `glorp identify GAME.EXE` prints the checksum.

`bare.yaml`:

```yaml
meta:
    game: made up
    platform: psx
    versions:
        usa:
            files:
                main: "adb52f8ad11dd619b7a6307aa9ccccd6ffda1ce9"
```

`find_functions.py`:

```python
"""
Write a map entry for each function a PS-X EXE calls with jal.

    python find_functions.py game.yaml GAME.EXE found.yaml
"""

import pathlib
import sys

from glorp.address import AddressRange
from glorp.analysis import Analysis
from glorp.project import Project

RETURN:bytes = bytes.fromhex("0800e003")
"""
jr ra, as the file holds it.
"""


def main() -> None:
    """
    Read every word of the executable, and write what is called.
    """
    data:bytes = pathlib.Path(sys.argv[2]).read_bytes()
    project:Project = Analysis(pathlib.Path(sys.argv[1]), [data]).project
    spans:list[AddressRange] = [span for _, span in project.platform.loaded(data)]
    code:AddressRange = spans[0]
    mapped:set[int] = {
        function["found"].start.offset for function in project.functions
        if (function["found"] is not None)
    }
    starts:set[int] = {
        address.offset for address, _ in project.platform.entries(data)
    }

    for source, target in project.platform.instruction_set.direct_targets(
        spans, project.original.read,
    ):
        word:bytes = project.original.read(
            AddressRange(source, source.offset + 4),
        )

        # jal's opcode is 3, in the top six bits. A call to outside the
        # executable is not one of its functions.
        if (((word[3] >> 2) == 3) and code.contains(target)):
            starts.add(target.offset)

    ordered:list[int] = sorted(starts | mapped)
    lines:list[str] = ["functions:"]

    for place, start in enumerate(ordered):
        if (start in mapped):
            continue

        end:int = code.end

        if (place + 1 < len(ordered)):
            end = ordered[place + 1]

        held:bytes = data[0x800 + start - code.start.offset:
                          0x800 + end - code.start.offset]
        length:int = 0

        # A guess: up to the last jr ra before the next one, and its slot.
        for at in range(0, len(held), 4):
            if (held[at:at + 4] == RETURN):
                length = at + 8

        if (length == 0):
            print(f"left out, no jr ra found: {start:#x}")
            continue

        lines.append(f"    -   {{name: sub_{start:08x}, namespace: main,")
        lines.append(f"         address: {start:#x}, length: {length:#x}}}")

    # Mode x does not write over a file that someone may have edited.
    with pathlib.Path(sys.argv[3]).open("x", encoding="utf-8") as stream:
        stream.write("\n".join(lines) + "\n")

    print(f"wrote {sys.argv[3]}: {len(lines) // 2} functions")


# main guard
if (__name__ == "__main__"):
    main()
```

```powershell
python find_functions.py bare.yaml GAME.EXE found.yaml
```

```text
wrote found.yaml: 4 functions
```

`found.yaml`:

```yaml
functions:
    -   {name: sub_80010000, namespace: main,
         address: 0x80010000, length: 0x38}
    -   {name: sub_80010100, namespace: main,
         address: 0x80010100, length: 0x1c}
    -   {name: sub_80010200, namespace: main,
         address: 0x80010200, length: 0x18}
    -   {name: sub_80010300, namespace: main,
         address: 0x80010300, length: 0x14c}
```

Use it from your map with `include: [found.yaml]`, and decode a function to see whether it is one.

## Read the result with suspicion

- A function that nothing calls with `jal` is missed. The last entry above is too long because two functions after it are such, and got counted with it.
- Calls through a register (`jalr`) and tables of addresses are not read.
- A data word that happens to read as a `jal` adds a target.
- The script leaves out what the map already has, and will not write over a file.
