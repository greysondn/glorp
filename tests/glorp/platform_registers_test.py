"""
Tests of the registers, RAM ranges and bits the platforms other than the
SNES give: the NES and the Game Boy, which code is read from, and the
PlayStation and the SNES's sound processor, which are built for.

Every address is the machine's own, from its documentation.
"""

import pathlib
from typing import Any

import pytest

from .. import context

glorp = context.glorp

# Nothing else brings it in: it is for programs, not the command.
import glorp.analysis  # noqa: E402

LIBRARY:pathlib.Path = (
    pathlib.Path(__file__).resolve().parents[2] / "src" / "glorp" / "runtime"
)
"""
Where the files that ship with glorp are.
"""


def found(platform:Any) -> dict[str, tuple[int, int]]:
    """
    Read a platform's registers.

    Args:
        platform: the platform

    Returns:
        each register's address and length, by name
    """
    ret:dict[str, tuple[int, int]] = {}

    for each in platform.hardware():
        ret[each["name"]] = (each["address"], each["length"])

    return ret


def kinds(platform:Any) -> dict[str, tuple[int, int]]:
    """
    Read a platform's RAM ranges.

    Args:
        platform: the platform

    Returns:
        each word and where the first range that gives it starts, and how
        long that range is
    """
    ret:dict[str, tuple[int, int]] = {}

    for span, provides in platform.ram_ranges():
        for word in provides:
            ret.setdefault(word, (span.start.offset, span.length))

    return ret


def test_the_nes_names_its_registers_and_ram() -> None:
    """
    Checks the NES's registers by the manual's names, and that the stack
    page and program RAM are where the processor and the boards put them.
    """
    platform:Any = glorp.nes.platform.Platform()
    registers:dict[str, tuple[int, int]] = found(platform)
    ram:dict[str, tuple[int, int]] = kinds(platform)

    assert (registers["ppuctrl"] == (0x2000, 1))
    assert (registers["ppudata"] == (0x2007, 1))
    assert (registers["oamdma"] == (0x4014, 1))
    assert (registers["joy1"] == (0x4016, 1))
    assert (ram["zero_page"] == (0x0000, 0x100))
    assert (ram["stack_page"] == (0x0100, 0x100))
    assert (ram["cpu_ram"] == (0x0000, 0x100))
    assert (ram["prg_ram"] == (0x6000, 0x2000))


def test_the_game_boy_names_its_registers_and_ram() -> None:
    """
    Checks the Game Boy's registers, the one whose name is a word of the
    language, the wave RAM, and where each kind of RAM is.
    """
    platform:Any = glorp.gbc.platform.Platform()
    registers:dict[str, tuple[int, int]] = found(platform)
    ram:dict[str, tuple[int, int]] = kinds(platform)

    assert (registers["lcdc"] == (0xFF40, 1))
    assert (registers["interrupt_flags"] == (0xFF0F, 1))
    assert (registers["ie"] == (0xFFFF, 1))
    assert (registers["svbk"] == (0xFF70, 1))
    assert (registers["wave_ram"] == (0xFF30, 16))
    assert ("if" not in registers)
    assert (ram["high_ram"] == (0xFF80, 0x7F))
    assert (ram["wram"] == (0xC000, 0x2000))
    assert (ram["sram"] == (0xA000, 0x2000))


def test_the_playstation_names_its_registers_and_ram() -> None:
    """
    Checks the PlayStation's interrupt, DMA, timer, GPU and sound registers,
    and the scratchpad and main RAM.
    """
    platform:Any = glorp.psx.platform.Platform()
    registers:dict[str, tuple[int, int]] = found(platform)
    ram:dict[str, tuple[int, int]] = kinds(platform)

    assert (registers["i_stat"] == (0x1F801070, 4))
    assert (registers["i_mask"] == (0x1F801074, 4))
    assert (registers["dma_gpu_chcr"] == (0x1F8010A8, 4))
    assert (registers["dma_otc_madr"] == (0x1F8010E0, 4))
    assert (registers["timer1_mode"] == (0x1F801114, 2))
    assert (registers["gp0"] == (0x1F801810, 4))
    assert (registers["gpustat"] == (0x1F801814, 4))
    assert (registers["voice23_repeat"] == (0x1F801D7E, 2))
    assert (registers["spu_control"] == (0x1F801DAA, 2))
    assert (ram["scratchpad"] == (0x1F800000, 0x400))
    assert (ram["main_ram"] == (0x80000000, 0x10000))
    assert (ram["user_ram"] == (0x80010000, 0x1F0000))


