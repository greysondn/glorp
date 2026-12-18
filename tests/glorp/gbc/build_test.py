"""
Tests of the whole image of a Game Boy program (M7c, step 13): its header
and vectors, where the cartridge file, the code and the sound driver are,
and a made-up program started from the image's own reset vector, with the
driver sent to a model of the chip and a sound write pumped to it by the IRQ
vector.

The program and every byte are invented, but for the sound driver, which is
snesai's, built from its source here.
"""

import pathlib
from typing import Any

import pytest

from ... import context
from . import console
from . import program_test

glorp = context.glorp

# Nothing else brings it in.
import glorp.analysis  # noqa: E402
build = glorp.gbc.build
header = glorp.snes.header
sound = glorp.gbc.sound

DRIVER:Any = build.Driver(
    [
        (0x0200, bytes(range(1, 40))),
        (0x1000, bytes((n * 7) & 0xFF for n in range(300))),
    ],
    0x0234,
)
"""
A made-up driver of two blocks.
"""

EXAMPLES:pathlib.Path = (
    pathlib.Path(__file__).parents[3] / "examples" / "snesai"
)
"""
snesai's ported sources.
"""


def made(driver:Any=None) -> Any:
    """
    Make a console of the made-up program.

    Args:
        driver: the sound driver, or None

    Returns:
        the console, not yet booted
    """
    rom:bytearray = bytearray(0x8000)
    program:bytes = program_test.PROGRAM
    rom[0x0150:0x0150 + len(program)] = program
    ret:Any = console.Console(program, bytes(rom), driver=driver)

    return ret


def test_the_header_says_what_the_image_is() -> None:
    """
    A HiROM image, slow, of a power of two size, that its own checksum
    agrees with, and whose title is the one given.
    """
    image:bytes = made(DRIVER).built.image
    found:Any = header.parse_header(image, header.MapLayout.HIROM)

    assert (found["title"] == "MADE UP")
    assert (found["layout"] == header.MapLayout.HIROM)
    assert (not found["is_fast"])
    assert (len(image) & (len(image) - 1) == 0)
    assert (found["rom_size"] == len(image))
    assert (found["checksum"] == header.compute_checksum(
        image, header.MapLayout.HIROM,
    ))
    assert (found["checksum_complement"] == found["checksum"] ^ 0xFFFF)
    assert (header.find_header(image)["layout"] == header.MapLayout.HIROM)


def test_the_vectors_go_to_the_routines() -> None:
    """
    The reset is the boot, the native vertical blank and IRQ are theirs, and
    every other stops.
    """
    built:Any = made(DRIVER).built
    vectors:dict[str, int] = header.read_vectors(
        built.image, header.MapLayout.HIROM,
    )
    where:dict[str, int] = built.where

    assert (vectors["emulation_reset"] == where["gb_boot"] & 0xFFFF)
    assert (vectors["native_nmi"] == where["gb_nmi"] & 0xFFFF)
    assert (vectors["native_irq"] == where["gb_irq"] & 0xFFFF)

    for name in ("native_cop", "native_brk", "native_abort",
                 "emulation_cop", "emulation_abort", "emulation_nmi",
                 "emulation_irq"):
        assert (vectors[name] == where["gb_fault"] & 0xFFFF)


def test_the_cartridge_and_the_table_are_where_the_routines_look() -> None:
    """
    The cartridge file starts at the base bank, the table of blocks at the
    start of the next bank before, with the blocks after it.
    """
    running:Any = made(DRIVER)
    image:bytes = running.built.image
    base:int = (build.BASE - build.CODE_BANK) * build.BANK_SIZE

    assert (image[base + 0x0150:base + 0x0155] == bytes.fromhex("3ee4e047"
                                                                "3e")[:5])
    table:bytes = build.table_of(DRIVER)

    assert (image[build.BANK_SIZE:build.BANK_SIZE + len(table)] == table)


