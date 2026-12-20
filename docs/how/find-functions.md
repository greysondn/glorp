---
description: Find the functions of a game's binary by following its calls.
---

# Find the functions in a binary

Glorp has no command for this. It does have the code follower that its checks use, and a script can ask it what is called.

What you get is a list of the functions reached by a call that says where it goes. It is a start on a map, not all of it.

You need glorp [installed](install.md), your own copy of the game, and a map with its header. `glorp identify GAME.sfc` prints the checksum block.

## Super NES

`game.yaml`:

```yaml
meta:
    game: made up
    platform: snes
    versions:
        usa:
            files:
                main: "0123456789abcdef0123456789abcdef01234567"
```

`find_functions.py`:

```python
"""
Write what a Super NES game is known to call, as map entries.

    python find_functions.py game.yaml GAME.sfc found.yaml
"""

import pathlib
import sys
from typing import Any

from glorp import jumps
from glorp.address import (
    Address,
    AddressRange,
)
from glorp.analysis import Analysis
from glorp.project import Project


def decoded(project:Project, code:jumps.KnownCode,
            here:Address) -> tuple[str, int]:
    """
    Decode a known instruction.

    Args:
        project: the project
        code: what following found
        here: where the instruction starts

    Returns:
        its mnemonic and its length
    """
    cpu:Any = project.platform.instruction_set
    size:int = cpu.longest
    held:bytes|None = None

    # Near the end of a bank there are fewer bytes than the longest takes.
    while (held is None):
        held = project.original.read(AddressRange(here, here.offset + size))
        size -= 1

    node, length = cpu.decode(held, here, code.state_at(here), lambda _: None)
    ret:tuple[str, int] = (node.mnemonic, length)

    return ret


def tabled(project:Project) -> set[Address]:
    """
    Read where the map's jump tables go.

    Args:
        project: the project

    Returns:
        each address a table holds
    """
    ret:set[Address] = set()
    width:int = project.platform.pointer_bytes

    for annotation in project.annotations:
        if (annotation["kind"] == "jump_table"):
            held:bytes = project.original.read(annotation["span"])

            for i in range(0, len(held), width):
                number:int = int.from_bytes(held[i:i + width], "little")
                ret.add(project.platform.address(number))

    return ret


def entries_of(project:Project, code:jumps.KnownCode,
               found:dict[Address, list[str]],
               mapped:set[Address]) -> str:
    """
    Write each function the map lacks, and the widths it is called with.

    Args:
        project: the project
        code: what following found
        found: each function's address and how it was found
        mapped: the addresses the map already names

    Returns:
        the file's text
    """
    starts:frozenset[Address] = code.starts()
    functions:list[str] = ["functions:"]
    widths:list[str] = ["annotations:"]

    for start in sorted(found, key=lambda address: address.offset):
        if (start not in mapped):
            # A guess: what runs on from here, up to the next function.
            here:Address = start

            while (
                (here in starts) and
                ((here == start) or (here not in found))
            ):
                here = here.plus(decoded(project, code, here)[1])

            functions.append(f"    # {', '.join(sorted(found[start]))}")
            functions.append(f"    -   name: sub_{start.offset:06x}")
            functions.append("        namespace: main")
            functions.append(f"        address: {start.offset:#x}")
            functions.append(f"        length: {here.offset - start.offset:#x}")

            # The widths it is entered with, which decode needs to be told.
            state:Any = code.state_at(start)

            if ((state.m is not None) and (state.x is not None)):
                widths.append(f"    -   address: {start.offset:#x}")
                widths.append("        kind: entry_state")
                widths.append(f"        state: {{m: {state.m}, x: {state.x}}}")

    ret:str = "\n".join(functions + widths) + "\n"

    return ret


def main() -> None:
    """
    Follow the code, and write what is called.
    """
    rom:bytes = pathlib.Path(sys.argv[2]).read_bytes()
    project:Project = Analysis(pathlib.Path(sys.argv[1]), [rom]).project
    vectors:dict[Address, str] = dict(project.platform.entries(rom))
    tables:set[Address] = tabled(project)
    mapped:set[Address] = set()

    for function in project.functions:
        if (function["found"] is not None):
            mapped.add(function["found"].start)

    # Follow from the vectors, the tables and what the map already names.
    code:jumps.KnownCode = jumps.KnownCode(
        project.platform.instruction_set,
        project.original.read,
        project.functions,
        project.annotations,
        project.entry_states,
        mapped | set(vectors) | tables,
    )
    starts:frozenset[Address] = code.starts()
    found:dict[Address, list[str]] = {}

    for address, name in vectors.items():
        if (address in starts):
            found[address] = [name]

    for address in tables:
        if (address in starts):
            found.setdefault(address, []).append("in a jump table")

    for source, target in code.references():
        mnemonic:str = decoded(project, code, source)[0]

        if ((mnemonic in ("jsr", "jsl")) and (target in starts)):
            found.setdefault(target, []).append(f"called at {source.offset:#x}")

    # Mode x does not write over a file that someone may have edited.
    with pathlib.Path(sys.argv[3]).open("x", encoding="utf-8") as stream:
        stream.write(entries_of(project, code, found, mapped))

    print(f"wrote {sys.argv[3]}")
    print(f"followed everything: {code.is_whole()}")

    for span in code.unfollowed():
        print(f"not all followed: the function at {span.start}")


# main guard
if (__name__ == "__main__"):
    main()
```

