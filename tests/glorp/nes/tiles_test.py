"""
Tests of the pattern tables' conversion, on made-up tiles.
"""

import pytest

from ... import context

glorp = context.glorp

tiles = glorp.nes.tiles


def test_a_tile_has_its_planes_a_row_at_a_time() -> None:
    """
    A NES tile's first 8 bytes are one plane and the next 8 the other; the
    SNES's has a row's byte of each together.
    """
    chr_rom:bytearray = bytearray(tiles.CHR_BYTES)
    chr_rom[16:32] = bytes(range(0x10, 0x20))

    made:bytes = tiles.background(bytes(chr_rom))

    assert (len(made) == tiles.CHR_BYTES)
    assert (made[0:16] == bytes(16))

    for row in range(8):
        assert (made[16 + (2 * row)] == 0x10 + row)
        assert (made[16 + (2 * row) + 1] == 0x18 + row)


def test_a_sprite_tile_is_the_same_then_two_empty_planes() -> None:
    """
    The sprites have 4 bits a pixel: the 16 bytes, then 16 of zero.
    """
    chr_rom:bytearray = bytearray(tiles.CHR_BYTES)
    chr_rom[16:32] = bytes(range(0x10, 0x20))

    made:bytes = tiles.sprites(bytes(chr_rom))
    flat:bytes = tiles.background(bytes(chr_rom))

    assert (len(made) == 2 * tiles.CHR_BYTES)
    assert (made[32:48] == flat[16:32])
    assert (made[48:64] == bytes(16))
    assert (made[0:32] == bytes(32))


@pytest.mark.parametrize("size", [0, 0x1000, 0x4000])
def test_other_sizes_are_refused(size:int) -> None:
    """
    Only the NES's 8 KB is handled.
    """
    with pytest.raises(tiles.TilesError):
        tiles.background(bytes(size))

    with pytest.raises(tiles.TilesError):
        tiles.sprites(bytes(size))
