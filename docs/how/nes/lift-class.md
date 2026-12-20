---
description: Describe a NES structure as a class and lift accesses to its fields.
---

# Lift a class with methods

A ROM holds no classes. It holds fields in memory and functions that change them. Glorp can name the fields where you say they are. The class and its methods you write by hand.

This works for one structure at a fixed address. Code that reaches many of them through X or Y stays as instructions.

## 1. Write the class

`types.glorp`, with the fields in order. Fields are packed, so use [`Pad`](../../reference/language/classes.md#fields-and-layout) for bytes you do not know.

```glorp
class Player:
    hp:UInt8
    score:UInt16
```

## 2. Place it

```yaml
sources:
    - .
bodies:
    -   file: types.glorp
variables:
    -   {name: player, namespace: main, address: 0x0050, length: 3, type: 'types::Player'}
```

## 3. Lift the functions

Run [the lifting script](lift-function.md). Fields come out by name:

```glorp
import main

# from nes/game 0xc150 to 0xc158
def sub_c150():
    main.player.hp = main.player.hp + 5
```

The 6502 changes a two byte field a byte at a time, so this one stays as instructions:

```glorp
import main

# from nes/game 0xc160 to 0xc16a
def sub_c160():
    asm.lda(absolute(main.player.score))
    reg.a = reg.a + 0x64
    asm.sta(absolute(main.player.score))
    asm.rts()
```

## 4. Turn them into methods

With `self` for `main.player`:

```glorp
class Player:
    hp:UInt8
    score:UInt16

    def heal(self):
        self.hp = self.hp + 5
```

The method is a record of what the game does. Nothing builds it for the NES, and glorp does not check a method that nothing builds. A field that is not there goes unremarked.
