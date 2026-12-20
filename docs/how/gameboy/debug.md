---
description: Match each Game Boy instruction with its place in the translated Super NES program.
---

# Debug code

Glorp has no debugger. For a Game Boy program [translated to the Super NES](../../reference/machines/index.md#game-boy-on-the-super-nes), it can tell you where each original instruction went, so that you can set breakpoints in a Super NES emulator's debugger.

Start with the project and the two scripts from [Edit or replace a function](edit-function.md). [`show.py`](edit-function.md#2-print-the-function) prints the translated code, with a comment naming the Game Boy address each part came from.

`where.py` prints the addresses:

```python
"""
Print the Super NES address that each Game Boy instruction went to.

    python where.py game.yaml game.gb cap_lives
"""

import pathlib
import sys

import translate_game
from glorp.address import Address
from glorp.gbc import (
    build,
    runtime,
)
from glorp.layout import Layout
from glorp.snes.platform import Platform as Snes
from glorp.translate import address_map


def main() -> None:
    """Build, then lay the one function out again to read its addresses."""
    rom = pathlib.Path(sys.argv[2]).read_bytes()
    functions = {
        name: done.function
        for name, done in translate_game.translated(sys.argv[1], rom).items()
    }
    built = build.image(
        rom, list(functions.values()), translate_game.ENTRY,
        translate_game.BOARD, translate_game.TITLE,
    )
    symbols = {
        name: Address("snes", None, at) for name, at in built.where.items()
    }
    layout = Layout([Snes().instruction_set], symbols=symbols)
    name = sys.argv[3]
    placement = layout.add(
        functions[name], symbols[name], entry=runtime.FACTS,
    )
    layout.build()

    for source, target in address_map(placement).items():
        print(f"{source.bank} {source.offset:#06x} -> {target.offset:#08x}")


if (__name__ == "__main__"):
    main()
```

```powershell
python where.py game.yaml game.gb cap_lives
```

```text
game:0 0x0210 -> 0xc01c11
game:0 0x0213 -> 0xc01c14
game:0 0x0215 -> 0xc01c1c
game:0 0x0217 -> 0xc01c21
game:0 0x0219 -> 0xc01c25
game:0 0x021c -> 0xc01c28
```

The left side is the ROM bank and address in the cartridge. The right side is the first instruction made from it, on the Super NES. Make the list again after any change to the program, as addresses move.

To watch a variable there, add `0x7E0000` to its work RAM or high RAM address: the Game Boy's `0xC010` is at `0x7EC010`.

This covers the translated image only. It gives nothing for debugging the cartridge on a Game Boy emulator.
