---
description: Turn a simple NES function into portable code with a script.
---

# Lift a function

A script over glorp's decoder writes a simple NES function as portable code (code tied to no processor). Any other function comes out as 6502 instructions, with your names in them.

The result is for reading and reuse. Glorp builds no NES program, and portable code cannot run inside a [translated copy](replace-function.md).

You need `game.yaml` with [the functions](find-functions.md) and [the variables](lift-variable.md) named. The names, addresses and bytes here are made up.

## The script

`lift.py`:

```python
"""
Write one function of a NES program as portable code, where glorp can.

    python lift.py game.yaml game.nes main::sub_c020
"""

import pathlib
import sys

from glorp import decoder, lexparse, modules
from glorp.address import Address
from glorp.analysis import Analysis

WORK_RAM = 0x7E0000
RAM_SIZE = 0x800

map_path, nes_path, wanted = sys.argv[1:4]
project = Analysis(
    pathlib.Path(map_path), [pathlib.Path(nes_path).read_bytes()],
).project
cpu = project.machine_of("game").instruction_set


def in_game(named):
    """
    Put the names of work RAM where the NES program's code looks for them.

    A map with no bank: reads 0x0010 as the Super NES's 0x7E0010.

    Args:
        named: something by the address the map gives it

    Returns:
        the same by the NES program's addresses
    """
    moved = {}
    for address, what in named.items():
        low = address.offset - WORK_RAM
        if (address.bank is None) and (0 <= low < RAM_SIZE):
            address = Address("nes", "game", low)
        moved[address] = what

    return moved


names = in_game(project.names_by_address())
widths = {v["symbol"]: v["span"].length * 8 for v in project.variables}
for symbol, bits in project.field_variables().values():
    widths[symbol] = bits
for function in project.source_functions["game"]:
    if function["symbol"] == wanted.replace("::", "."):
        namespace, _, name = function["symbol"].rpartition(".")
        body = decoder.Decoder(
            cpu,
            project.original.read,
            names,
            in_game(project.array_elements()),
        ).decode(name, function["found"], namespace)
        decoder.lift_jumps(body, cpu)
        if not decoder.raise_function(
            body,
            cpu,
            widths,
            names,
            project.array_variables(),
            frozenset(widths),
        ):
            print("# not all of it can be said in portable code")
        tree = lexparse.ast.AST()
        tree.add_node(body)
        tree.imports.extend(modules.imports_for(body, project.namespaces()))
        print(lexparse.Printer().print_tree(tree))
```

```powershell
python lift.py game.yaml game.nes main::sub_c020
```

```glorp
import main

# from nes/game 0xc020 to 0xc030
def sub_c020():
    main.lives = main.lives + 1
    if (main.lives >= 9):
        main.lives = 9
```

A function it cannot say all of is left whole:

```powershell
python lift.py game.yaml game.nes main::sub_c050
```

```text
# not all of it can be said in portable code
import main

# from nes/game 0xc050 to 0xc05d
def sub_c050():
    asm.ldx(direct(main.lives))
    asm.lda(absolute_x(main.score_table))
    reg.a = reg.a + absolute(main.score)
    asm.sta(absolute(main.score))
    asm.rts()
```

The output is made of the game's code, so keep it on your machine.

## What comes out as portable code

All of the function has to be copies and simple arithmetic on named bytes, with compares and branches that form an `if` or a loop, and an `rts` at the end. One thing outside that, such as an access indexed by X or Y, leaves the whole function as instructions.
