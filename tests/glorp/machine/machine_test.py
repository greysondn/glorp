"""
Tests for the shared machine layer: memory maps, tiles and colour.
"""

import pytest

from ... import context

machine = context.glorp.machine
nes = context.glorp.nes

MemoryMap = machine.memory.MemoryMap
RegionKind = machine.memory.RegionKind
tiles = machine.tiles
color = machine.color


def test_overlapping_regions_are_refused() -> None:
    """
    Checks that a map whose regions overlap cannot be built.
    """
    # Build two regions that share an address.
    regions:list[machine.memory.MemoryRegion] = [
        {"name": "a", "start": 0, "end": 11, "kind": RegionKind.RAM},
        {"name": "b", "start": 10, "end": 20, "kind": RegionKind.RAM},
    ]

    # The map has to be refused.
    with pytest.raises(ValueError):
        MemoryMap("bad", regions)


def test_a_region_cannot_end_before_it_starts() -> None:
    """
    Checks that a backwards region cannot be built.
    """
    # Build one region that runs backwards.
    regions:list[machine.memory.MemoryRegion] = [
        {"name": "a", "start": 10, "end": 5, "kind": RegionKind.RAM},
    ]

    # It has to be refused.
    with pytest.raises(ValueError):
        MemoryMap("bad", regions)


def test_an_empty_region_is_refused() -> None:
    """
    Checks that a region whose end is its start, which holds nothing,
    cannot be built.
    """
    # Build one region with no addresses in it.
    regions:list[machine.memory.MemoryRegion] = [
        {"name": "a", "start": 10, "end": 10, "kind": RegionKind.RAM},
    ]

    # It has to be refused.
    with pytest.raises(ValueError):
        MemoryMap("bad", regions)

def test_a_region_stops_just_short_of_its_end() -> None:
    """
    Checks that an end is exclusive: two regions may meet at one number,
    and that number belongs to the second.
    """
    # Build two regions that meet.
    regions:list[machine.memory.MemoryRegion] = [
        {"name": "a", "start": 0, "end": 10, "kind": RegionKind.RAM},
        {"name": "b", "start": 10, "end": 20, "kind": RegionKind.RAM},
    ]
    memory_map:MemoryMap = MemoryMap("good", regions)

    # Each end is outside its own region.
    assert (memory_map.region_at(9)["name"] == "a")
    assert (memory_map.region_at(10)["name"] == "b")

    with pytest.raises(ValueError):
        memory_map.region_at(20)

def test_nes_maps_meet_end_to_start() -> None:
    """
    Checks that in both NES maps each region's end is the next one's start,
    and the last end is the size of the address space.
    """
    # Each map, with the size of its address space.
    spaces:list[tuple[MemoryMap, int]] = [
        (nes.memory.CPU_MAP, 0x10000),
        (nes.memory.PPU_MAP, 0x4000),
    ]

    # Walk each map from address zero to its top.
    for memory_map, size in spaces:
        position:int = 0

        for region in memory_map.regions:
            assert (region["start"] == position)

            position = region["end"]

        assert (position == size)

def test_nes_work_ram_mirrors() -> None:
    """
    Checks that the NES's 2 KB of work RAM repeats up to 0x1FFF.
    """
    cpu = nes.memory.CPU_MAP

    assert (cpu.canonical(0x0000) == 0x0000)
    assert (cpu.canonical(0x0800) == 0x0000)
    assert (cpu.canonical(0x1FFF) == 0x07FF)
    assert (cpu.is_same_byte(0x0001, 0x1001))
    assert (not cpu.is_same_byte(0x0001, 0x0002))


def test_nes_ppu_registers_repeat_every_eight_bytes() -> None:
    """
    Checks that the NES's PPU registers repeat from 0x2008 to 0x3FFF.
    """
    cpu = nes.memory.CPU_MAP

    assert (cpu.canonical(0x2008) == 0x2000)
    assert (cpu.canonical(0x200F) == 0x2007)
    assert (cpu.canonical(0x3FFF) == 0x2007)


def test_nes_ppu_nametable_and_palette_mirrors() -> None:
    """
    Checks the mirrors in the PPU's own address space.
    """
    ppu = nes.memory.PPU_MAP

    assert (ppu.canonical(0x3000) == 0x2000)
    assert (ppu.canonical(0x3EFF) == 0x2EFF)
    assert (ppu.canonical(0x3F20) == 0x3F00)
    assert (ppu.canonical(0x3FFF) == 0x3F1F)


