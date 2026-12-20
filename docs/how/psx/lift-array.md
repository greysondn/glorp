---
description: Name an array of a PlayStation game and read its elements from portable code.
---

# Lift an array

You can name an array in the map, in memory or a table in the executable, and use it from portable code. You write that code yourself: on the PlayStation, `decode --portable` does not turn the game's own array accesses into indexing.

Glorp does not write a table's contents out as source either. Portable code reads them from where they are.

## 1. Describe it

Find the address, the size of an element and how many there are, with an emulator's memory viewer or debugger. Glorp finds none of these.

`game.yaml` from [Lift a variable](lift-variable.md) already has `scores`, four 32 bit numbers. `costs.yaml` adds a table of four bytes in the executable:

```yaml
include: [game.yaml]
variables:
    -   {name: costs, namespace: main, address: 0x80010480, length: 4, type: 'UInt8[4]', readonly: true}
bodies:
    -   file: costs.glorp
patches:
    -   name: read a cost
        what: main::take_third
        to: costs::take_third
```

`type` makes it an [array](../../reference/files/variables.md#structs-and-arrays), and `length` is the whole of it in bytes. Do not mark a table's bytes as free.

## 2. Index it

`costs.glorp`:

```glorp
import main

def take_third():
    main.best = main.scores[main.bonus] + UInt32(main.costs[main.bonus])
```

```powershell
glorp apply costs.yaml -g GAME.EXE -o out
```

```text
applied: costs: read a cost (usa), in free space graded certain
wrote out
```

The index is [not checked while the game runs](../../why/language-data.md#why-is-an-index-not-checked-while-running).

## What decoding gives

The made-up game's `take_third` copies the third score to `best`:

```powershell
glorp decode game.yaml main::take_third -g GAME.EXE --portable
```

```glorp
# from psx 0x80010200 to 0x80010218
def take_third():
    asm.lui(reg.t0, 0x8002)
    asm.lw(reg.t1, offset(0x18, reg.t0))
    asm.sll(reg.zero, reg.zero, 0)
    asm.sw(reg.t1, offset(0x20, reg.t0))
    asm.jr(reg.ra)
    asm.sll(reg.zero, reg.zero, 0)
```

`0x80020018` is `scores[2]`, and you have to work that out yourself.
