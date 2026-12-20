---
description: Describe a structure of a Super NES game as a class, and give it methods.
---

# Lift a class with methods from a Super NES ROM

A ROM holds no classes. It holds fields in memory and functions that change them. Glorp can name the fields where you say they are. The class and its methods you write by hand, and `decode` shows you what to put in them.

You need your own copy of the ROM and glorp [installed](../install.md). The names, addresses and bytes here are made up. Read [Lift a function](lift-function.md) first: this uses its steps.

This works for one structure at a fixed address. Code that reaches many of them through X or Y, as games do with enemies, stays as instructions.

The class can also be written [in the project files](../../reference/files/classes.md), which says which game functions are its methods.

## 1. Find the structure

Find where it starts, and each field's place and size, with an emulator's memory viewer or debugger. Find the functions that change it too. Glorp finds none of these.

## 2. Write the class

`types.glorp`, with the fields in order. Fields are packed, so use [`Pad`](../../reference/language/classes.md#fields-and-layout) for bytes you do not know.

```glorp
class Player:
    hp:UInt8
    score:UInt16
```

## 3. Place it

`game.yaml`, where the variable's `type` is the class:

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
                -   {start: 0x80830E, end: 0x808400, grade: certain,
                     evidence: zeros that nothing reads}
                -   {start: 0x80870F, end: 0x808800, grade: certain,
                     evidence: zeros that nothing reads}
sources:
    - .
variables:
    -   {name: player, namespace: main, address: 0x7E0030, length: 3, type: 'types::Player'}
functions:
    -   {name: heal, namespace: main, address: 0x808300, length: 0x0E, convention: jsl}
    -   {name: reward, namespace: main, address: 0x808700, length: 0x0F, convention: jsl}
bodies:
    -   file: types.glorp
```

## 4. Decode the functions

```powershell
glorp decode game.yaml main::heal -g game.sfc --portable
glorp decode game.yaml main::reward -g game.sfc --portable
```

```glorp
import main

# from snes 0x808300 to 0x80830e
def heal():
    main.player.hp = main.player.hp + 5
```

```glorp
import main

# from snes 0x808700 to 0x80870f
def reward():
    main.player.score = main.player.score + 0x64
```

## 5. Turn them into methods

Add to the class in `types.glorp`, with `self` for `main.player`:

```glorp
class Player:
    hp:UInt8
    score:UInt16

    def heal(self):
        self.hp = self.hp + 5

    def reward(self):
        self.score = self.score + 100
```

A patch cannot put a method at a game function's address. Write a function that calls it, in `methods.glorp`:

```glorp
import main

def heal():
    main.player.heal()

def reward():
    main.player.reward()
```

## 6. Build it

Add to `game.yaml`:

```yaml
    -   file: methods.glorp
patches:
    -   name: heal through the method
        what: main::heal
        to: methods::heal
    -   name: reward through the method
        what: main::reward
        to: methods::reward
```

The first line goes under `bodies`.

```powershell
glorp apply game.yaml -g game.sfc -o out
```

```text
applied: game: place types.Player_Player_heal (usa), in free space graded certain
applied: game: place types.Player_Player_reward (usa), in free space graded certain
applied: game: heal through the method (usa), in free space graded certain
applied: game: reward through the method (usa), in free space graded certain
wrote out
```

Each method is placed in free space, and each game function now calls it. The code that called the game's functions does not change. Run `out\game.sfc` in an emulator to see that it still behaves.

For what classes can do, such as inheritance, see [Classes](../../reference/language/classes.md).
