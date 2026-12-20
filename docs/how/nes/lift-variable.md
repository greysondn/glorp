---
description: Name a variable or table of a NES program, and see the name in lifted code.
---

# Name a variable and lift it

Name a variable in the map (the data file that says what is where), and [the lifting script](lift-function.md) writes the name in place of the number.

Set up `game.yaml` as on [Find the functions](find-functions.md). Glorp does not find variables. Find the address with an emulator's memory viewer or debugger, or by reading the code.

## Where to say it is

```yaml
variables:
    -   {name: lives, namespace: main, address: 0x0010, length: 1, format: uint}
    -   {name: score, namespace: main, address: 0x0030, length: 1, format: uint}
    -   {name: score table, namespace: main, address: 0xC080, bank: game, length: 4, type: 'UInt8[4]'}
```

| It is in | Write |
| --- | --- |
| work RAM, 0x0000 to 0x07FF | the address as the NES has it, with no `bank` |
| the cartridge's ROM | the address, and `bank: game` |

Work RAM takes no `bank` because RAM is in no image. Glorp reads such an address as the Super NES's low RAM, which has the same number, and the lifting script moves it back. `bank: game` on a RAM address is refused, as the cartridge does not load there.

A name with a space in it, such as `score table`, is `score_table` in source. The keys are on [Variables and guards](../../reference/files/variables.md).

## What the name does

With the script, a function that read `asm.inc(absolute(0x10))` comes out as:

```glorp
import main

# from nes/game 0xc020 to 0xc030
def sub_c020():
    main.lives = main.lives + 1
    if (main.lives >= 9):
        main.lives = 9
```

That is portable code (code tied to no processor) for a machine glorp builds no programs for. Nothing puts it back in the game. To change the game, see [Replace a function](replace-function.md).

A number of two bytes can be named, but the 6502 works on it a byte at a time, so arithmetic on it stays as instructions.
