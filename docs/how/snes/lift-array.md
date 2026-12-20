---
description: Name an array of a Super NES game and read its elements from portable code.
---

# Lift an array from a Super NES ROM

You can name an array in the map (the data file that says what is where), and use it from portable code (code tied to no processor). This works for an array in memory and for a table in the ROM.

The contents of a ROM table are not written out. Glorp has no command that turns its bytes into an array in source, and portable code reads them from where they are.

You need your own copy of the ROM and glorp [installed](../install.md). The names, addresses and bytes here are made up. Read [Lift a function](lift-function.md) first: this uses its steps.

## 1. Find it

You need the address, the size of an element and how many there are. Glorp finds none of these. Use an emulator's memory viewer or debugger, or a disassembler.

## 2. Describe it

```yaml
meta:
    game: made up
    platform: snes
    versions:
        usa:
            files:
                main: "529cae2cf86b7cd8ff93baf2d7cfe0cf8bed9494"
    regions:
        rom:
            free:
                -   {start: 0x80840B, end: 0x808500, grade: certain,
                     evidence: zeros that nothing reads}
                -   {start: 0x80880B, end: 0x808900, grade: certain,
                     evidence: zeros that nothing reads}
variables:
    -   {name: lives, namespace: main, address: 0x7E0010, length: 1, format: uint}
    -   {name: bonus, namespace: main, address: 0x7E0022, length: 1, format: uint}
    -   {name: scores, namespace: main, address: 0x7E0040, length: 4, type: 'UInt8[4]'}
    -   {name: costs, namespace: main, address: 0x818000, length: 4, type: 'UInt8[4]', readonly: true}
functions:
    -   {name: take_third, namespace: main, address: 0x808400, length: 0x0B, convention: jsl}
    -   {name: indexed, namespace: main, address: 0x808500, length: 0x0D, convention: jsl}
    -   {name: read_cost, namespace: main, address: 0x808800, length: 0x0B, convention: jsl}
```

`scores` is in memory and `costs` is a table in the ROM. `type` makes each an [array](../../reference/files/variables.md#structs-and-arrays), and `length` is the whole of it in bytes. Do not mark the table's bytes as free.

## 3. Decode what reads it

```powershell
glorp decode game.yaml main::take_third -g game.sfc --portable -o take_third.glorp
glorp decode game.yaml main::read_cost -g game.sfc --portable -o read_cost.glorp
```

```glorp
import main

# from snes 0x808400 to 0x80840b
def take_third():
    main.lives = main.scores[2]
```

```glorp
import main

# from snes 0x808800 to 0x80880b
def read_cost():
    main.lives = main.costs[2]
```

An element comes out by its number only where the code reads a fixed address. Code that indexes with X or Y stays as instructions:

```powershell
glorp decode game.yaml main::indexed -g game.sfc --portable
```

```glorp
import main

# from snes 0x808500 to 0x80850d
def indexed():
    asm.sep(imm8(0x30))
    asm.ldx(imm8(2))
    asm.lda(long_x(main.scores))
    asm.sta(long(main.lives))
    asm.rtl()
```

That is how most code walks an array, so for loops over one, expect to write the portable version yourself.

## 4. Build, and index it yourself

Add the bodies and patches:

```yaml
bodies:
    -   file: take_third.glorp
    -   file: read_cost.glorp
patches:
    -   name: rebuilt take_third
        what: main::take_third
        to: take_third::take_third
    -   name: rebuilt read_cost
        what: main::read_cost
        to: read_cost::read_cost
```

```powershell
glorp apply game.yaml -g game.sfc -o out
```

```text
applied: game: rebuilt take_third (usa), in free space graded certain
applied: game: rebuilt read_cost (usa), in free space graded certain
wrote out
```

Your own portable code can index the array with a variable. Edit `take_third.glorp`:

```glorp
import main

# from snes 0x808400 to 0x80840b
def take_third():
    main.lives = main.scores[main.bonus]
```

```powershell
glorp apply game.yaml -g game.sfc -o out_indexed
```

```text
applied: game: rebuilt take_third (usa), in free space graded certain
applied: game: rebuilt read_cost (usa), in free space graded certain
wrote out_indexed
```

The index is [not checked while the game runs](../../why/language-data.md#why-is-an-index-not-checked-while-running). Run the result in an emulator.
