---
description: Describe a structure of a Game Boy game as a class, and write its methods by hand.
---

# Lift a class with methods

A cartridge holds fields in memory and functions that change them. You write the class, place it where the fields are, and glorp names the fields in the functions it lifts. The methods you write by hand from what it prints. Glorp builds no Game Boy code, so the class is a description and does not go back into the game.

This works for one structure at a fixed address. Code that reaches structures through a register pair stays as instructions.

Start with the project and `lift.py` from [Name a variable](lift-variable.md).

## 1. Write the class

`types.glorp`, with the fields in order. Fields are packed, so name or [pad](../../reference/language/classes.md#fields-and-layout) the bytes you do not know.

```glorp
class Player:
    spare:UInt8
    hp:UInt8
```

## 2. Place it

In `game.yaml`, replace the `hp` variable with the structure, two bytes from `0xC020`:

```yaml
    -   {name: player, namespace: main, address: 0xC020, bank: game, length: 2, type: 'types::Player'}
```

and add at the end:

```yaml
sources:
    - .
bodies:
    -   file: types.glorp
```

## 3. Lift the functions

```powershell
python lift.py game.yaml game.gb heal
```

```glorp
import main

# from gb/game:0 0x220 to 0x229
def heal():
    main.player.hp = main.player.hp + 5
```

## 4. Turn them into methods

In `types.glorp`, with `self` for `main.player`:

```glorp
class Player:
    spare:UInt8
    hp:UInt8

    def heal(self):
        self.hp = self.hp + 5
```