def test_nes_cpu_map_has_no_gaps() -> None:
    """
    Checks that every CPU address is somewhere in the map.
    """
    cpu = nes.memory.CPU_MAP

    for address in (0x0000, 0x4017, 0x4018, 0x5FFF, 0x6000, 0xFFFF):
        assert (cpu.region_at(address) is not None)


def test_nes_tile_decodes_planes_separately() -> None:
    """
    Checks the NES layout: the low plane's 8 bytes, then the high plane's.
    """
    data:bytearray = bytearray(16)
    data[0] = 0b10000000
    data[8] = 0b01000000

    tile:list[list[int]] = tiles.decode_tile(bytes(data), tiles.NES_2BPP)

    assert (tile[0][0] == 1)
    assert (tile[0][1] == 2)
    assert (tile[0][2] == 0)
    assert (tile[1][0] == 0)


def test_game_boy_tile_decodes_planes_in_pairs() -> None:
    """
    Checks the Game Boy layout: each row's low byte, then its high byte.
    """
    data:bytearray = bytearray(16)
    data[0] = 0b10000000
    data[1] = 0b01000000
    data[2] = 0b00000001

    tile:list[list[int]] = tiles.decode_tile(bytes(data), tiles.GB_2BPP)

    assert (tile[0][0] == 1)
    assert (tile[0][1] == 2)
    assert (tile[1][7] == 1)


def test_snes_four_bit_tile_has_its_second_pair_after_the_first() -> None:
    """
    Checks that the SNES's planes 2 and 3 start 16 bytes in.
    """
    data:bytearray = bytearray(32)
    data[16] = 0b10000000
    data[17] = 0b10000000

    tile:list[list[int]] = tiles.decode_tile(bytes(data), tiles.SNES_4BPP)

    assert (tile[0][0] == 0b1100)


def test_tiles_round_trip() -> None:
    """
    Checks that encoding what was decoded gives the bytes back, in every
    format.
    """
    formats:list[tiles.TileFormat] = [
        tiles.NES_2BPP,
        tiles.GB_2BPP,
        tiles.SNES_2BPP,
        tiles.SNES_4BPP,
        tiles.SNES_8BPP,
    ]

    for tile_format in formats:
        size:int = tiles.tile_size(tile_format)
        data:bytes = bytes((index * 37 + 11) & 0xFF for index in range(size))

        decoded:list[list[int]] = tiles.decode_tile(data, tile_format)

        assert (tiles.encode_tile(decoded, tile_format) == data)


def test_tile_sizes() -> None:
    """
    Checks the byte size of each format.
    """
    assert (tiles.tile_size(tiles.NES_2BPP) == 16)
    assert (tiles.tile_size(tiles.SNES_4BPP) == 32)
    assert (tiles.tile_size(tiles.SNES_8BPP) == 64)


def test_a_pixel_too_big_for_the_format_is_refused() -> None:
    """
    Checks that a 2 bit tile cannot hold a pixel of 4.
    """
    tile:list[list[int]] = [[0] * 8 for _ in range(8)]
    tile[0][0] = 4

    with pytest.raises(ValueError):
        tiles.encode_tile(tile, tiles.GB_2BPP)


def test_a_tile_of_the_wrong_size_is_refused() -> None:
    """
    Checks that decoding the wrong number of bytes raises.
    """
    with pytest.raises(ValueError):
        tiles.decode_tile(bytes(15), tiles.NES_2BPP)


def test_bgr555_primaries() -> None:
    """
    Checks the 15 bit colour layout: red in the low bits, blue in the high.
    """
    assert (color.encode_bgr555(255, 0, 0) == 0x001F)
    assert (color.encode_bgr555(0, 255, 0) == 0x03E0)
    assert (color.encode_bgr555(0, 0, 255) == 0x7C00)
    assert (color.encode_bgr555(255, 255, 255) == 0x7FFF)


def test_bgr555_decodes_to_the_full_range() -> None:
    """
    Checks that 0 stays 0 and 31 becomes 255.
    """
    assert (color.decode_bgr555(0x0000) == (0, 0, 0))
    assert (color.decode_bgr555(0x7FFF) == (255, 255, 255))
    assert (color.decode_bgr555(0x001F) == (255, 0, 0))


def test_bgr555_bytes_are_little_endian() -> None:
    """
    Checks that a colour lays out low byte first, and reads back.
    """
    assert (color.to_bytes(0x7C00) == b"\x00\x7c")
    assert (color.from_bytes(b"\x00\x7c") == 0x7C00)


def test_a_channel_out_of_range_is_refused() -> None:
    """
    Checks that a channel over 255 raises.
    """
    with pytest.raises(ValueError):
        color.encode_bgr555(256, 0, 0)
