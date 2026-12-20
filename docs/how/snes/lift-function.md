---
description: Turn a simple function of a Super NES ROM into portable code and build it back.
---

# Lift a function from a Super NES ROM

`glorp decode --portable` writes a function of your ROM as portable code (code tied to no processor). It does this for [simple functions only](#what-comes-out-as-portable-code). Any other comes out as 65816 instructions.

You need your own copy of the ROM and glorp [installed](../install.md). The names, addresses and bytes here are made up.

## 1. Find the function

Glorp has no command for this. Use an emulator's debugger or a disassembler, or [a script over glorp's code follower](find-functions.md). You need:

| Key | Is |
|---|---|
| `address` | where the first instruction is, such as `0x808000` |
| `length` | the bytes from there to just past the last `rts` or `rtl` |
| `convention` | `jsr` if it ends in `rts`, `jsl` if it ends in `rtl` |

A `length` that is too long decodes whatever follows as code. `convention` is needed to build a portable body back.

## 2. Describe it

`glorp identify game.sfc` prints the checksum for `versions`. This is `game.yaml`:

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
                -   {start: 0x80800E, end: 0x808100, grade: certain,
                     evidence: zeros that nothing reads}
                -   {start: 0x808211, end: 0x808300, grade: certain,
                     evidence: zeros that nothing reads}
variables:
    -   {name: lives, namespace: main, address: 0x7E0010, length: 1, format: uint}
functions:
    -   {name: add_life, namespace: main, address: 0x808000, length: 0x0E, convention: jsl}
    -   {name: cap_lives, namespace: main, address: 0x808200, length: 0x11, convention: jsl}
```

Each variable the function touches has to be [named](lift-variable.md). The two free regions start where the functions end, for [step 4](#4-build-it-back).

## 3. Decode it

Use `-o` and not `>`, as Windows PowerShell 5's `>` does not write UTF-8. `-o` does not overwrite a file.

```powershell
glorp decode game.yaml main::add_life -g game.sfc --portable -o add_life.glorp
glorp decode game.yaml main::cap_lives -g game.sfc --portable -o cap_lives.glorp
```

`add_life.glorp`:

```glorp
import main

# from snes 0x808000 to 0x80800e
def add_life():
    main.lives = main.lives + 1
```

`cap_lives.glorp`:

```glorp
import main

# from snes 0x808200 to 0x808211
def cap_lives():
    if (main.lives >= 9):
        main.lives = 9
```

The files are made of the game's code, so they stay on your machine.

## 4. Build it back

Add to `game.yaml`:

```yaml
bodies:
    -   file: add_life.glorp
    -   file: cap_lives.glorp
patches:
    -   name: rebuilt add_life
        what: main::add_life
        to: add_life::add_life
    -   name: rebuilt cap_lives
        what: main::cap_lives
        to: cap_lives::cap_lives
```

```powershell
glorp apply game.yaml -g game.sfc -o out
```

```text
applied: game: rebuilt add_life (usa), in free space graded certain
applied: game: rebuilt cap_lives (usa), in free space graded certain
wrote out
```

The portable body is usually longer than the original, and `apply` will not move it elsewhere. It needs free space directly after the function. Without the free regions above:

```text
glorp: error: tight: rebuilt add_life: add_life.add_life is 24 bytes and there is room for 14, so it is 10 bytes short. Room is the function and what is free directly after it, graded unreached or surer
```

A game rarely leaves that room, and zeros are not proof that it did. The [grade](../../reference/files/index.md#regions-and-free-space) is your statement of how sure you are.

The build leaves the header's checksum as it was.

## 5. Check the result

A portable body builds to the compiler's bytes, not the game's, so comparing files proves nothing about it. Run `out\game.sfc` in an emulator.

You can check the map exactly. In a copy of the project, decode without `--portable` and build that. Decode before you add `bodies` and `patches`, as a listed file has to exist.

```powershell
glorp decode game.yaml main::add_life -g game.sfc -o add_life.glorp
glorp decode game.yaml main::cap_lives -g game.sfc -o cap_lives.glorp
# now add bodies and patches
glorp apply game.yaml -g game.sfc -o out
fc.exe /b game.sfc out\game.sfc
```

```text
Comparing files game.sfc and OUT\GAME.SFC
FC: no differences encountered
```

## What comes out as portable code

All of the function has to be made of:

- copies and arithmetic on [named variables](lift-variable.md) and numbers, such as sums, `&`, `|`, `^` and shifts by one;
- compares and branches that form an `if` or a loop;
- the hand written multiply and divide loops of the 65816, which become `*`, `/` and `%`;
- `sep` and `rep`, and one `rts` or `rtl` at the end.

The function has to set its own register widths with `sep` or `rep`. One that relies on its caller's stays as instructions, even with an `entry_state` annotation.

Calls are not decoded as portable code, nor are indexed reads. One such instruction leaves the whole function as instructions:

```powershell
glorp decode game.yaml main::caller -g game.sfc --portable
```

```text
glorp: Not all of the function is sums and copies of variables, so it is left as instructions
```

You can still [edit the instructions](edit-function.md), or write the portable function yourself and patch it in as in step 4.
