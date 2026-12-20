---
description: Change single instructions of a PlayStation game's function without replacing it.
---

# Edit part of a function

Glorp's [sites](../../reference/files/patches.md#sites), which change an instruction after checking what is there, are for the Super NES only. On the PlayStation you can write one instruction, four bytes, as a variable at its address.

It suits a number or a choice at a fixed place. It does not add instructions, and glorp does not check that the instruction you expect is there, only that the file is the release named in `versions`.

## 1. Find the instruction

```powershell
glorp decode game.yaml main::add_life -g GAME.EXE
```

```glorp
# from psx 0x80010100 to 0x8001011c
def add_life():
    asm.lui(reg.t0, 0x8002)
    asm.lbu(reg.t1, offset(0, reg.t0))
    asm.sll(reg.zero, reg.zero, 0)
    reg.t1 = reg.t1 + 1
    asm.sb(reg.t1, offset(0, reg.t0))
    asm.jr(reg.ra)
    asm.sll(reg.zero, reg.zero, 0)
```

`reg.t1 = reg.t1 + 1` is the fourth instruction, so it is at `0x8001010C`.

## 2. Get the new instruction as a number

`word.py`:

```python
"""
Print one instruction as the number a variable patch writes.

    python word.py "asm.addiu(reg.t1, reg.t1, 5)"
"""

import sys

from glorp import (
    address,
    layout,
    lexparse,
)
from glorp.psx import platform

psx:platform.Platform = platform.Platform()
tree = lexparse.Parser().parse(
    lexparse.Lexer().tokenize(f"def one():\n    {sys.argv[1]}\n"),
    main_isa="mips_i",
)
laid:layout.Layout = layout.Layout([psx.instruction_set])
laid.add(tree.body[0], address.Address("psx", None, 0x80010000))
print(f"0x{int.from_bytes(laid.build()[0]['code'], 'little'):08X}")
```

```powershell
python word.py "asm.addiu(reg.t1, reg.t1, 5)"
```

```text
0x25290005
```

This is for instructions whose bytes do not depend on where they are, so not for jumps or branches.

## 3. Patch it

`five.yaml`:

```yaml
include: [game.yaml]
variables:
    -   name: life step
        address: 0x8001010C
        length: 4
        values:
            usual: original
            five: 0x25290005
patches:
    -   name: five lives at a time
        what: life step
        to: five
```

```powershell
glorp apply five.yaml -g GAME.EXE -o out
```

```text
glorp: five.yaml, variables 1 (life step): this is inside main::add_life, so it is code. If it grows, make it a function
applied: five: five lives at a time (usa)
wrote out
```

The warning is meant: once a change grows past a flag or a number, [replace the function](replace-function.md). `original` is read from your copy, so [the map holds none of the game's bytes](../../why/maps-and-bodies.md#why-is-the-games-own-value-written-original).
