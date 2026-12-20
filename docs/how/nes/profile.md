---
description: Count the cycles of each instruction in a NES function with a script.
---

# Profile code

Glorp has no profiler and runs no NES code. It does know what each 6502 instruction costs, and a script can list them.

You need `game.yaml` with [the function named](find-functions.md). The bytes here are made up.

`cycles.py`:

```python
"""
Print what each instruction of a NES function costs.

    python cycles.py game.yaml game.nes main::sub_c020
"""

import pathlib
import sys

from glorp.address import AddressRange
from glorp.analysis import Analysis

map_path, nes_path, wanted = sys.argv[1:4]
project = Analysis(
    pathlib.Path(map_path), [pathlib.Path(nes_path).read_bytes()],
).project
cpu = project.machine_of("game").instruction_set
code = project.source_code("game")
for function in project.source_functions["game"]:
    if function["symbol"] == wanted.replace("::", "."):
        here = function["found"].start
        while here.offset < function["found"].end:
            held = project.original.read(
                AddressRange(here, min(here.offset + 3, 0x10000)),
            )
            state = code.state_at(here)
            node, length = cpu.decode(held, here, state, lambda _: None)
            fewest, most = cpu.cycles(node, state)
            said = f"{fewest}" if fewest == most else f"{fewest} to {most}"
            print(f"{here.offset:#06x}  {node.mnemonic}  {said}")
            here = here.plus(length)
```

```powershell
python cycles.py game.yaml game.nes main::sub_c020
```

```text
0xc020  inc  6
0xc023  lda  4
0xc026  cmp  2
0xc028  bcc  2 to 4
0xc02a  lda  2
0xc02c  sta  4
0xc02f  rts  6
```

A range is a cost that depends on what happens, such as whether a branch is taken. The script lists instructions and does not follow paths: how often each runs, loops included, is yours to work out. It does not count the functions a `jsr` calls, or time lost to DMA.
