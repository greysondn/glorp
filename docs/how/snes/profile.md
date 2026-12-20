---
description: Count the processor cycles of the instructions glorp built for a function.
---

# Profile code

Glorp has no profiler. To measure a running program, use an emulator's profiler or cycle counter, with [the addresses of your functions](debug.md#addresses-for-breakpoints).

Glorp does know what each 65816 instruction costs, so a script can add up one function's instructions. That compares two ways of writing something. It does not count how often a loop goes round, follow calls, or weigh slow memory.

You need glorp [installed](../install.md). This counts `add_up` from [the stack's program](stack.md), in a program of your own.

`count_cycles.py`:

```python
"""
Add up the cycles of each instruction of one function a build placed.

    python count_cycles.py project.yaml program.add_up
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


def main() -> None:
    """
    Build in memory, follow the function from its start, and add up.
    """
    analysis:Analysis = Analysis(pathlib.Path(sys.argv[1]), [])
    image:bytearray = bytearray(0x20000)

    for run in analysis.build()["rom"]:
        image[run.offset:run.offset + len(run.data)] = run.data

    symbols:dict[str, Address] = analysis.project.symbols
    start:Address = symbols[sys.argv[2]]

    # The function ends where the next name in ROM starts.
    after:list[int] = [
        each.offset for each in symbols.values() if each.offset > start.offset
    ]
    end:int = min(after, default=(start.offset | 0x7FFF) + 1)

    def read(span:AddressRange) -> bytes|None:
        # LoROM: 32 KB of the file in the upper half of each bank.
        at:int = ((span.start.offset >> 1) & 0x3F8000) | (span.start.offset & 0x7FFF)
        size:int = span.end - span.start.offset
        ret:bytes|None = None

        if ((span.start.offset & 0x8000) and (at + size <= len(image))):
            ret = bytes(image[at:at + size])

        return ret

    cpu:Any = analysis.project.platform.instruction_set
    code:jumps.KnownCode = jumps.KnownCode(cpu, read, [], [], {}, {start})
    fewest:int = 0
    most:int = 0

    for here in sorted(code.starts(), key=lambda each: each.offset):
        if (not (start.offset <= here.offset < end)):
            continue

        held:bytes = bytes(image[((here.offset >> 1) & 0x3F8000) | (here.offset & 0x7FFF):][:4])
        state:Any = code.state_at(here)
        node, _ = cpu.decode(held, here, state, lambda _: None)
        low, high = cpu.cycles(node, state)
        fewest += low

        # wai, stp and block moves have no most.
        if (high is None):
            raise SystemExit(f"{node.mnemonic} has no upper count")

        most += high
        print(f"{here.offset:06X}  {node.mnemonic:4} {low} to {high}")

    print(f"once through: {fewest} to {most} cycles")


# main guard
if (__name__ == "__main__"):
    main()
```

```powershell
python count_cycles.py project.yaml program.add_up
```

```text
80FF99  php  3 to 3
80FF9A  rep  3 to 3
80FF9C  phy  4 to 4
80FF9D  phx  4 to 4
80FF9E  pha  4 to 4
80FF9F  clc  2 to 2
80FFA0  lda  6 to 6
80FFA4  adc  3 to 3
80FFA7  sta  6 to 6
80FFAB  pla  5 to 5
80FFAC  plx  5 to 5
80FFAD  ply  5 to 5
80FFAE  plp  4 to 4
80FFAF  rtl  6 to 6
once through: 60 to 60 cycles
```

Of those 60, the sum itself is 17. The rest keeps the registers for the caller, which [`@free_registers`](../../reference/language/functions.md#decorators) turns off.
