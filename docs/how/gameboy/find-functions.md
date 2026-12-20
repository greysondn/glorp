---
description: Follow a Game Boy cartridge's calls to list its functions.
---

# Find the functions

Glorp has no command for this. A script can ask the code follower what a Game Boy cartridge calls, starting from the entry point, the interrupt vectors and the functions the project already has.

You need your own copy of the cartridge and glorp [installed](../install.md). `find.yaml` needs no functions, only the image (`glorp identify` gives the checksum). The values here are made up:

```yaml
meta:
    game: made up
    platform: snes
    versions:
        usa:
            files:
                main: "6d1c4f70cf5d061e8732c5ce19f08b601194af36"
    images:
        -   name: game
            file: main
            platform: gb
        -   name: target
            made: {size: 0x10000, fill: 0xFF, layout: HiROM}
```

`find_calls.py`:

```python
"""
Print the functions of a Game Boy program that are reached by a call.

    python find_calls.py find.yaml game.gb
"""

import pathlib
import sys

from glorp.address import AddressRange
from glorp.analysis import Analysis


def main() -> None:
    """Follow the code of the image named game, and list what is called."""
    rom = pathlib.Path(sys.argv[2]).read_bytes()
    project = Analysis(pathlib.Path(sys.argv[1]), [rom]).project
    processor = project.machines["game"].instruction_set
    code = project.source_code("game")
    starts = code.starts()
    found = {}

    for source, target in code.references():
        # The longest instruction is 3 bytes, and the last may be shorter.
        held = None
        size = 3

        while (held is None):
            held = project.original.read(
                AddressRange(source, source.offset + size),
            )
            size -= 1

        node, _ = processor.decode(
            held, source, code.state_at(source), lambda _: None,
        )

        if ((processor.is_call(node)) and (target in starts)):
            found.setdefault(target, []).append(source.offset)

    for target in sorted(found, key=lambda each: (each.bank, each.offset)):
        callers = ", ".join(f"{offset:#06x}" for offset in sorted(found[target]))
        print(f"{target.bank} {target.offset:#06x}  called from {callers}")

    print(f"followed everything: {code.is_whole()}")


if (__name__ == "__main__"):
    main()
```

```powershell
python find_calls.py find.yaml game.gb
```

```text
game:0 0x0200  called from 0x0150
game:0 0x0210  called from 0x0153
game:0 0x0220  called from 0x0156
game:0 0x0230  called from 0x0159
followed everything: True
```

The list is a start on the project's `functions`, not all of it:

- It gives no lengths. You find where each function ends.
- A function reached only by a jump or through a jump table is missed. Declare a [jump table](../../reference/files/annotations.md) and run again.
- A call from bank 0 into switched ROM is followed only when the bank is known. An `entry_state` of `{rom_bank: 2}` says it.
- `followed everything: False` means some way on was not followed.
