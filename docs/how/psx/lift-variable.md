---
description: Name a variable of a PlayStation game and use it from portable code.
---

# Lift a variable

A variable of a game is a stretch of its memory. Lifting one means naming it in the map (the data file that says what is where). Decoded code and your own portable code (code tied to no processor) then use the name.

You need your own copy of the game's executable and glorp [installed](../install.md). The names, addresses and bytes here are made up. The other PlayStation pages build on the `game.yaml` from this one.

## 1. Identify the executable

```powershell
glorp identify GAME.EXE
```

```text
versions:
    <release>:
        files:
            "main": "adb52f8ad11dd619b7a6307aa9ccccd6ffda1ce9"
# GAME.EXE loads at psx 0x80010000 to 0x80010800
# GAME.EXE loads at apu 0x0 to 0x1000
```

The `apu` line is the Super NES's sound processor, which would take any small file. Ignore it.

## 2. Find the address

Glorp does not find variables. Use an emulator's memory viewer or debugger: change the thing on screen and see which bytes changed. Note how many there are.

## 3. Name it

`game.yaml`:

```yaml
meta:
    game: made up
    platform: psx
    versions:
        usa:
            files:
                main: "adb52f8ad11dd619b7a6307aa9ccccd6ffda1ce9"
    regions:
        mainram:
            free:
                -   {start: 0x80010500, end: 0x80010800, grade: certain,
                     evidence: zeros that nothing reads}
                -   {start: 0x8001011C, end: 0x80010200, grade: certain,
                     evidence: zeros that nothing reads}
                -   {start: 0x80010218, end: 0x80010300, grade: certain,
                     evidence: zeros that nothing reads}
variables:
    -   {name: lives, namespace: main, address: 0x80020000, length: 1, format: uint}
    -   {name: bonus, namespace: main, address: 0x80020001, length: 1, format: uint}
    -   {name: scores, namespace: main, address: 0x80020010, length: 16, type: 'UInt32[4]'}
    -   {name: best, namespace: main, address: 0x80020020, length: 4, format: uint}
functions:
    -   {name: add_life, namespace: main, address: 0x80010100, length: 0x1C}
    -   {name: take_third, namespace: main, address: 0x80010200, length: 0x18}
```

`name` is your own words. `lives` is `main.lives` in source, and `game state` would be `game_state`. Add `symbol` to choose another. The keys are on [Variables and guards](../../reference/files/variables.md).

The [free regions](../../reference/files/index.md#regions-and-free-space) are where new code may go. The larger one is listed first: see [Replace a function](replace-function.md#if-it-says-already-written).

`glorp list game.yaml` prints both names of everything, starting with yours and going on to the machine's registers:

```text
made up (usa)
variables:
    lives = main.lives
    bonus = main.bonus
    scores = main.scores
    best = main.best
```

## 4. See the game's code use the name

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

## 5. Use it in your own code

`use_lives.glorp` replaces a function the game calls:

```glorp
import main

def take_third():
    if (main.lives < 9):
        main.best = main.best + UInt32(main.lives)
```

`use_lives.yaml`:

```yaml
include: [game.yaml]
bodies:
    -   file: use_lives.glorp
patches:
    -   name: use the lives
        what: main::take_third
        to: use_lives::take_third
```

```powershell
glorp apply use_lives.yaml -g GAME.EXE -o out
```

```text
applied: use_lives: use the lives (usa), in free space graded certain
wrote out
```

A variable with `readonly: true` cannot be written: the build says `spawn table's guard says it is never written`.

Declaring `lives:UInt8` in source does not name the game's byte. It is [new storage](../../reference/language/variables-platforms.md#declarations), at an address glorp picks.

## If the name does not appear

Decoding leaves a function as MIPS instructions unless all of this holds:

- It runs straight through, with no branches.
- It ends in `jr ra` with a no-op after it. A game that puts its last store there, as compilers often do, stays as instructions.
- It builds each address itself, with `lui`. An address reached through `gp` is not followed.
- The variable is 1, 2 or 4 bytes, the same as the load or store.
- It is not a [later element of an array](lift-array.md).

You can still write the portable function yourself, as in step 5.
