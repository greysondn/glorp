"""
The NES's pattern tables as the SNES draws them.

A NES tile is 16 bytes: the 8 rows of one bit plane, then the 8 rows of the
other. The SNES's tile with 2 bits a pixel is 16 bytes too, but a row's two
planes come together, a word a row; with 4 bits a pixel (the sprites) it is
those 16 bytes and then 16 of zero, the two planes the NES lacks.

The runtime's boot (`glorp:nes_snes`) sends these to the SNES by DMA, so a
project makes them when it makes the image, with these functions, and puts
them where the runtime's map says (`nes_bg_tiles`, `nes_sprite_tiles`).
"""

TILE_BYTES:int = 16
"""
Bytes in one of the NES's tiles, and in one 2 bit SNES tile.
"""

TILE_ROWS:int = 8
"""
Rows (and bytes of one plane) in a tile.
"""

CHR_BYTES:int = 0x2000
"""
Bytes in the NES's two pattern tables.
"""


class TilesError(Exception):
    """
    The pattern tables are not the size the NES has.
    """


def check(chr_rom:bytes) -> None:
    """
    Check the pattern tables' size.

    Args:
        chr_rom: the NES's 8 KB of pattern tables

    Raises:
        TilesError: when it is not 8 KB
    """
    if (len(chr_rom) != CHR_BYTES):
        raise TilesError(
            f"The pattern tables are {len(chr_rom)} bytes, not {CHR_BYTES}"
        )


def background(chr_rom:bytes) -> bytes:
    """
    The tiles for the backgrounds, 2 bits a pixel.

    Args:
        chr_rom: the NES's 8 KB of pattern tables

    Returns:
        the same number of bytes: each tile's rows a word of its two planes

    Raises:
        TilesError: when chr_rom is not 8 KB
    """
    check(chr_rom)

    ret:bytearray = bytearray()

    for start in range(0, CHR_BYTES, TILE_BYTES):
        for row in range(TILE_ROWS):
            ret.append(chr_rom[start + row])
            ret.append(chr_rom[start + TILE_ROWS + row])

    return bytes(ret)


def sprites(chr_rom:bytes) -> bytes:
    """
    The tiles for the sprites, 4 bits a pixel.

    Args:
        chr_rom: the NES's 8 KB of pattern tables

    Returns:
        twice the bytes: each tile as `background` has it, then 16 of zero

    Raises:
        TilesError: when chr_rom is not 8 KB
    """
    flat:bytes = background(chr_rom)
    ret:bytearray = bytearray()

    for start in range(0, CHR_BYTES, TILE_BYTES):
        ret.extend(flat[start:start + TILE_BYTES])
        ret.extend(bytes(TILE_BYTES))

    return bytes(ret)
