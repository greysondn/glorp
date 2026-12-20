---
description: Name an array of a Game Boy game and see its elements by number.
---

# Lift an array

An array you declare in the project shows by name and index in lifted functions, where the code reads a fixed element. The array's contents are not written out, and glorp builds no Game Boy code.

Start with the project and `lift.py` from [Name a variable](lift-variable.md). Find the address, element size and count yourself, and give the entry a `type`. `length` is the whole array in bytes:

```yaml
    -   {name: scores, namespace: main, address: 0xC030, bank: game, length: 4, type: 'UInt8[4]'}
```

```powershell
python lift.py game.yaml game.gb take_third
```

```glorp
import main

# from gb/game:0 0x230 to 0x237
def take_third():
    main.lives = main.scores[2]
```

Elements have to be one byte. Code that walks the array through `hl`, as most loops do, stays as instructions, so write the portable version of such a loop yourself.
