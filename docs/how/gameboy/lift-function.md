---
description: Write a simple function of a Game Boy game as portable statements.
---

# Lift a function

A simple function of a Game Boy cartridge can be read back as [portable code](../../reference/language/portable.md). The result is text for reading and reuse. Glorp builds no Game Boy code, so it does not go back into the cartridge.

Start with the project and `lift.py` from [Name a variable](lift-variable.md). Each variable the function touches has to be named there, and each function needs its `address`, `bank` and `length` in bytes, up to just past its `ret`.

```powershell
python lift.py game.yaml game.gb cap_lives
```

```glorp
import main

# from gb/game:0 0x210 to 0x21d
def cap_lives():
    if (main.lives >= 9):
        main.lives = 9
```

A function that is not all of the kind glorp can raise comes out as SM83 instructions, with a first line that says so:

```powershell
python lift.py game.yaml game.gb game_main
```

```glorp
# left as instructions
# from gb/game:0 0x150 to 0x15e
def game_main():
    asm.call(absolute(0x200))
    asm.call(absolute(0x210))
    asm.call(absolute(0x220))
    asm.call(absolute(0x230))
    label at_15c
    goto at_15c
```

## What comes out as portable code

All of the function has to be made of:

- loads and stores of named variables one byte wide, through `a`;
- arithmetic on them with numbers and other such variables, and `inc` and `dec`;
- compares and branches that form an `if` or a loop;
- one `ret` at the end.

Calls, access through `hl`, `bc` or `de`, `ldh`, and indexes worked out at run time leave the whole function as instructions. [Raising](../../internals/raising.md#portable-statements) has the rules.
