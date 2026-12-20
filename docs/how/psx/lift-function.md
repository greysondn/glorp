---
description: Turn a simple function of a PlayStation game into portable code and build it back.
---

# Lift a function

`glorp decode --portable` writes a function as portable code (code tied to no processor), for [simple functions only](lift-variable.md#if-the-name-does-not-appear). Any other comes out as MIPS instructions.

Start with the `game.yaml` from [Lift a variable](lift-variable.md), with each variable the function touches named. The function needs an `address` and a `length`, the bytes up to and including the instruction after the last `jr ra`. [Find the functions](find-functions.md) guesses them.

## 1. Decode it

Use `-o` and not `>`, as Windows PowerShell 5's `>` does not write UTF-8. `-o` does not overwrite a file.

```powershell
glorp decode game.yaml main::add_life -g GAME.EXE --portable -o add_life.glorp
```

`add_life.glorp`:

```glorp
import main

# from psx 0x80010100 to 0x8001011c
def add_life():
    main.lives = main.lives + 1
```

## 2. Build it back

`rebuild.yaml`:

```yaml
include: [game.yaml]
bodies:
    -   file: add_life.glorp
patches:
    -   name: rebuilt add_life
        what: main::add_life
        to: add_life::add_life
```

```powershell
glorp apply rebuild.yaml -g GAME.EXE -o out
```

```text
applied: rebuild: rebuilt add_life (usa), in free space graded certain
wrote out
```

The built code is the compiler's and not the game's. Here it is 36 bytes where the game had 28, so it needs the free space directly after the function. Without it, the build stops:

```text
glorp: error: rebuild: rebuilt add_life: add_life.add_life is 36 bytes and there is room for 28, so it is 8 bytes short. Room is the function and what is free directly after it, graded unreached or surer
```

A game rarely leaves that room. [Replace a function](replace-function.md) says what else there is.

## 3. Check it

Comparing files proves nothing about a portable body, as the bytes differ. [Read what was built](debug.md#read-what-was-built), then run `out\GAME.EXE` in an emulator.
