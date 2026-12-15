"""
Tests for what glorp knows about the SNES: its header, address map and
registers.
"""

import pytest

from ... import context

snes = context.glorp.snes
header = snes.header
memory = snes.memory
registers = snes.registers

MapLayout = header.MapLayout
RegionKind = context.glorp.machine.memory.RegionKind

LOROM_START:int = header.HEADER_OFFSETS[MapLayout.LOROM]
HIROM_START:int = header.HEADER_OFFSETS[MapLayout.HIROM]


def make_image(size:int, start:int, map_mode:int) -> bytearray:
    """
    Make an image with a header that has a title and a mapping mode, and
    no checksum yet.

    Args:
        size: the image's size in bytes
        start: where the header starts
        map_mode: the mapping mode byte

    Returns:
        the image
    """
    ret:bytearray = bytearray(size)
    ret[start:start + 7] = b"TESTING"
    ret[start + 7:start + 21] = b" " * 14
    ret[start + 0x15] = map_mode
    ret[start + 0x17] = 0x0A

    return ret


def test_checksum_matches_a_hand_sum() -> None:
    """
    Checks the checksum against the sum worked out by hand: the bytes added
    up, plus 0x1FE for the complement and checksum taken as 0xFFFF and 0.
    """
    image:bytearray = make_image(0x80000, LOROM_START, 0x20)
    expected:int = (sum(image) + 0x1FE) & 0xFFFF

    assert (header.compute_checksum(bytes(image), MapLayout.LOROM) == expected)


def test_checksum_of_an_image_that_is_not_a_power_of_two() -> None:
    """
    Checks that a tail past a power of two counts as many times as it takes
    to fill a second one. Here 128 KB plus 32 KB: the tail counts four
    times.
    """
    image:bytearray = make_image(0x28000, LOROM_START, 0x20)
    image[-1] = 1

    # The header sum is the same as the plain image's, plus the tail's
    # byte counted three more times.
    expected:int = (sum(image) + 0x1FE + (3 * 1)) & 0xFFFF

    assert (header.compute_checksum(bytes(image), MapLayout.LOROM) == expected)


def test_a_tail_that_does_not_divide_is_refused() -> None:
    """
    Checks that an odd size whose tail cannot fill a power of two raises.
    """
    image:bytearray = make_image(0x20000 + 0x6000, LOROM_START, 0x20)

    with pytest.raises(ValueError):
        header.compute_checksum(bytes(image), MapLayout.LOROM)


def test_write_checksum_stores_the_pair() -> None:
    """
    Checks that the stored checksum and its complement add to 0xFFFF and the
    checksum is the computed one.
    """
    image:bytearray = make_image(0x80000, LOROM_START, 0x20)
    expected:int = header.compute_checksum(bytes(image), MapLayout.LOROM)

    header.write_checksum(image, MapLayout.LOROM)
    parsed:header.SnesHeader = header.parse_header(
        bytes(image),
        MapLayout.LOROM,
    )

    assert (parsed["checksum"] == expected)
    assert (parsed["checksum"] + parsed["checksum_complement"] == 0xFFFF)


def test_parse_header_reads_the_fields() -> None:
    """
    Checks the fields of a header: title, layout, speed and sizes.
    """
    image:bytearray = make_image(0x80000, LOROM_START, 0x30)
    image[LOROM_START + 0x18] = 0x03

    parsed:header.SnesHeader = header.parse_header(
        bytes(image),
        MapLayout.LOROM,
    )

    assert (parsed["title"] == "TESTING")
    assert (parsed["layout"] == MapLayout.LOROM)
    assert (parsed["is_fast"])
    assert (parsed["rom_size"] == 1024 << 0x0A)
    assert (parsed["sram_size"] == 8 * 1024)


def test_find_header_picks_lorom() -> None:
    """
    Checks that a LoROM image is recognised as one, though a HiROM header
    would also fit inside it.
    """
    image:bytearray = make_image(0x80000, LOROM_START, 0x20)
    header.write_checksum(image, MapLayout.LOROM)

    assert (header.find_header(bytes(image))["layout"] == MapLayout.LOROM)


def test_find_header_picks_hirom() -> None:
    """
    Checks that a HiROM image is recognised as one.
    """
    image:bytearray = make_image(0x100000, HIROM_START, 0x21)
    header.write_checksum(image, MapLayout.HIROM)

    assert (header.find_header(bytes(image))["layout"] == MapLayout.HIROM)


def test_find_header_sees_past_a_copier_header() -> None:
    """
    Checks that a 512 byte copier header is skipped.
    """
    image:bytearray = make_image(0x80000, LOROM_START, 0x20)
    header.write_checksum(image, MapLayout.LOROM)
    data:bytes = bytes(header.COPIER_HEADER_SIZE) + bytes(image)

    assert (header.copier_header_size(data) == 512)
    assert (header.copier_header_size(bytes(image)) == 0)
    assert (header.find_header(data)["title"] == "TESTING")


def test_find_header_refuses_an_image_with_no_header() -> None:
    """
    Checks that an image of zeros has no header that holds together.
    """
    with pytest.raises(ValueError):
        header.find_header(bytes(0x80000))


def test_read_vectors() -> None:
    """
    Checks that the reset vector is read from where the header puts it.
    """
    image:bytearray = make_image(0x80000, LOROM_START, 0x20)
    image[0x7FFC:0x7FFE] = (0x8000).to_bytes(2, "little")
    image[0x7FEA:0x7FEC] = (0x8123).to_bytes(2, "little")

    vectors:dict[str, int] = header.read_vectors(
        bytes(image),
        MapLayout.LOROM,
    )

    assert (vectors["emulation_reset"] == 0x8000)
    assert (vectors["native_nmi"] == 0x8123)


