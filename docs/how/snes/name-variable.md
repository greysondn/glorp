---
description: Give a name to a variable of a Super NES game, and use it in your own code.
---

# Name a variable in the ROM

A name is an entry under `variables` in the map. It says where the value is and how many bytes it takes. A game's variables are in its RAM; the ROM is what reads them.

You need glorp [installed](../install.md) and the address, found with an emulator's memory viewer or debugger. [Lift a variable](lift-variable.md) has more on finding it. The names and addresses here are made up.

## 1. Name it

In the map:

```yaml
variables:
    -   name: player score
        namespace: main
        symbol: score
        address: 0x7E0010
        length: 2
        format: uint
    -   {name: hp, namespace: main, address: 0x7E0020, length: 1, format: uint}
```

`name` is for people. `symbol` is the name in source; without it glorp [works one out](../../reference/files/variables.md#names-in-source), here `player_score`.

```powershell
glorp list game.yaml -g game.sfc | Select-String "hp|score"
```

```text
    player score = main.score
    hp = main.hp
    main::add_score = main.add_score (use)
```

Decoded code now says `main.score` where it reaches that address.

## 2. Use it in your own code

In a body, `import main` and use the name as any variable:

```glorp
import main

def reset_score():
    main.score = 0
```

A patch puts that function where the game should run it, as in [Replace a function](replace-function.md).

A patch alone cannot set this variable, as it is in RAM, which is in no file:

```text
glorp: error: hp: full health: snes 0x7e0020 to 0x7e0021 is in no file, as RAM the game fills when it runs is not, so it cannot be built into files
```

A variable at an address in the ROM, such as a table of starting values, can be [patched](../../reference/files/patches.md) with no code.
