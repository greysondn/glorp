"""
Tests for the Game Boy module: the header, memory and mappers.
"""

import pytest

from ... import context

gbc = context.glorp.gbc
isa = context.glorp.isa
header = gbc.header
CgbSupport = header.CgbSupport
RegionKind = context.glorp.machine.memory.RegionKind


def make_rom(
    size:int=0x8000,
    title:bytes=b"TESTGAME",
    cgb_flag:int=0x80,
    cartridge_type:int=0x19,
    rom_size_code:int=0x00,
) -> bytearray:
    """
    Make a ROM with a header, and no checksums yet.

    Args:
        size: the ROM's size in bytes
        title: the title bytes
        cgb_flag: the Color flag byte
        cartridge_type: the cartridge type byte
        rom_size_code: the ROM size byte

    Returns:
        the ROM
    """
    ret:bytearray = bytearray(size)
    ret[header.TITLE_START:header.TITLE_START + len(title)] = title
    ret[header.CGB_FLAG_OFFSET] = cgb_flag
    ret[header.TYPE_OFFSET] = cartridge_type
    ret[header.ROM_SIZE_OFFSET] = rom_size_code
    ret[header.VERSION_OFFSET] = 2

    return ret


def test_header_checksum_of_an_empty_header() -> None:
    """
    Checks the checksum of all zeros against the arithmetic: 25 bytes, each
    taking away one, from zero.
    """
    assert (header.header_checksum(bytes(0x150)) == (-25) & 0xFF)
    assert (header.header_checksum(bytes(0x150)) == 0xE7)


def test_header_checksum_counts_every_byte_once() -> None:
    """
    Checks that raising one header byte by one lowers the checksum by one.
    """
    data:bytearray = bytearray(0x150)
    base:int = header.header_checksum(bytes(data))

    data[header.VERSION_OFFSET] = 1

    assert (header.header_checksum(bytes(data)) == (base - 1) & 0xFF)


def test_write_checksums_makes_the_header_valid() -> None:
    """
    Checks that after writing, the header checks out, and the global
    checksum is the sum of every other byte.
    """
    rom:bytearray = make_rom()
    rom[0x200] = 0x55
    rom[0x7FFF] = 0x02

    header.write_checksums(rom)

    stored:int = int.from_bytes(
        rom[header.GLOBAL_CHECKSUM_OFFSET:header.GLOBAL_CHECKSUM_OFFSET + 2],
        "big",
    )
    others:int = (
        sum(rom[:header.GLOBAL_CHECKSUM_OFFSET]) +
        sum(rom[header.GLOBAL_CHECKSUM_OFFSET + 2:])
    )

    assert (header.parse_header(bytes(rom))["is_header_checksum_valid"])
    assert (stored == others & 0xFFFF)


def test_parse_header_reads_a_color_game() -> None:
    """
    Checks the fields of a Color game on an MBC5 board: dual mode, a 1 MB
    ROM of 64 banks.
    """
    rom:bytearray = make_rom(title=b"FROGGER", rom_size_code=0x05)
    rom[header.DESTINATION_OFFSET] = 1
    header.write_checksums(rom)

    parsed:header.GbHeader = header.parse_header(bytes(rom))

    assert (parsed["title"] == "FROGGER")
    assert (parsed["cgb_support"] == CgbSupport.DUAL)
    assert (parsed["cartridge_name"] == "MBC5")
    assert (parsed["rom_size"] == 0x100000)
    assert (parsed["rom_banks"] == 64)
    assert (parsed["version"] == 2)
    assert (not parsed["is_japan"])


def test_the_color_flag_values() -> None:
    """
    Checks the three meanings of the Color flag.
    """
    for flag, expected in (
        (0x00, CgbSupport.NONE),
        (0x80, CgbSupport.DUAL),
        (0xC0, CgbSupport.ONLY),
    ):
        rom:bytearray = make_rom(cgb_flag=flag)

        assert (header.parse_header(bytes(rom))["cgb_support"] == expected)


def test_a_short_rom_is_refused() -> None:
    """
    Checks that a ROM too short for a header raises.
    """
    with pytest.raises(ValueError):
        header.parse_header(bytes(0x100))


def test_echo_ram_mirrors_work_ram() -> None:
    """
    Checks that the Game Boy's echo RAM shows work RAM.
    """
    memory = gbc.memory.MEMORY_MAP

    assert (memory.canonical(0xE000) == 0xC000)
    assert (memory.canonical(0xFDFF) == 0xDDFF)
    assert (memory.region_at(0xFF40)["kind"] == RegionKind.REGISTERS)


def test_the_map_meets_end_to_start() -> None:
    """
    Checks that each region's end is the next one's start, and the last end
    is the size of the address space.
    """
    position:int = 0

    # Walk the map from address zero to its top.
    for region in gbc.memory.MEMORY_MAP.regions:
        assert (region["start"] == position)

        position = region["end"]

    assert (position == 0x10000)

def test_memory_registers() -> None:
    """
    Checks some register addresses against the hardware's, and that the
    Color's registers do not collide with the common ones.
    """
    memory = gbc.memory

    assert (memory.REGISTERS["LCDC"] == 0xFF40)
    assert (memory.REGISTERS["DMA"] == 0xFF46)
    assert (memory.COLOR_REGISTERS["BCPS"] == 0xFF68)
    assert (memory.COLOR_REGISTERS["SVBK"] == 0xFF70)

    common:set[int] = set(memory.REGISTERS.values())

    for address in memory.COLOR_REGISTERS.values():
        assert (address not in common)


def test_the_oam_dma_stub_is_ten_bytes_of_real_code() -> None:
    """
    Checks the sprite DMA routine games copy to high RAM by walking it with
    the instruction table: it should be six instructions that end exactly
    at its tenth byte, on a return.
    """
    stub:bytes = gbc.memory.OAM_DMA_STUB
    position:int = 0
    mnemonics:list[str] = []

    while (position < len(stub)):
        opcode:int = stub[position]
        mnemonics.append(isa.sm83.ISA.operation(opcode)["mnemonic"])
        position = position + isa.sm83.ISA.length_of(opcode)

    assert (position == 10)
    assert (mnemonics == ["ld", "ldh", "ld", "dec", "jr", "ret"])


def test_mappers_for_the_cartridge_types() -> None:
    """
    Checks that the type bytes of the common boards name their mappers.
    """
    mappers = gbc.mappers

    assert (mappers.MAPPERS[0x01]["name"] == "MBC1")
    assert (mappers.MAPPERS[0x13]["name"] == "MBC3")
    assert (mappers.MAPPERS[0x19]["name"] == "MBC5")


def test_mbc5_switches_the_rom_bank_at_0x2000() -> None:
    """
    Checks that MBC5's ROM bank write window is 0x2000 to 0x2FFF, the
    address games write bank numbers to.
    """
    # The second window is the low bits of the bank number.
    windows:list[gbc.mappers.MapperRegister] = gbc.mappers.MBC5["registers"]

    assert (windows[1]["start"] == 0x2000)
    assert (windows[1]["end"] == 0x3000)
    assert ("ROM bank" in windows[1]["meaning"])


def test_rom_offsets() -> None:
    """
    Checks the banks: the lower window is fixed, the upper is banked.
    """
    mappers = gbc.mappers

    assert (mappers.rom_offset(5, 0x3FFF) == 0x3FFF)
    assert (mappers.rom_offset(2, 0x4000) == 0x8000)
    assert (mappers.rom_offset(2, 0x7FFF) == 0xBFFF)

    with pytest.raises(ValueError):
        mappers.rom_offset(1, 0x8000)
