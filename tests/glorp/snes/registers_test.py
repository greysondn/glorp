"""
Tests of the registers the SNES platform gives every program as variables,
so that no map has to say where the picture chip or the DMA channels are.

Every address, name and byte is invented but for the chip's own.
"""

import pathlib
from typing import Any

import pytest

from ... import context

glorp = context.glorp

# Nothing else brings it in: it is for programs, not the command.
import glorp.analysis  # noqa: E402

MAP:str = """
meta:
    game: made up
    platform: snes
    versions:
        built: {{files: {{}}}}
    images:
        -   name: rom
            made: {{size: 0x10000, fill: 0, layout: HiROM}}
    regions:
        rom:
            free:
                -   {{start: 0xC08000, end: 0xC0F000, bank: rom,
                    grade: certain, evidence: made empty}}
{variables}
bodies:
    -   file: bodies.glorp
patches:
    -   {{name: start, vector: emulation_reset, bank: rom,
        to: 'bodies::entry'}}
"""
"""
A made image, and a reset body that touches the registers.
"""

BODIES:str = "def entry():\n    inidisp = 0x8F\n    vmadd = 0x1234\n    return\n"
"""
A body that names two registers it never declared.
"""


def built(folder:pathlib.Path, variables:str="", bodies:str=BODIES) -> bytes:
    """
    Build the project from memory.

    Args:
        folder: where the project says it is
        variables: a map's own variables, as a section of it
        bodies: the text of bodies.glorp

    Returns:
        the image, with what no run wrote as 0
    """
    path:pathlib.Path = folder / "game.yaml"
    texts:dict[pathlib.Path, str] = {
        path: MAP.format(variables=variables),
        folder / "bodies.glorp": bodies,
    }
    analysis:Any = glorp.analysis.Analysis(path, [], texts=texts)
    ret:bytearray = bytearray(0x10000)

    for run in analysis.build()["rom"]:
        ret[run.offset:run.offset + len(run.data)] = run.data

    return bytes(ret)


def test_registers_are_named_by_the_manual() -> None:
    """
    Checks the names, addresses and widths of a few registers, wider ones
    by their stem as well as by each byte.
    """
    found:dict[str, tuple[int, int]] = {}

    for name, address, length in glorp.snes.registers.variables():
        found[name] = (address, length)

    assert (found["inidisp"] == (0x2100, 1))
    assert (found["vmaddl"] == (0x2116, 1))
    assert (found["vmadd"] == (0x2116, 2))
    assert (found["wmadd"] == (0x2181, 3))
    assert (found["joy1"] == (0x4218, 2))
    assert (found["dmap3"] == (0x4330, 1))
    assert (found["a1t3"] == (0x4332, 2))
    assert (found["das7"] == (0x4375, 2))
    assert ("m7a" in found)


def test_a_program_names_registers_with_no_map(
    tmp_path:pathlib.Path,
) -> None:
    """
    Checks that a body writes the picture chip's registers with nothing in
    the map: a store to 0x2100 and one to 0x2116.
    """
    image:bytes = built(tmp_path)

    assert (bytes((0x00, 0x21)) in image)
    assert (bytes((0x16, 0x21)) in image)


def test_the_maps_own_variable_wins(tmp_path:pathlib.Path) -> None:
    """
    Checks that a map that gives a register another name and width is not
    in conflict with the platform's: its variable stands and the platform's
    over the same place is left out.
    """
    variables:str = (
        "variables:\n" +
        "    -   {name: vmadd, address: 0x002116, length: 1}\n"
    )
    bodies:str = "def entry():\n    vmadd = 5\n    return\n"
    image:bytes = built(tmp_path, variables=variables, bodies=bodies)

    assert (bytes((0x16, 0x21)) in image)


RAM:str = (
    "                -   {{start: 0x7E0000, end: 0x7E4000, grade: certain, " +
    "evidence: made, ram: true}}\n"
)
"""
Work RAM that a program of its own owns, for the map to say is free.
"""


def placed(folder:pathlib.Path, source:str) -> dict[str, int]:
    """
    Build a body file with variables and say where they went.

    Args:
        folder: where the project says it is
        source: the text of bodies.glorp

    Returns:
        each variable's address, by its name in source
    """
    path:pathlib.Path = folder / "game.yaml"
    marker:str = "evidence: made empty}}\n"
    text:str = MAP.replace(marker, marker + RAM, 1).format(variables="")
    texts:dict[pathlib.Path, str] = {
        path: text,
        folder / "bodies.glorp": source,
    }
    analysis:Any = glorp.analysis.Analysis(path, [], texts=texts)
    ret:dict[str, int] = {}

    for name, address in analysis.project.symbols.items():
        if (name.startswith("bodies.")):
            ret[name.removeprefix("bodies.")] = address.offset

    return ret


def test_a_variable_goes_where_it_asks_in_ram(tmp_path:pathlib.Path) -> None:
    """
    Checks that a variable that asks for the zero page is put there, one
    that asks for low RAM is put in the first 8 KB, and one that asks for
    nothing may be anywhere free, without sharing bytes with any other.
    """
    source:str = (
        "far:UInt8\n" +
        "fast:Annotated(UInt8, \"zero_page\")\n" +
        "low:Annotated(UInt16, \"low_ram\")\n\n" +
        "def entry():\n" +
        "    far = 1\n    fast = 2\n    low = 3\n    return\n"
    )
    found:dict[str, int] = placed(tmp_path, source)
    base:int = 0x7E0000

    assert (found["fast"] - base < 0x100)
    assert (found["low"] - base < 0x2000)
    assert (len({found["far"], found["fast"], found["low"]}) == 3)


