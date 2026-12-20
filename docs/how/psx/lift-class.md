---
description: Describe a structure of a PlayStation game as a class, and give it methods.
---

# Lift a class with methods

A game holds no classes. It holds fields in memory and functions that change them. You name the fields, and write the class and its methods by hand. `decode` shows you what to put in them.

This works for one structure at a fixed address. Code that reaches many of them through a pointer, as games do with enemies, stays as instructions.

The names, addresses and bytes are made up. The made-up game here has a byte and a two byte number at `0x80020030`, and two functions, `heal` and `reward`, that add to them.

The class can also be written [in the project files](../../reference/files/classes.md), which says which game functions are its methods.

## 1. Write the class

`types.glorp`, with the fields in order. Use [`Pad`](../../reference/language/classes.md#fields-and-layout) for bytes you do not know. A field has to be aligned for its width.

```glorp
class Player:
    hp:UInt8
    pad:Pad(1)
    score:UInt16
```

## 2. Place it

`player.yaml`, where the variable's `type` is the class. It adds to the `game.yaml` of [Lift a variable](lift-variable.md):

```yaml
include: [game.yaml]
meta:
    regions:
        mainram:
            free:
                -   {start: 0x8001031C, end: 0x80010400, grade: certain,
                     evidence: zeros that nothing reads}
                -   {start: 0x8001041C, end: 0x80010440, grade: certain,
                     evidence: zeros that nothing reads}
sources:
    - .
variables:
    -   {name: player, namespace: main, address: 0x80020030, length: 4, type: 'types::Player'}
functions:
    -   {name: heal, namespace: main, address: 0x80010300, length: 0x1C}
    -   {name: reward, namespace: main, address: 0x80010400, length: 0x1C}
bodies:
    -   file: types.glorp
```

## 3. Decode the functions

```powershell
glorp decode player.yaml main::heal -g GAME.EXE --portable
glorp decode player.yaml main::reward -g GAME.EXE --portable
```

```glorp
import main

# from psx 0x80010300 to 0x8001031c
def heal():
    main.player.hp = main.player.hp + 5
```

```glorp
import main

# from psx 0x80010400 to 0x8001041c
def reward():
    main.player.score = main.player.score + 0x64
```

## 4. Turn them into methods

Change `types.glorp`, with `self` for `main.player`:

```glorp
class Player:
    hp:UInt8
    pad:Pad(1)
    score:UInt16

    def heal(self):
        self.hp = self.hp + 5

    def reward(self):
        self.score = self.score + 100
```

A patch cannot put a method at a game function's address. Write functions that call them, in `methods.glorp`:

```glorp
import main

def heal():
    main.player.heal()

def reward():
    main.player.reward()
```

## 5. Build

`methods.yaml`:

```yaml
include: [player.yaml]
bodies:
    -   file: methods.glorp
patches:
    -   name: heal through the method
        what: main::heal
        to: methods::heal
    -   name: reward through the method
        what: main::reward
        to: methods::reward
```

```powershell
glorp apply methods.yaml -g GAME.EXE -o out
```

```text
applied: methods: place types.Player_Player_heal (usa), in free space graded certain
applied: methods: place types.Player_Player_reward (usa), in free space graded certain
applied: methods: heal through the method (usa), in free space graded certain
applied: methods: reward through the method (usa), in free space graded certain
wrote out
```

Each method is placed in free space, and each game function now calls it. A function that only calls a method still takes 40 bytes, so it needs that much room. Run `out\GAME.EXE` in an emulator to see that it still behaves.
