---
description: What helps when a PlayStation patch does not work.
---

# Debug code

Glorp has no debugger. Run the built file in an emulator that has one. Glorp helps you find what to look at.

## Check before building

`--dry-run` does everything but write, and reports the same errors, such as a [load delay or other hazard](replace-function.md#hazards) in `asm`.

```powershell
glorp apply rebuild.yaml -g GAME.EXE --dry-run
```

```text
applied: rebuild: rebuilt add_life (usa), in free space graded certain
dry run: nothing was written
```

`rebuild.yaml` is from [Lift a function](lift-function.md). `glorp status out` says what was done to a built folder.

## Read what was built

`show_built.py` prints the instructions at any address of an executable:

```python
"""
Print the instructions at an address of a PS-X EXE.
    python show_built.py GAME.EXE 0x80010100 0x80010124
"""
import pathlib, sys
from glorp.address import Address, AddressRange
from glorp import lexparse
from glorp.decoder import Decoder
from glorp.psx import platform

data = pathlib.Path(sys.argv[1]).read_bytes()
psx = platform.Platform()
(position, held), = psx.loaded(data)

def read(span):
    at = position + span.start.offset - held.start.offset
    return data[at:at + span.length]

span = AddressRange(psx.address(int(sys.argv[2], 16)), int(sys.argv[3], 16))
tree = lexparse.ast.AST()
tree.add_node(Decoder(psx.instruction_set, read).decode("built", span))
print(lexparse.Printer().print_tree(tree))
```

```powershell
python show_built.py out\GAME.EXE 0x80010100 0x80010124
```

After building `rebuild.yaml` into `out`:

```glorp
# from psx 0x80010100 to 0x80010124
def built():
    asm.lui(reg.at, 0x8002)
    asm.lbu(reg.v1, offset(0, reg.at))
    asm.sll(reg.zero, reg.zero, 0)
    asm.addiu(reg.v1, reg.v1, 1)
    asm.andi(reg.v1, reg.v1, 0xff)
    asm.lui(reg.at, 0x8002)
    asm.sb(reg.v1, offset(0, reg.at))
    asm.jr(reg.ra)
    asm.sll(reg.zero, reg.zero, 0)
```

## Leave a trace

Store a number in a variable you know is unused, at each point you want to see passed, and watch it in the emulator.

## Change a running game

`glorp.psx.live` can write new bytes into a running game from Python. It needs a stub patched into the game and a connection to your emulator that you write, as glorp ships none. It has not been run on a console or an emulator. See [Writing to a running PlayStation](../../internals/live-writes.md#writing-to-a-running-playstation).
