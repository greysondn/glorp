---
description: Put an image on the screen from portable code, on the Super NES.
---

# Add a picture

This puts a picture on the Super NES's screen from [portable code](../reference/language/portable.md), in a program of its own.

Glorp does not read image files. It has functions that encode [tiles](../api/glorp.machine.tiles.md) (the 8 by 8 squares the screen is drawn from) and [colours](../api/glorp.machine.color.md), and you write the script around them. The one below is enough for a still picture.

You need glorp [installed](install.md). Run the scripts with the Python it is installed in.

## 1. Make the picture

Save it as `logo.ppm`, in the binary PPM format (`P6`), which GIMP can export. The script wants:

- sides that are multiples of 8, at most 256 by 224
- at most 16 colours, counted after each channel is cut to 5 bits
- no comment lines in the file's header

## 2. Turn it into source

`make_art.py`:

```python
"""
Turn a P6 picture into art.glorp: tiles, map and palette for one background.

    python make_art.py logo.ppm art.glorp
"""

import pathlib
import sys

from glorp.machine import (
    color,
    tiles,
)

WIDEST:int = 256
"""
Pixels across the screen.
"""

TALLEST:int = 224
"""
Pixels down the screen.
"""

COLOURS:int = 16
"""
What one 4 bit background palette holds.
"""


def read_picture(path:pathlib.Path) -> tuple[int, int, list[int], list[int]]:
    """
    Read a picture as colour numbers.

    Args:
        path: a P6 file with no comment lines

    Returns:
        width, height, the 15 bit colours, and each pixel's place among them

    Raises:
        ValueError: when the picture is not one this can use
    """
    magic, across, down, most, pixels = path.read_bytes().split(maxsplit=4)
    width:int = int(across)
    height:int = int(down)

    if ((magic != b"P6") or (most != b"255")):
        raise ValueError("a P6 picture with a largest value of 255 is wanted")

    if (
        (width % tiles.TILE_SIZE) or (height % tiles.TILE_SIZE) or
        (width > WIDEST) or (height > TALLEST)
    ):
        raise ValueError("the sides are multiples of 8, at most 256 by 224")

    colours:list[int] = []
    dots:list[int] = []

    for i in range(0, width * height * 3, 3):
        colour:int = color.encode_bgr555(*pixels[i:i + 3])

        if (colour not in colours):
            colours.append(colour)

        dots.append(colours.index(colour))

    if (len(colours) > COLOURS):
        raise ValueError(f"{len(colours)} colours, and a palette holds 16")

    ret:tuple[int, int, list[int], list[int]] = (width, height, colours, dots)

    return ret


def cut(width:int, height:int,
        dots:list[int]) -> tuple[list[bytes], list[int]]:
    """
    Cut the picture into tiles, and lay them out on the background's map.

    Args:
        width: pixels across
        height: pixels down
        dots: each pixel's colour number

    Returns:
        the tiles, each kept once, and the map's 32 by 32 tile numbers
    """
    # Tile 0 is blank, for the screen around the picture.
    kept:list[bytes] = [bytes(tiles.tile_size(tiles.SNES_4BPP))]
    screen:list[int] = [0] * (32 * 32)

    for y in range(height // 8):
        for x in range(width // 8):
            square:list[list[int]] = []

            for row in range(y * 8, y * 8 + 8):
                start:int = row * width + x * 8
                square.append(dots[start:start + 8])

            tile:bytes = tiles.encode_tile(square, tiles.SNES_4BPP)

            if (tile not in kept):
                kept.append(tile)

            screen[y * 32 + x] = kept.index(tile)

    ret:tuple[list[bytes], list[int]] = (kept, screen)

    return ret


def table(name:str, kind:str, values:list[int]) -> str:
    """
    Write numbers as a constant array of glorp.

    Args:
        name: the constant's name
        kind: the elements' type
        values: the numbers

    Returns:
        the source, after a constant that holds the length
    """
    lines:list[str] = []

    for i in range(0, len(values), 8):
        row:list[str] = [f"0x{value:X}" for value in values[i:i + 8]]
        lines.append("    " + ", ".join(row))

    ret:str = (
        f"@constant()\n{name}_LENGTH:UInt16 = {len(values)}\n" +
        f"@constant()\n{name}:{kind}[{len(values)}] = [\n" +
        ",\n".join(lines) + "\n]\n"
    )

    return ret


def main() -> None:
    """
    Read the picture and write the module.
    """
    width, height, colours, dots = read_picture(pathlib.Path(sys.argv[1]))
    kept, screen = cut(width, height, dots)
    stored:bytes = b"".join(kept)
    words:list[int] = []
    palette:list[int] = []

    # The video RAM port takes a word, low byte first.
    for i in range(0, len(stored), 2):
        words.append(int.from_bytes(stored[i:i + 2], "little"))

    # The colour port takes a byte at a time, low byte first.
    for colour in colours:
        palette.extend(color.to_bytes(colour))

    pathlib.Path(sys.argv[2]).write_text(
        table("TILES", "UInt16", words) +
        table("SCREEN", "UInt16", screen) +
        table("PALETTE", "UInt8", palette),
        encoding="utf-8",
    )
    print(f"wrote {sys.argv[2]}: {len(kept)} tiles, {len(colours)} colours")


# main guard
if (__name__ == "__main__"):
    main()
```

