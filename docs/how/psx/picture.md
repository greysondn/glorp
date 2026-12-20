---
description: Put a picture from your own file into PlayStation video memory from portable code.
---

# Add a picture and show it

The picture goes into the program as numbers, and your code sends it to the GPU (the graphics processor), which copies it into video memory. Where that part of video memory is being shown, the picture appears.

Glorp names the GPU's registers and keeps every write, in order. It has no graphics routines and reads no image files. The script below makes the numbers, and the command words are from the hardware documentation. None of this has been run on a console or an emulator.

## 1. Make the picture

Save it as `logo.ppm`, in the binary PPM format (`P6`), with an even width, 255 as its largest value and no comment lines in its header. The GPU takes 15 bit colour, and pure black (0) is see-through when drawn as a [sprite](sprite.md).

## 2. Turn it into source

`make_art.py`:

```python
"""
Turn a P6 picture into art.glorp: its size and its pixels, two to a word.

    python make_art.py logo.ppm art.glorp
"""

import pathlib
import sys

from glorp.machine import color


def main() -> None:
    """
    Read the picture and write the module.

    Raises:
        ValueError: when the picture is not one this can use
    """
    # A P6 file with no comment lines in its header.
    held:bytes = pathlib.Path(sys.argv[1]).read_bytes()
    magic, across, down, most, pixels = held.split(maxsplit=4)
    width:int = int(across)
    height:int = int(down)

    if ((magic != b"P6") or (most != b"255") or (width % 2)):
        raise ValueError("wanted: a P6 picture, even width, largest value 255")

    colours:list[int] = []

    for i in range(0, width * height * 3, 3):
        # 15 bits, red lowest, as the GPU takes them.
        colours.append(color.encode_bgr555(*pixels[i:i + 3]))

    words:list[str] = []

    for i in range(0, len(colours), 2):
        words.append(f"0x{(colours[i + 1] << 16) | colours[i]:08X}")

    pathlib.Path(sys.argv[2]).write_text(
        f"@constant()\nSIZE:UInt32 = 0x{(height << 16) | width:08X}\n" +
        f"@constant()\nWORDS:UInt16 = {len(words)}\n" +
        f"@constant()\nPIXELS:UInt32[{len(words)}] = [\n    " +
        ",\n    ".join(words) + "\n]\n",
        encoding="utf-8",
    )
    print(f"wrote {sys.argv[2]}: {width} by {height}, {len(words)} words")


# main guard
if (__name__ == "__main__"):
    main()
```

```powershell
python make_art.py logo.ppm art.glorp
```

```text
wrote art.glorp: 8 by 8, 32 words
```

## 3. Send it

`picture.glorp` waits until the game is not sending anything and the GPU is ready, then copies the picture to x 16, y 32 of video memory:

```glorp
from art import PIXELS, SIZE, WORDS
from psx.bits import CHCR_START, GPUSTAT_READY_COMMAND

def take_third():
    while ((dma_gpu_chcr & CHCR_START) != 0):
        pass

    while ((gpustat & GPUSTAT_READY_COMMAND) == 0):
        pass

    # Copy to video memory: the command, where (x 16, y 32), how big.
    gp0 = 0xA0000000
    gp0 = 0x00200010
    gp0 = SIZE

    for (i:UInt16 = 0; (i < WORDS); i = i + 1):
        gp0 = PIXELS[i]
```

`picture.yaml`, on [Lift a variable](lift-variable.md):

```yaml
include: [glorp:psx/map.yaml, game.yaml]
sources:
    - .
bodies:
    -   file: picture.glorp
patches:
    -   name: show a picture
        what: main::take_third
        to: picture::take_third
```

```powershell
glorp apply picture.yaml -g GAME.EXE -o out
```

```text
applied: picture: place art.PIXELS (usa), in free space graded certain
applied: picture: show a picture (usa), in free space graded certain
wrote out
```

## What to watch for

- The pixels need free space in the executable, two bytes each. The made-up game has room for this 8 by 8 picture and not for a 64 by 64 one.
- Games usually draw into one part of video memory while showing another, and clear it each frame. Choose where and when you copy to suit.
