---
description: Name a variable of a Super NES game, and use it by name in portable code.
---

# Lift a variable from a Super NES ROM

A variable of a game is a stretch of its memory. Lifting one means naming it in the map (the data file that says what is where), so that decoded code and your own portable code (code tied to no processor) use the name.

The variable stays in the map. Declaring `lives:UInt8` in source does not lift it: a [variable of source](../../reference/language/variables-platforms.md#declarations) is new storage, at an address glorp picks.

You need your own copy of the ROM and glorp [installed](../install.md). The names, addresses and bytes here are made up.

## 1. Identify the ROM

```powershell
glorp identify game.sfc
```

```text
versions:
    <release>:
        files:
            "main": "529cae2cf86b7cd8ff93baf2d7cfe0cf8bed9494"
# game.sfc loads at snes 0x808000 to 0x810000
# game.sfc loads at snes 0x818000 to 0x820000
# game.sfc loads at apu 0x0 to 0x10000
```

## 2. Find the address

Glorp does not find variables. You have to know the address already, or find it with an emulator's memory viewer or debugger: change the thing on screen, and see which byte changed. You also need how many bytes it is.

If you know a function that uses it, decoding the function shows the address. Start `game.yaml` with the checksum and that function (see [Lift a function](lift-function.md) for `length` and `convention`):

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
                -   {start: 0x80810B, end: 0x808200, grade: certain,
                     evidence: zeros that nothing reads}
functions:
    -   {name: use_bonus, namespace: main, address: 0x808100, length: 0x0B, convention: jsl}
```

```powershell
glorp decode game.yaml main::use_bonus -g game.sfc
```

```glorp
# from snes 0x808100 to 0x80810b
def use_bonus():
    asm.sep(imm8(0x20))
    asm.lda(long(0x7e0022))
    asm.sta(long(0x7e0010))
    asm.rtl()
```

The [free region](../../reference/files/index.md#regions-and-free-space) is for step 5.

## 3. Name it

Add to `game.yaml`:

```yaml
variables:
    -   {name: lives, namespace: main, address: 0x7E0010, length: 1, format: uint}
    -   {name: bonus, namespace: main, address: 0x7E0022, length: 1, format: uint}
```

The keys are on [Variables and guards](../../reference/files/variables.md).

## 4. Read it back as portable code

```powershell
glorp decode game.yaml main::use_bonus -g game.sfc --portable -o use_bonus.glorp
```

`use_bonus.glorp` holds:

```glorp
import main

# from snes 0x808100 to 0x80810b
def use_bonus():
    main.lives = main.bonus
```

`main.lives` is now the variable's name in any body of the project.

## 5. Check that it builds

Add the file and a patch that puts it back:

```yaml
bodies:
    -   file: use_bonus.glorp
patches:
    -   name: rebuilt use_bonus
        what: main::use_bonus
        to: use_bonus::use_bonus
```

```powershell
glorp apply game.yaml -g game.sfc -o out
```

```text
applied: game: rebuilt use_bonus (usa), in free space graded certain
wrote out
```

The built bytes are the compiler's and are not the game's. Run `out\game.sfc` in an emulator to see that it still behaves.

## If the name does not appear

- **The function reaches it through the data bank**, as `asm.lda(absolute(0x10))`. Glorp cannot tell which bank that is. Say it with an [annotation](../../reference/files/annotations.md): `{address: 0x808140, kind: entry_state, state: {db: 0x7E}}`.
- **The sizes differ.** Portable code is decoded only where the variable is as wide as the register that reads it, one byte or two.
- **The output is still `asm`.** See [what can be decoded as portable](lift-function.md#what-comes-out-as-portable-code).
- **It is part of a structure or a list.** See [Lift a class](lift-class.md) or [Lift an array](lift-array.md).
