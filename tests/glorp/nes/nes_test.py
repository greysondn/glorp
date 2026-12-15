"""
Tests for the NES module: the file format, registers and mappers.
"""

import pytest

from ... import context

nes = context.glorp.nes
header = nes.header
Mirroring = header.Mirroring


def test_build_header_packs_the_flags() -> None:
    """
    Checks the bytes of a built header against the format's layout.
    """
    built:bytes = header.build_header(
        2,
        1,
        mapper=4,
        mirroring=Mirroring.VERTICAL,
        has_battery=True,
    )

    # Mapper 4 puts a 4 in the high nibble of byte 6. Vertical mirroring is
    # bit 0, battery bit 1.
    assert (built == b"NES\x1a" + bytes([2, 1, 0x43, 0x00]) + bytes(8))


def test_a_nrom_header_parses() -> None:
    """
    Checks a header of the shape a small NROM game has: one program bank,
    one character bank, vertical mirroring.
    """
    parsed:header.InesHeader = header.parse_header(
        b"NES\x1a\x01\x01\x01\x00" + bytes(8)
    )

    assert (parsed["prg_banks"] == 1)
    assert (parsed["chr_banks"] == 1)
    assert (parsed["mapper"] == 0)
    assert (parsed["mirroring"] == Mirroring.VERTICAL)
    assert (not parsed["has_battery"])
    assert (not parsed["is_nes2"])


def test_a_mapper_number_spans_two_bytes() -> None:
    """
    Checks that mapper 0x41 splits across byte 6 and byte 7 and joins again.
    """
    built:bytes = header.build_header(1, 1, mapper=0x41)

    assert (built[6] == 0x10)
    assert (built[7] == 0x40)
    assert (header.parse_header(built)["mapper"] == 0x41)


def test_four_screen_mirroring_wins_over_the_mirroring_bit() -> None:
    """
    Checks that the four screen bit takes priority.
    """
    built:bytes = header.build_header(
        1,
        1,
        mirroring=Mirroring.FOUR_SCREEN,
    )

    assert (header.parse_header(built)["mirroring"] == Mirroring.FOUR_SCREEN)


def test_nes2_adds_submapper_and_mapper_bits() -> None:
    """
    Checks the NES 2.0 additions: byte 8 holds a submapper and four more
    mapper bits.
    """
    data:bytearray = bytearray(header.build_header(1, 1, mapper=1))
    data[7] = data[7] | 0x08
    data[8] = 0x12

    parsed:header.InesHeader = header.parse_header(bytes(data))

    assert (parsed["is_nes2"])
    assert (parsed["submapper"] == 1)
    assert (parsed["mapper"] == 0x201)


def test_nes2_exponent_sizes_are_refused() -> None:
    """
    Checks that a NES 2.0 size in exponent form raises, rather than being
    read wrongly.
    """
    data:bytearray = bytearray(header.build_header(1, 1))
    data[7] = 0x08
    data[9] = 0x0F

    with pytest.raises(ValueError):
        header.parse_header(bytes(data))


def test_a_file_without_the_magic_is_refused() -> None:
    """
    Checks that a file that does not start with NES and 0x1A raises.
    """
    with pytest.raises(ValueError):
        header.parse_header(bytes(16))


def test_split_image_cuts_the_file() -> None:
    """
    Checks that a file splits into its header, program and character ROM.
    """
    program:bytes = bytes([0xAA]) * header.PRG_BANK_SIZE
    graphics:bytes = bytes([0xBB]) * header.CHR_BANK_SIZE
    data:bytes = header.build_header(1, 1) + program + graphics

    parsed, prg, chr_ = header.split_image(data)

    assert (parsed["prg_banks"] == 1)
    assert (prg == program)
    assert (chr_ == graphics)


def test_split_image_skips_a_trainer() -> None:
    """
    Checks that the 512 byte trainer is not counted as program.
    """
    built:bytearray = bytearray(header.build_header(1, 0))
    built[6] = built[6] | 0x04

    program:bytes = bytes([0xCC]) * header.PRG_BANK_SIZE
    data:bytes = bytes(built) + bytes(header.TRAINER_SIZE) + program

    parsed, prg, chr_ = header.split_image(data)

    assert (parsed["has_trainer"])
    assert (prg == program)
    assert (chr_ == b"")


def test_a_short_file_is_refused() -> None:
    """
    Checks that a file shorter than its header says raises.
    """
    data:bytes = header.build_header(1, 1) + bytes(100)

    with pytest.raises(ValueError):
        header.split_image(data)


def test_register_addresses() -> None:
    """
    Checks the addresses everyone knows.
    """
    memory = nes.memory

    assert (memory.PPU_REGISTERS["PPUCTRL"] == 0x2000)
    assert (memory.PPU_REGISTERS["PPUADDR"] == 0x2006)
    assert (memory.PPU_REGISTERS["PPUDATA"] == 0x2007)
    assert (memory.APU_REGISTERS["OAMDMA"] == 0x4014)
    assert (memory.APU_REGISTERS["JOY1"] == 0x4016)
    assert (memory.RESET_VECTOR == 0xFFFC)


def test_no_two_registers_share_an_address() -> None:
    """
    Checks that the register tables do not give one address two names.
    """
    memory = nes.memory
    addresses:list[int] = (
        list(memory.PPU_REGISTERS.values()) +
        list(memory.APU_REGISTERS.values())
    )

    assert (len(addresses) == len(set(addresses)))


def test_mapper_lookup() -> None:
    """
    Checks the mapper table: MMC3 has a scanline interrupt, NROM does not
    switch, and an unknown number raises.
    """
    mappers = nes.mappers

    assert (mappers.mapper_for(4)["name"] == "MMC3")
    assert (mappers.mapper_for(4)["has_irq"])
    assert (mappers.mapper_for(0)["prg_window"] == 0)

    with pytest.raises(ValueError):
        mappers.mapper_for(999)