def test_lorom_addresses_to_offsets() -> None:
    """
    Checks LoROM: 32 KB of ROM in the top half of each bank, and the same
    again in the high banks.
    """
    lorom:MapLayout = MapLayout.LOROM

    assert (memory.rom_offset(0x008000, lorom) == 0x000000)
    assert (memory.rom_offset(0x018000, lorom) == 0x008000)
    assert (memory.rom_offset(0x00FFFF, lorom) == 0x007FFF)
    assert (memory.rom_offset(0x808000, lorom) == 0x000000)
    assert (memory.rom_offset(0x7DFFFF, lorom) == 0x3EFFFF)


def test_lorom_refuses_the_lower_half() -> None:
    """
    Checks that a LoROM address under 0x8000 is not ROM.
    """
    with pytest.raises(ValueError):
        memory.rom_offset(0x000000, MapLayout.LOROM)


def test_hirom_addresses_to_offsets() -> None:
    """
    Checks HiROM: whole banks from 0xC0, and the upper halves of the system
    banks.
    """
    hirom:MapLayout = MapLayout.HIROM

    assert (memory.rom_offset(0xC00000, hirom) == 0x000000)
    assert (memory.rom_offset(0xC10000, hirom) == 0x010000)
    assert (memory.rom_offset(0x008000, hirom) == 0x008000)
    assert (memory.rom_offset(0x3FFFFF, hirom) == 0x3FFFFF)
    assert (memory.rom_offset(0x400000, hirom) == 0x000000)


def test_offsets_come_back_to_the_same_offset() -> None:
    """
    Checks that address_of undoes rom_offset, on both layouts.
    """
    for layout in (MapLayout.LOROM, MapLayout.HIROM):
        for offset in (0x0000, 0x7FFF, 0x8000, 0x12345, 0x1FFFF):
            address:int = memory.address_of(offset, layout)

            assert (memory.rom_offset(address, layout) == offset)


def test_fast_mirrors_use_the_high_banks() -> None:
    """
    Checks that asking for the fast mirror sets the top bit of the bank.
    """
    assert (memory.address_of(0, MapLayout.LOROM) == 0x008000)
    assert (memory.address_of(0, MapLayout.LOROM, is_fast=True) == 0x808000)
    assert (memory.address_of(0x10000, MapLayout.HIROM) == 0xC10000)


def test_classify_the_system_areas() -> None:
    """
    Checks what the well known addresses are.
    """
    lorom:MapLayout = MapLayout.LOROM

    assert (memory.classify(0x7E0000, lorom) == (RegionKind.RAM, "work RAM"))
    assert (
        memory.classify(0x002100, lorom) ==
        (RegionKind.REGISTERS, "PPU registers")
    )
    assert (
        memory.classify(0x804200, lorom) ==
        (RegionKind.REGISTERS, "CPU registers")
    )
    assert (
        memory.classify(0x004300, lorom) ==
        (RegionKind.REGISTERS, "DMA registers")
    )
    assert (memory.classify(0x008000, lorom) == (RegionKind.ROM, "ROM"))


def test_classify_cartridge_ram() -> None:
    """
    Checks where the battery RAM is on each layout.
    """
    assert (
        memory.classify(0x700000, MapLayout.LOROM) ==
        (RegionKind.RAM, "cartridge RAM")
    )
    assert (
        memory.classify(0x206000, MapLayout.HIROM) ==
        (RegionKind.RAM, "cartridge RAM")
    )


def test_ppu_register_addresses() -> None:
    """
    Checks some register addresses against the hardware's.
    """
    assert (registers.PPU_REGISTERS["INIDISP"] == 0x2100)
    assert (registers.PPU_REGISTERS["VMDATAL"] == 0x2118)
    assert (registers.PPU_REGISTERS["CGDATA"] == 0x2122)
    assert (registers.CPU_REGISTERS["NMITIMEN"] == 0x4200)
    assert (registers.CPU_REGISTERS["MDMAEN"] == 0x420B)
    assert (registers.APU_PORTS["APUIO0"] == 0x2140)


def test_dma_registers_are_laid_out_by_channel() -> None:
    """
    Checks the DMA registers: sixteen bytes to a channel.
    """
    assert (registers.dma_register(0, "DMAP") == 0x4300)
    assert (registers.dma_register(0, "BBAD") == 0x4301)
    assert (registers.dma_register(1, "DMAP") == 0x4310)
    assert (registers.dma_register(7, "A1B") == 0x4374)


def test_a_dma_channel_that_does_not_exist_is_refused() -> None:
    """
    Checks that channel 8 and an unknown register name raise.
    """
    with pytest.raises(ValueError):
        registers.dma_register(8, "DMAP")

    with pytest.raises(ValueError):
        registers.dma_register(0, "NOPE")


def test_no_two_registers_share_an_address() -> None:
    """
    Checks that the tables do not give one address two names.
    """
    tables = [
        registers.PPU_REGISTERS,
        registers.APU_PORTS,
        registers.WORK_RAM_PORT,
        registers.CPU_REGISTERS,
    ]
    addresses:list[int] = []

    for table in tables:
        addresses.extend(table.values())

    assert (len(addresses) == len(set(addresses)))


def test_status_register_round_trips() -> None:
    """
    Checks that every flag survives being set from a byte and read back.
    """
    status:snes.ram.SnesProcessStatusRegister = (
        snes.ram.SnesProcessStatusRegister()
    )

    for value in (0x00, 0xFF, 0x20, 0x10, 0xA5):
        status.set(value)

        assert (status.get() == value)
