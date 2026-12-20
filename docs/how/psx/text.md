---
description: Display text on the PlayStation by drawing its pixels from portable code.
---

# Display text

Glorp has no text routine and no font. You can draw letters of your own a dot at a time. A script turns a word into the places of the dots, and your code sends each to the GPU. This suits a few short words. None of this has been run on a console or an emulator.

`make_text.py`:

```python
"""
Turn a word into dots.glorp: one GPU vertex word for each lit pixel.

    python make_text.py HI 32 64 dots.glorp
"""

import pathlib
import sys

# 3 by 5 letters, a row of three bits at a time. Add the ones you need.
FONT:dict[str, tuple[int, ...]] = {
    "H": (0b101, 0b101, 0b111, 0b101, 0b101),
    "I": (0b111, 0b010, 0b010, 0b010, 0b111),
}


def main() -> None:
    """
    Write the dots of the word, from the top left corner given.
    """
    word:str = sys.argv[1]
    left:int = int(sys.argv[2])
    top:int = int(sys.argv[3])
    dots:list[str] = []

    for place, letter in enumerate(word):
        for y, row in enumerate(FONT[letter]):
            for x in range(3):
                if (row & (0b100 >> x)):
                    across:int = left + place * 4 + x
                    dots.append(f"0x{((top + y) << 16) | across:08X}")

    pathlib.Path(sys.argv[4]).write_text(
        f"@constant()\nDOTS_LENGTH:UInt16 = {len(dots)}\n" +
        f"@constant()\nDOTS:UInt32[{len(dots)}] = [\n    " +
        ",\n    ".join(dots) + "\n]\n",
        encoding="utf-8",
    )
    print(f"wrote {sys.argv[4]}: {len(dots)} dots")


# main guard
if (__name__ == "__main__"):
    main()
```

```powershell
python make_text.py HI 32 64 dots.glorp
```

```text
wrote dots.glorp: 20 dots
```

`text.glorp`:

```glorp
from dots import DOTS, DOTS_LENGTH
from psx.bits import CHCR_START, GPUSTAT_READY_COMMAND

def take_third():
    for (i:UInt16 = 0; (i < DOTS_LENGTH); i = i + 1):
        while ((dma_gpu_chcr & CHCR_START) != 0):
            pass

        while ((gpustat & GPUSTAT_READY_COMMAND) == 0):
            pass

        # A white dot, then where it goes.
        gp0 = 0x68FFFFFF
        gp0 = DOTS[i]
```

`text.yaml`, on [Lift a variable](lift-variable.md):

```yaml
include: [glorp:psx/map.yaml, game.yaml]
sources:
    - .
bodies:
    -   file: text.glorp
patches:
    -   name: say hi
        what: main::take_third
        to: text::take_third
```

```powershell
glorp apply text.yaml -g GAME.EXE -o out
```

```text
applied: text: place dots.DOTS (usa), in free space graded certain
applied: text: say hi (usa), in free space graded certain
wrote out
```

As with a [sprite](sprite.md), call it after the game's own drawing. If the game has a text routine of its own, [calling that](use-function.md) is better.