It follows the code from the cartridge's vectors (where the processor goes on an interrupt or reset), from jump tables the map declares and from functions the map already has.

```powershell
python find_functions.py game.yaml GAME.sfc found.yaml
```

On a made-up cartridge it writes, among others:

```yaml
functions:
    # called at 0x808005
    -   name: sub_808020
        namespace: main
        address: 0x808020
        length: 0x7
    # the native_nmi vector
    -   name: sub_808040
        namespace: main
        address: 0x808040
        length: 0xa
annotations:
    -   address: 0x808020
        kind: entry_state
        state: {m: 0, x: 0}
```

The `entry_state` entries say how wide the registers are where each function starts. Without them the bytes of a function cannot be read on their own.

Include the file in the map:

```yaml
include: [found.yaml]
```

Then decode a function to see whether it is one:

```powershell
glorp decode game.yaml main::sub_808020 -g GAME.sfc
```

### Read the result with suspicion

- Each `length` is a guess: the known instructions from the start up to the next function found. A function with data inside it comes out short, and code reached only by a jump may be counted with its neighbour.
- A function reached through a pointer or a table is missed. Declare the [jump table](../reference/files/annotations.md), with its `entry_state` where needed, and run again. Glorp reads tables of three byte addresses, and no narrower ones.
- `followed everything: False` means some way on was not followed: an indirect jump with no table, or bytes whose width is not known.
- The script will not write over a file. On a second run it lists only what the map does not have yet, so give it another name and keep the first.

## PlayStation

Instructions there are all four bytes long, so no following is needed: every word can be read. This lists where each `jal` (call) goes.

`find_calls.py`:

```python
"""
Print where a PlayStation executable's jal instructions go.

    python find_calls.py game.yaml GAME.EXE
"""

import pathlib
import sys
from typing import Any

from glorp.address import (
    Address,
    AddressRange,
)
from glorp.analysis import Analysis
from glorp.project import Project


def main() -> None:
    """
    Read every word of the executable, and list each place a jal goes.
    """
    data:bytes = pathlib.Path(sys.argv[2]).read_bytes()
    project:Project = Analysis(pathlib.Path(sys.argv[1]), [data]).project
    cpu:Any = project.platform.instruction_set
    spans:list[AddressRange] = []
    found:dict[Address, int] = {}

    for _, span in project.platform.loaded(data):
        spans.append(span)

    # Where the header says the program starts.
    for address, _ in project.platform.entries(data):
        found[address] = 0

    for source, target in cpu.direct_targets(spans, project.original.read):
        word:bytes = project.original.read(
            AddressRange(source, source.offset + 4),
        )
        node, _ = cpu.decode(word, source, cpu.initial_state(), lambda _: None)
        first:bytes|None = project.original.read(
            AddressRange(target, target.offset + 4),
        )

        # A call to outside the executable is not one of its functions.
        if ((node.mnemonic == "jal") and (first is not None)):
            found[target] = found.get(target, 0) + 1

    for address in sorted(found, key=lambda each: each.offset):
        print(f"{address.offset:#x}  called {found[address]} times")


# main guard
if (__name__ == "__main__"):
    main()
```

```powershell
python find_calls.py game.yaml GAME.EXE
```

The output, for a made-up executable:

```text
0x80100000  called 0 times
0x80100020  called 2 times
0x80100030  called 1 times
```

The first line is the entry the header names. The script gives no lengths. It misses calls through a register (`jalr`), and it lists a target for any data word that happens to read as a `jal`.

The names and lengths you keep go in the map's [`functions`](../reference/files/functions.md).