```powershell
python make_art.py logo.ppm art.glorp
```

`art.glorp` is three constant arrays and their lengths: the tiles, the map that says which tile goes where, and the palette. A tile that repeats is stored once.

## 3. Write the program

`picture.glorp`:

```glorp
from art import PALETTE, PALETTE_LENGTH, SCREEN, SCREEN_LENGTH
from art import TILES, TILES_LENGTH
from snes.bits import INIDISP_BLANK, TM_BG1, VMAIN_STEP_ON_HIGH
from snes.entry import SnesEntry

def show_picture():
    # Video RAM and palette RAM are written with the screen off.
    inidisp = INIDISP_BLANK

    # Mode 1, background 1: map at word 0, tiles at word 0x1000.
    bgmode = 1
    bg1sc = 0x00
    bg12nba = 0x01
    vmain = VMAIN_STEP_ON_HIGH

    vmadd = 0x0000

    for (i:UInt16 = 0; (i < SCREEN_LENGTH); i = i + 1):
        vmdata = SCREEN[i]

    vmadd = 0x1000

    for (i:UInt16 = 0; (i < TILES_LENGTH); i = i + 1):
        vmdata = TILES[i]

    cgadd = 0

    for (i:UInt16 = 0; (i < PALETTE_LENGTH); i = i + 1):
        cgdata = PALETTE[i]

    # Scroll to 0 across and -1 down, as the first line is not shown.
    bg1hofs = 0
    bg1hofs = 0
    bg1vofs = 0xFF
    bg1vofs = 0x03

    # No mosaic, colour math, windows or second screen.
    mosaic = 0
    cgwsel = 0
    cgadsub = 0
    tmw = 0
    ts = 0
    setini = 0

    tm = TM_BG1
    inidisp = 0x0F

class Main(SnesEntry):
    @static
    def emulation_reset():
        show_picture()

        label stop
        goto stop
```

The screen is off while video RAM is written, and on at the end. The loops copy a word or a byte at a time. That is fine with the screen off, and too slow to redraw a picture while it is showing.

## 4. Say where it goes

`project.yaml`:

```yaml
include: [glorp:snes/map.yaml]
meta:
    game: made up
    platform: snes
    versions:
        built: {files: {}}
    images:
        -   name: rom
            made: {size: 0x20000, fill: 0, layout: LoROM}
    regions:
        rom:
            free:
                -   {start: 0x808000, end: 0x80FFB0, bank: rom,
                    grade: certain, evidence: made empty}
                -   {start: 0x818000, end: 0x820000, bank: rom,
                    grade: certain, evidence: made empty}
bodies:
    -   file: picture.glorp
```

Each array has to fit in one bank. The second stretch of free space is there for a large picture.

## 5. Build

```powershell
glorp apply project.yaml -o out
```

The image is `out\rom.sfc`.

## 6. Add a header

Glorp writes the vectors into a made image, and no header. An emulator reads the header to find out what kind of cartridge it has, so without one it has to guess.

`add_header.py`:

```python
"""
Give a made 128 KB LoROM image a cartridge header and its checksum.

    python add_header.py out/rom.sfc
"""

import pathlib
import sys

from glorp.snes import header

TITLE_AT:int = 0x7FC0
"""
Where a LoROM header starts in the file.
"""


def main() -> None:
    """
    Write the title, the board and the checksum into the image.
    """
    path:pathlib.Path = pathlib.Path(sys.argv[1])
    image:bytearray = bytearray(path.read_bytes())

    image[TITLE_AT:TITLE_AT + 21] = b"MADE UP PICTURE".ljust(21)
    # LoROM, ROM only, 128 KB, no battery RAM, North America.
    image[TITLE_AT + 0x15:TITLE_AT + 0x1A] = bytes(
        (0x20, 0x00, 0x07, 0x00, 0x01),
    )
    header.write_checksum(image, header.MapLayout.LOROM)
    path.write_bytes(image)

    found:header.SnesHeader = header.find_header(bytes(image))
    print(f"{found['layout'].value}: {found['title']}")


# main guard
if (__name__ == "__main__"):
    main()
```

```powershell
python add_header.py out\rom.sfc
```

The script changes a file glorp wrote, so glorp will no longer apply to or report on that folder. Build into a new folder each time.

## In a game, or on another machine

- The program above sets up the whole screen for itself. In a game you are patching, the video RAM, palette and registers it writes are the game's, and you have to choose places and a moment that do not clash.
- The [PlayStation](platform-data.md#on-the-playstation)'s `gp0` and `gp1` can be written from portable code. Glorp has no encoder for its pictures.
- Glorp builds no programs for the NES or the Game Boy. Its NES tile functions convert a NES game's own tiles for [the NES runtime](../reference/machines/nes-on-snes.md).