def test_bits_are_constants_a_program_imports(
    tmp_path:pathlib.Path,
) -> None:
    """
    Checks that a register is written with the names of its bits: the screen
    is turned off by blank and the frame interrupt on by two names.
    """
    source:str = (
        "from snes.bits import INIDISP_BLANK, NMITIMEN_NMI, NMITIMEN_JOYPAD\n" +
        "\ndef entry():\n" +
        "    inidisp = INIDISP_BLANK\n" +
        "    nmitimen = NMITIMEN_NMI | NMITIMEN_JOYPAD\n" +
        "    return\n"
    )
    path:pathlib.Path = tmp_path / "game.yaml"
    text:str = "include: [glorp:snes/map.yaml]" + MAP.format(variables="")
    texts:dict[pathlib.Path, str] = {
        path: text,
        tmp_path / "bodies.glorp": source,
    }
    analysis:Any = glorp.analysis.Analysis(path, [], texts=texts)
    ret:bytearray = bytearray(0x10000)

    for run in analysis.build()["rom"]:
        ret[run.offset:run.offset + len(run.data)] = run.data

    # Each stored: 0x80 and 0x81 are the bits' values.
    assert (bytes((0xA9, 0x80)) in bytes(ret))
    assert (bytes((0xA9, 0x81)) in bytes(ret))


def test_the_zero_page_is_not_used_where_the_map_says_nothing_is_free(
    tmp_path:pathlib.Path,
) -> None:
    """
    Checks that a variable that asks for the zero page, where the map's free
    RAM begins after it, is refused: the machine says where it is, and the map
    says whether it may be used.
    """
    source:str = (
        "fast:Annotated(UInt8, \"zero_page\")\n\n" +
        "def entry():\n    fast = 2\n    return\n"
    )
    marker:str = "evidence: made empty}}\n"
    free:str = (
        "                -   {{start: 0x7E0100, end: 0x7E4000, " +
        "grade: certain, evidence: made, ram: true}}\n"
    )
    path:pathlib.Path = tmp_path / "game.yaml"
    texts:dict[pathlib.Path, str] = {
        path: MAP.replace(marker, marker + free, 1).format(variables=""),
        tmp_path / "bodies.glorp": source,
    }

    with pytest.raises(ValueError, match="zero_page"):
        glorp.analysis.Analysis(path, [], texts=texts)


MAIN:str = (
    "from snes.entry import SnesEntry\n\n" +
    "class Main(SnesEntry):\n" +
    "    @static\n    def emulation_reset():\n        return\n\n"
)
"""
A program that is entered by a Main, so that it has the stack.
"""


def placed_with_main(
    folder:pathlib.Path,
    source:str,
    free:str,
) -> dict[str, int]:
    """
    Build a program with a Main and say where its variables went.

    Args:
        folder: where the project says it is
        source: the variables and bodies after Main
        free: the free RAM, as a stretch of the map

    Returns:
        each variable's address, by its name in source
    """
    path:pathlib.Path = folder / "game.yaml"
    marker:str = "evidence: made empty}}\n"
    text:str = "include: [glorp:snes/map.yaml]" + MAP.replace(
        marker, marker + free, 1,
    ).format(variables="")
    texts:dict[pathlib.Path, str] = {
        path: text,
        folder / "bodies.glorp": MAIN + source,
    }
    analysis:Any = glorp.analysis.Analysis(path, [], texts=texts)
    ret:dict[str, int] = {}

    for name, address in analysis.project.symbols.items():
        if (name.startswith("bodies.")):
            ret[name.removeprefix("bodies.")] = address.offset

    return ret


def test_the_stack_is_kept_out_of_free_ram(tmp_path:pathlib.Path) -> None:
    """
    Checks that where a program has a Main, its stack at the top of the first
    8 KB is not given to variables: a variable too big for what is left is
    refused, and one that fits sits below it.
    """
    free:str = (
        "                -   {{start: 0x7E0000, end: 0x7E2000, " +
        "grade: certain, evidence: made, ram: true}}\n"
    )
    fits:str = (
        "big:UInt8[0x1E00]\n\ndef entry():\n    big[0] = 1\n    return\n"
    )
    found:dict[str, int] = placed_with_main(tmp_path, fits, free)

    assert (found["big"] == 0x7E0000)

    too_big:str = (
        "big:UInt8[0x1F00]\n\ndef entry():\n    big[0] = 1\n    return\n"
    )

    with pytest.raises(ValueError, match="no free RAM"):
        placed_with_main(tmp_path / "again", too_big, free)


def test_battery_ram_is_a_range_of_the_layout(tmp_path:pathlib.Path) -> None:
    """
    Checks that a variable that asks for battery RAM is put in the 8 KB
    window a HiROM cartridge shows it in, where the map says it is free.
    """
    (tmp_path / "again").mkdir()
    free:str = (
        "                -   {{start: 0x206000, end: 0x208000, " +
        "grade: certain, evidence: made, ram: true}}\n" +
        "                -   {{start: 0x7E0000, end: 0x7E1000, " +
        "grade: certain, evidence: made, ram: true}}\n"
    )
    source:str = (
        "saved:Annotated(UInt16, \"sram\")\n" +
        "plain:UInt16\n\n" +
        "def entry():\n    saved = 1\n    plain = 2\n    return\n"
    )
    found:dict[str, int] = placed_with_main(tmp_path / "again", source, free)

    assert (0x206000 <= found["saved"] < 0x208000)