def test_the_sound_processor_names_its_registers_and_ram() -> None:
    """
    Checks the sound processor's ports and timers, and its zero page, stack
    page and RAM.
    """
    platform:Any = glorp.snes.apu.Platform()
    registers:dict[str, tuple[int, int]] = found(platform)
    ram:dict[str, tuple[int, int]] = kinds(platform)

    assert (registers["control"] == (0xF1, 1))
    assert (registers["dsp_address"] == (0xF2, 1))
    assert (registers["cpu_io0"] == (0xF4, 1))
    assert (registers["timer2_out"] == (0xFF, 1))
    assert (ram["zero_page"] == (0x0000, 0xF0))
    assert (ram["stack_page"] == (0x0100, 0x100))
    assert (ram["apu_ram"] == (0x0000, 0xF0))


def test_a_sound_program_names_a_port_with_no_map(
    tmp_path:pathlib.Path,
) -> None:
    """
    Checks that a program for the sound processor reads a port by its name
    with nothing in the map: the direct address 0xF4 is in the bytes.
    """
    project:str = (
        "meta:\n    game: driver\n    platform: snes_apu\n" +
        "    versions:\n        built: {files: {}}\n" +
        "    images:\n        -   name: ram\n" +
        "            made: {size: 0x10000, fill: 0, layout: ram}\n" +
        "functions:\n    -   name: driver\n        address: 0x0200\n" +
        "        bank: ram\n        length: 0x10\n" +
        "        action: {type: replace, body: driver::driver}\n" +
        "bodies:\n    -   file: driver.glorp\n"
    )
    driver:str = (
        "def driver():\n    asm.mov(reg.a, direct(cpu_io0))\n" +
        "    asm.mov(direct(timer0_target), reg.a)\n"
    )
    path:pathlib.Path = tmp_path / "driver.yaml"
    texts:dict[pathlib.Path, str] = {
        path: project,
        tmp_path / "driver.glorp": driver,
    }
    analysis:Any = glorp.analysis.Analysis(path, [], texts=texts)
    built:bytearray = bytearray(0x10000)

    for run in analysis.build()["ram"]:
        built[run.offset:run.offset + len(run.data)] = run.data

    assert (bytes(built[0x200:0x204]) == bytes((0xE4, 0xF4, 0xC4, 0xFA)))


@pytest.mark.parametrize("library, names", [
    ("nes", ("PPUCTRL_NMI_ENABLE", "PPUMASK_SHOW_SPRITES", "BUTTON_START")),
    ("gbc", ("LCDC_LCD_ENABLE", "STAT_MODE", "INTERRUPT_VBLANK")),
    ("psx", ("INTERRUPT_VBLANK", "CHCR_START", "DMA_OTC", "GPUSTAT_READY_DMA")),
    ("snes_apu", ("CONTROL_TIMER0", "DSP_KEY_ON", "DSP_VOICE_PITCH_LOW")),
])
def test_each_library_of_bits_reads(library:str, names:tuple[str, ...]) -> None:
    """
    Checks that each library of bits is source that reads, and has the names a
    program imports.

    Args:
        library: the platform's folder
        names: some names it has
    """
    text:str = (LIBRARY / library / "bits.glorp").read_text(encoding="utf-8")
    tree:Any = glorp.lexparse.Parser().parse(
        glorp.lexparse.Lexer().tokenize(text),
        namespace=f"{library}.bits",
        main_isa="w65816",
    )
    held:set[str] = {constant.name for constant in tree.constants}

    for name in names:
        assert (name in held)


def test_a_playstation_program_writes_a_register_with_no_map(
    tmp_path:pathlib.Path,
) -> None:
    """
    Checks that a body that writes the interrupt mask by its name, with
    nothing in the map, runs on the trace and leaves the mask written.
    """
    from . import mips_trace
    from .portable import array_test

    source:str = (
        "def it() -> UInt32:\n    i_mask = 5\n    return i_mask\n"
    )
    game:bytes = array_test.built_with_struct(tmp_path, source)
    trace:mips_trace.Trace = array_test.ran(game, {})

    assert (("write", 0x1F801074, 4, 5) in trace.accesses)
