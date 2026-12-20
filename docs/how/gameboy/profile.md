---
description: Add up the cycles of Game Boy functions and of their translation.
---

# Count the cycles of a function

Glorp has no profiler and measures nothing as a game runs. Its translator does report the cycles of each piece of code, before and after, from the processor manuals' tables.

Start with the project and `translate_game.py` from [Edit or replace a function](edit-function.md). `cycles.py`:

```python
"""
Print the cycles of each translated function, before and after.

    python cycles.py game.yaml game.gb
"""

import pathlib
import sys

import translate_game


def total(ranges) -> str:
    """Add up (fewest, most) pairs."""
    fewest = 0
    most = 0

    for low, high in ranges:
        fewest += low
        most = None if ((most is None) or (high is None)) else most + high

    return f"{fewest}" if (fewest == most) else f"{fewest} to {most}"


def main() -> None:
    """Translate, and add up what each rule reports."""
    rom = pathlib.Path(sys.argv[2]).read_bytes()

    for name, done in translate_game.translated(sys.argv[1], rom).items():
        source = total(run.source_cycles for run in done.runs)
        target = total(run.target_cycles for run in done.runs)
        print(f"{name}: Game Boy {source}, 65816 {target}")


if (__name__ == "__main__"):
    main()
```

```powershell
python cycles.py game.yaml game.gb
```

```text
game_main: Game Boy 108, 65816 27
add_life: Game Boy 52, 65816 16
cap_lives: Game Boy 72 to 76, 65816 39 to 41
heal: Game Boy 56, 65816 18
take_third: Game Boy 48, 65816 14
```

Read the numbers as a sum over the instructions written, not as the time a call takes:

- Each instruction counts once, so a loop's turns and a branch that skips code are not followed.
- Called functions and the runtime's routines are not in the caller's sum.
- The two columns are different units. The Game Boy's are clock ticks at single speed, and the 65816's are processor cycles.