def test_a_table_is_rows_an_end_the_entry_and_the_blocks() -> None:
    """
    Two rows of seven bytes with the blocks' sources in bank 0xC1 after the
    table, then seven zero bytes, the entry and the bytes.
    """
    table:bytes = build.table_of(DRIVER)
    head:int = 3 * 7 + 2

    assert (table[0:3] == (0xC10000 | head).to_bytes(3, "little"))
    assert (table[3:5] == (0x0200).to_bytes(2, "little"))
    assert (table[5:7] == (39).to_bytes(2, "little"))
    assert (table[7:10] == (0xC10000 | (head + 39)).to_bytes(3, "little"))
    assert (table[10:12] == (0x1000).to_bytes(2, "little"))
    assert (table[12:14] == (300).to_bytes(2, "little"))
    assert (table[14:21] == bytes(7))
    assert (table[21:23] == (0x0234).to_bytes(2, "little"))
    assert (table[head:] == DRIVER.blocks[0][1] + DRIVER.blocks[1][1])


def test_a_block_that_is_empty_or_too_big_is_refused() -> None:
    """
    A block is 1 to 65,535 bytes, and the whole fits a bank.
    """
    with pytest.raises(ValueError, match="1 to 65535"):
        build.table_of(build.Driver([(0, b"")], 0))

    with pytest.raises(ValueError, match="more than a bank"):
        build.table_of(build.Driver(
            [(0, b"\0" * 0xFFFF), (0, b"\0" * 10)], 0,
        ))


def test_the_image_boots_from_its_reset_vector() -> None:
    """
    Started where the header's reset says, with no driver, the boot runs to
    the program and the program draws its tile.
    """
    running:Any = made()
    running.boot()
    running.frame(400)

    assert (running.snes.vram[0] == 0x55AA)
    assert (running.built.table is None)


def test_the_driver_is_sent_at_boot_and_a_sound_write_is_pumped() -> None:
    """
    The chip's memory holds the blocks where they were told, it is told to
    run at the entry, and the program's sound write reaches its ports from
    the IRQ vector with the counter after the entry's low byte.
    """
    running:Any = made(DRIVER)
    running.boot()

    for address, held in DRIVER.blocks:
        assert (
            bytes(running.chip.memory[address + n] for n in range(len(held)))
            == held
        )

    assert (running.chip.entry == 0x0234)
    running.frame(400)
    running.irq()

    assert (running.chip.latch[0] == 0x12)
    assert (running.chip.latch[1] == 0xF3)
    assert (running.chip.latch[2] == 0x35)
    assert (running.snes.vram[0] == 0x55AA)


def driver_of_snesai() -> Any:
    """
    Build snesai's Game Boy sound driver from its ported source.

    Returns:
        the driver, one block to each run the build wrote
    """
    analysis:Any = glorp.analysis.Analysis(
        EXAMPLES / "gb_sound" / "project.yaml",
        [],
    )
    runs:list[Any] = analysis.build()["ram"]
    ret:Any = build.Driver(
        [(run.offset, bytes(run.data)) for run in runs],
        0x0200,
    )

    return ret


def test_snesais_driver_reaches_the_chip_as_built() -> None:
    """
    Every byte of the built driver, its tables and samples is in the chip's
    memory after the boot, at its own address.
    """
    driver:Any = driver_of_snesai()
    running:Any = made(driver)
    running.boot()

    for address, held in driver.blocks:
        assert (
            bytes(running.chip.memory[address + n] for n in range(len(held)))
            == held
        )

    assert (len(running.chip.memory) == sum(
        len(held) for _, held in driver.blocks
    ))
    assert (running.chip.entry == 0x0200)
    assert (len(driver.blocks) >= 3)


@pytest.mark.parametrize(("count", "message"), [
    (0xE400, "too big"),
    (0xF000, "bank"),
])
def test_code_past_the_header_or_the_bank_is_refused(
    count:int,
    message:str,
) -> None:
    """
    A program that ends in the header's space, or in no room in the bank,
    says so.

    Args:
        count: how many instructions it has
        message: what the error says
    """
    big:Any = glorp.gbc.emit.routine(
        "entry", [("nop",)] * count + [("rts",)],
    )

    with pytest.raises(ValueError, match=message):
        build.image(bytes(0x8000), [big], "entry", "none", "BIG")
