"""
Tests of the SNES's sound processor as a machine of its own: its addresses,
and a project of made sound RAM built from nothing.
"""

import pathlib
from typing import Any

import pytest

from ... import context

glorp = context.glorp

# Nothing else brings it in: it is for programs, not the command.
import glorp.analysis  # noqa: E402

Platform = glorp.snes.apu.Platform
Address = glorp.address.Address

PROJECT:str = """
meta:
    game: driver
    platform: snes_apu
    versions:
        built: {files: {}}
    images:
        -   name: ram
            made: {size: 0x10000, fill: 0, layout: ram}
variables:
    -   {name: port0, address: 0xF4, bank: ram, length: 1}
functions:
    -   name: driver
        address: 0x0200
        bank: ram
        length: 0x10
        action: {type: replace, body: driver::driver}
bodies:
    -   file: driver.glorp
"""
"""
A project of nothing but made sound RAM, with a program at 0x200.
"""

DRIVER:str = """
@constant()
STEPS = 4

def driver():
    label again
    asm.mov(reg.a, direct(port0))
    asm.bne(relative(again))
    asm.mov(reg.x, imm8(STEPS - 1))
"""
"""
The program: wait on a port, then count.
"""

def test_addresses_are_sound_ram() -> None:
    """
    Checks that an address is a number in sound RAM, in its one space.
    """
    platform:Any = Platform()

    assert (platform.address(0x200, bank="ram") == Address(
        "apu", "ram", 0x200,
    ))
    assert (platform.address(0xFFFF, "apu") == Address("apu", None, 0xFFFF))
    assert (platform.entries(bytes(0x10000)) == [])

    with pytest.raises(ValueError, match="not in sound RAM"):
        platform.address(0x10000)

    with pytest.raises(NotImplementedError, match="only apu"):
        platform.address(0x200, "snes")

def test_sound_ram_loads_whole() -> None:
    """
    Checks that a copy of sound RAM shows from 0, and that only "ram" is a
    layout and no more than 64 KB a size.
    """
    found:list[Any] = Platform().loaded(bytes(0x10000), "ram", "RAM")

    assert (found == [
        (0, glorp.address.AddressRange(Address("apu", "ram", 0), 0x10000)),
    ])

    with pytest.raises(ValueError, match="no layout of sound RAM"):
        Platform().loaded(bytes(0x10000), "ram", "hirom")

    with pytest.raises(ValueError, match="more than sound RAM"):
        Platform().loaded(bytes(0x10001), "ram", "ram")

def test_a_program_is_built_from_nothing(tmp_path:pathlib.Path) -> None:
    """
    Checks that a project whose one release has no files, of one made image,
    builds its program into that image, with the map naming the port.
    """
    (tmp_path / "project.yaml").write_text(PROJECT, encoding="utf-8")
    (tmp_path / "driver.glorp").write_text(DRIVER, encoding="utf-8")

    analysis:Any = glorp.analysis.Analysis(tmp_path / "project.yaml", [])
    runs:list[Any] = analysis.build()["ram"]

    assert (analysis.project.warnings == [])
    assert (runs[0].offset == 0x200)
    assert (runs[0].data[:6] == bytes.fromhex("e4f4" + "d0fc" + "cd03"))

def test_a_map_variable_that_is_an_array_is_subscripted(
    tmp_path:pathlib.Path,
) -> None:
    """
    Checks that a variable the map types as an array is subscripted in a
    program, from a real map file, and that an index past its end fails the
    build.
    """
    project:str = PROJECT.replace(
        "variables:\n",
        "variables:\n    -   {name: table, address: 0xF0, bank: ram, "
        "length: 8, type: 'UInt8[]'}\n",
    )
    (tmp_path / "project.yaml").write_text(project, encoding="utf-8")
    (tmp_path / "driver.glorp").write_text(
        DRIVER.replace("port0", "table[2]"),
        encoding="utf-8",
    )
    analysis:Any = glorp.analysis.Analysis(tmp_path / "project.yaml", [])
    runs:list[Any] = analysis.build()["ram"]

    assert (runs[0].data[:2] == bytes.fromhex("e4" + "f2"))

    (tmp_path / "driver.glorp").write_text(
        DRIVER.replace("port0", "table[8]"),
        encoding="utf-8",
    )

    with pytest.raises(IndexError, match="out of range"):
        glorp.analysis.Analysis(tmp_path / "project.yaml", []).build()

def test_a_map_variable_that_is_an_array_of_structs_builds(
    tmp_path:pathlib.Path,
) -> None:
    """
    Checks, from real files, that a field of an element of an array of structs
    is the element's address plus the field's offset in a built program.
    """
    project:str = PROJECT.replace(
        "variables:\n",
        "variables:\n    -   {name: voices, address: 0xF0, bank: ram, "
        "length: 12, type: 'driver::Voice[3]'}\n",
    )
    (tmp_path / "project.yaml").write_text(project, encoding="utf-8")
    (tmp_path / "driver.glorp").write_text(
        "class Voice:\n"
        "    pitch:UInt16\n"
        "    volume:UInt8\n"
        "    table:UInt8[1]\n" +
        DRIVER.replace("direct(port0)", "direct(voices[2].volume)"),
        encoding="utf-8",
    )
    analysis:Any = glorp.analysis.Analysis(tmp_path / "project.yaml", [])
    runs:list[Any] = analysis.build()["ram"]

    # Voices are 4 bytes: the third starts at 0xF8, its volume 2 on.
    assert (runs[0].data[:2] == bytes.fromhex("e4" + "fa"))
