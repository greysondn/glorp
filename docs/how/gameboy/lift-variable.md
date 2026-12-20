---
description: Name a variable of a Game Boy game in the project, and see it by name in portable statements.
---

# Name a variable and lift it

Glorp reads Game Boy code and does not build it. A variable you name in the project (the data file that says what is where) shows by that name when a script turns the game's functions into text, including [portable code](../../reference/language/portable.md) (code tied to no processor).

You need your own copy of the cartridge and glorp [installed](../install.md). Run the scripts with the Python it is installed in. The names, addresses and bytes here are made up.

## 1. Describe the cartridge

`glorp identify game.gb` prints the checksum for `versions`. Ignore its line about where the file loads, as it does not know Game Boy cartridges.

A Game Boy game is an image with `platform: gb` in a project whose own platform is `snes`. `game.yaml`:

```yaml
meta:
    game: made up
    platform: snes
    versions:
        usa:
            files:
                main: "6d1c4f70cf5d061e8732c5ce19f08b601194af36"
    images:
        -   name: game
            file: main
            platform: gb
        -   name: target
            made: {size: 0x10000, fill: 0xFF, layout: HiROM}
variables:
    -   {name: lives, namespace: main, address: 0xC010, bank: game, length: 1, format: uint}
    -   {name: hp, namespace: main, address: 0xC021, bank: game, length: 1, format: uint}
    -   {name: scores, namespace: main, address: 0xC030, bank: game, length: 4, type: 'UInt8[4]'}
functions:
    -   {name: game_main, namespace: main, address: 0x0150, bank: 'game:0', length: 14}
    -   {name: add_life, namespace: main, address: 0x0200, bank: 'game:0', length: 8}
    -   {name: cap_lives, namespace: main, address: 0x0210, bank: 'game:0', length: 13}
    -   {name: heal, namespace: main, address: 0x0220, bank: 'game:0', length: 9}
    -   {name: take_third, namespace: main, address: 0x0230, bank: 'game:0', length: 7}
```

The function entries are there for the next steps. [Find the functions](find-functions.md) helps with their addresses.

## 2. Name the variable

Glorp does not find variables. Find the address and size with an emulator's memory viewer or debugger, then add an entry under `variables`.

| The variable is in | Write |
|---|---|
| work RAM, high RAM or cartridge RAM (`0x8000` and up) | `bank: game`, the image's name |
| a switched ROM bank | the bank too, such as `bank: 'game:1'` |

Always write `bank`. Without it the address is read as a Super NES address, with no warning, and the name never shows. A ROM variable in a switched bank is named in code from that bank, and not in code from bank 0.

`glorp list` refuses a project with a Game Boy image, and `glorp decode` does not find its Game Boy functions. Use a script.

## 3. Read it back

`lift.py` decodes one function and writes it as portable statements where it can:

```python
"""
Print a Game Boy function, as portable statements where glorp can.

    python lift.py game.yaml game.gb add_life
"""

import pathlib
import sys

from glorp import (
    decoder,
    lexparse,
    modules,
)
from glorp.analysis import Analysis


def main() -> None:
    """Decode one function of the image named game, and raise it."""
    rom = pathlib.Path(sys.argv[2]).read_bytes()
    project = Analysis(pathlib.Path(sys.argv[1]), [rom]).project
    processor = project.machines["game"].instruction_set
    wanted = f"main.{sys.argv[3]}"
    found = [
        each for each in project.source_functions["game"]
        if (each["symbol"] == wanted)
    ]

    if (len(found) == 0):
        raise SystemExit(f"the map has no function {sys.argv[3]}")

    body = decoder.Decoder(
        processor,
        project.original.read,
        project.names_by_address(),
        project.array_elements(),
    ).decode(sys.argv[3], found[0]["found"], "main")
    decoder.lift_jumps(body, processor)

    # How wide each variable and field is, in bits.
    widths = {
        each["symbol"]: each["span"].length * 8 for each in project.variables
    }

    for symbol, bits in project.field_variables().values():
        widths[symbol] = bits

    if (not decoder.raise_function(
        body,
        processor,
        widths,
        project.names_by_address(),
        project.array_variables(),
    )):
        print("# left as instructions")

    tree = lexparse.ast.AST()
    tree.add_node(body)
    tree.imports.extend(modules.imports_for(body, project.namespaces()))
    print(lexparse.Printer().print_tree(tree), end="")


if (__name__ == "__main__"):
    main()
```

```powershell
python lift.py game.yaml game.gb add_life
```

```glorp
import main

# from gb/game:0 0x200 to 0x208
def add_life():
    main.lives = main.lives + 1
```

Where the function cannot be written as portable statements, the variable is still named, as in `asm.ld(reg.a, absolute(main.lives))`.

## What you cannot do with the name

The name is for reading. Glorp builds no Game Boy code. Do not name a Game Boy variable in portable code of a Super NES build: glorp does not refuse it, and the built code reaches the Super NES address with the same number.

The printed text is made of the game's code, so it stays on your machine.
