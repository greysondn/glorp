"""
Planar tile graphics, as the NES, Game Boy and SNES store them.

All three keep a tile as an 8 by 8 square of pixels, split into bit planes:
the lowest bit of every pixel together, then the next, and so on. The
leftmost pixel of a row is the top bit of its byte. What differs is how the
planes are laid out in the bytes, and that is all a format here records.
"""

from typing import TypedDict

TILE_SIZE:int = 8
"""
Pixels along each side of a tile.
"""


class TileFormat(TypedDict):
    """
    How one machine lays a tile's bit planes out in bytes.

    Keys:
        name: what the format is called
        planes: how many bit planes a pixel has, so a pixel has this many
                bits and a palette this many bits wide
        is_paired: False when each plane is stored whole, all eight rows,
                   one plane after another (the NES). True when planes go
                   in pairs and the two planes of a pair alternate row by
                   row (the Game Boy and the SNES).
    """

    name:str
    planes:int
    is_paired:bool


NES_2BPP:TileFormat = {
    "name": "NES 2 bits per pixel",
    "planes": 2,
    "is_paired": False,
}
"""
The NES's tile: 16 bytes. The first 8 are the low plane, the next 8 the
high plane.
"""

GB_2BPP:TileFormat = {
    "name": "Game Boy 2 bits per pixel",
    "planes": 2,
    "is_paired": True,
}
"""
The Game Boy's tile: 16 bytes, two to a row, low plane first.
"""

SNES_2BPP:TileFormat = {
    "name": "SNES 2 bits per pixel",
    "planes": 2,
    "is_paired": True,
}
"""
The SNES's 2 bit tile. It is the Game Boy's.
"""

SNES_4BPP:TileFormat = {
    "name": "SNES 4 bits per pixel",
    "planes": 4,
    "is_paired": True,
}
"""
The SNES's 4 bit tile: 32 bytes. Planes 0 and 1 interleave in the first 16,
planes 2 and 3 in the next 16.
"""

SNES_8BPP:TileFormat = {
    "name": "SNES 8 bits per pixel",
    "planes": 8,
    "is_paired": True,
}
"""
The SNES's 8 bit tile: 64 bytes, four pairs of planes in order.
"""

Tile = list[list[int]]
"""
A decoded tile: `tile[y][x]` is the pixel's palette index.
"""


def tile_size(tile_format:TileFormat) -> int:
    """
    Give how many bytes a tile takes in a format.

    Args:
        tile_format: the format

    Returns:
        the size in bytes
    """
    ret:int = TILE_SIZE * tile_format["planes"]

    return ret


def decode_tile(data:bytes, tile_format:TileFormat) -> Tile:
    """
    Turn a tile's bytes into pixels.

    Args:
        data: the tile's bytes, exactly one tile's worth
        tile_format: how the planes are laid out

    Returns:
        the pixels, row by row, each a palette index

    Raises:
        ValueError: when data is not exactly one tile
    """
    if (len(data) != tile_size(tile_format)):
        raise ValueError(
            f"{tile_format['name']}: a tile is {tile_size(tile_format)} " +
            f"bytes, got {len(data)}"
        )

    ret:Tile = []

    for y in range(TILE_SIZE):
        row:list[int] = []

        for x in range(TILE_SIZE):
            pixel:int = 0

            for plane in range(tile_format["planes"]):
                index:int = _byte_index(tile_format, plane, y)
                bit:int = (data[index] >> (7 - x)) & 1
                pixel = pixel | (bit << plane)

            row.append(pixel)

        ret.append(row)

    return ret


def encode_tile(tile:Tile, tile_format:TileFormat) -> bytes:
    """
    Turn a tile's pixels into bytes.

    Args:
        tile: the pixels, row by row, each a palette index
        tile_format: how the planes are laid out

    Returns:
        the tile's bytes

    Raises:
        ValueError: when the tile is not 8 by 8, or a pixel does not fit in
                    the format's planes
    """
    if ((len(tile) != TILE_SIZE) or (len(tile[0]) != TILE_SIZE)):
        raise ValueError("A tile is 8 pixels by 8")

    ret:bytearray = bytearray(tile_size(tile_format))
    limit:int = 1 << tile_format["planes"]

    for y in range(TILE_SIZE):
        for x in range(TILE_SIZE):
            pixel:int = tile[y][x]

            if ((pixel < 0) or (pixel >= limit)):
                raise ValueError(
                    f"{tile_format['name']}: pixel {pixel} does not fit"
                )

            for plane in range(tile_format["planes"]):
                index:int = _byte_index(tile_format, plane, y)
                bit:int = (pixel >> plane) & 1
                ret[index] = ret[index] | (bit << (7 - x))

    return bytes(ret)


def _byte_index(tile_format:TileFormat, plane:int, row:int) -> int:
    """
    Find the byte of a tile that holds one row of one plane.

    Args:
        tile_format: how the planes are laid out
        plane: the plane, 0 for the lowest bit of the pixel
        row: the row, 0 at the top

    Returns:
        the index into the tile's bytes
    """
    ret:int = 0

    if (tile_format["is_paired"]):
        # Pairs of planes take 16 bytes each, alternating by row.
        ret = ((plane // 2) * 16) + (row * 2) + (plane % 2)
    else:
        # Each plane takes 8 bytes, one a row.
        ret = (plane * TILE_SIZE) + row

    return ret
