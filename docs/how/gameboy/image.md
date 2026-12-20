---
description: Change the graphics of a translated Game Boy game by writing over its tiles.
---

# Replace a game's tiles

Sprites and backgrounds of a Game Boy game are made of tiles, squares of 8 by 8 dots in four shades. You can change what a [translated game](../../reference/machines/index.md#game-boy-on-the-super-nes) draws by writing your own tiles over the game's, in a copy of the cartridge. This does not draw a new sprite or show a picture of your own choosing: the game's code still decides what appears where.

It works for tiles stored uncompressed. Glorp does not find them, so use an emulator's tile viewer to learn what they look like and a hex editor to find their bytes. A tile is 16 bytes.

Start with the project and `translate_game.py` from [Edit or replace a function](edit-function.md). The offset here is made up.

## 1. Write the tile

`new_tile.py`:

```python
"""
Write a tile of your own over one of a cartridge's, into a copy.

    python new_tile.py game.gb 0x0300 copy.gb
"""

import pathlib
import sys

from glorp.machine import tiles

PICTURE:tuple[str, ...] = (
    "..3333..",
    ".3....3.",
    "3.3..3.3",
    "3......3",
    "3.3..3.3",
    "3..33..3",
    ".3....3.",
    "..3333..",
)


def main() -> None:
    """Encode the picture as the Game Boy stores a tile, and put it in."""
    rom = bytearray(pathlib.Path(sys.argv[1]).read_bytes())
    at = int(sys.argv[2], 0)
    rows = [[int(dot.replace(".", "0")) for dot in row] for row in PICTURE]
    tile = tiles.encode_tile(rows, tiles.GB_2BPP)
    rom[at:at + len(tile)] = tile
    pathlib.Path(sys.argv[3]).write_bytes(rom)
    print(f"{len(tile)} bytes at {at:#06x}: {tile.hex()}")


if (__name__ == "__main__"):
    main()
```

```powershell
python new_tile.py game.gb 0x0300 copy.gb
```

```text
16 bytes at 0x0300: 3c3c4242a5a58181a5a5999942423c3c
```

## 2. Build with the copy

The project knows the original by its checksum, so the script translates the original and puts the copy into the image. `build_copy.py`:

```python
"""
Translate the code of the original, and build the image round a changed copy.

    python build_copy.py game.yaml game.gb copy.gb out.sfc
"""

import pathlib
import sys

import translate_game
from glorp.gbc import build


def main() -> None:
    """Translate the original, and put the copy in the image."""
    original = pathlib.Path(sys.argv[2]).read_bytes()
    functions = [
        done.function
        for done in translate_game.translated(sys.argv[1], original).values()
    ]
    built = build.image(
        pathlib.Path(sys.argv[3]).read_bytes(), functions,
        translate_game.ENTRY, translate_game.BOARD, translate_game.TITLE,
    )
    pathlib.Path(sys.argv[4]).write_bytes(built.image)
    print(f"wrote {sys.argv[4]}")


if (__name__ == "__main__"):
    main()
```

```powershell
python build_copy.py game.yaml game.gb copy.gb copy.sfc
```

The image reads its data from the copy, so the game finds your tile where its own was. Look at it in an emulator.

The function that encodes tiles is in [`glorp.machine.tiles`](../../api/glorp.machine.tiles.md).
