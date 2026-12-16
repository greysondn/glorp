"""
Tests of a project of two machines: a build for the SNES whose source image
is another machine's file, here a copy of the sound processor's RAM.

Every address, name and byte is invented.
"""

import pathlib
from typing import Any

import pytest

from ... import context

glorp = context.glorp

# Nothing else brings it in: it is for programs, not the command.
import glorp.analysis  # noqa: E402

SOUND_BYTES:int = 0x10000
"""
How long the made-up copy of sound RAM is.
"""

MAP:str = """
meta:
    game: made up
    platform: snes
    versions:
        usa:
            files:
                sound: {sha1}
    images:
        -   name: sound
            file: sound
            platform: {machine}
        -   name: target
            made: {{size: 0x10000, fill: 0xFF, layout: HiROM}}
    regions:
        rom:
            free:
                -   start: 0xC08000
                    end: 0xC10000
                    bank: target
                    grade: certain
                    evidence: it is made empty
{more}
"""
"""
The map: a source of sound RAM and a made target bank.
"""

COPY:str = """
patches:
    -   name: program
        copy:
            from: {{address: 0x0200, bank: sound}}
            length: 0x1000
            to: {{address: 0xC08000, bank: target}}
            checksum: {checksum}
"""
"""
A patch that copies a program out of sound RAM into the target.
"""


def sound() -> bytes:
    """
    Make up a copy of sound RAM.

    Returns:
        its bytes, each the low byte of its address mixed
    """
    made:bytearray = bytearray(SOUND_BYTES)

    for offset in range(SOUND_BYTES):
        made[offset] = ((offset * 7) + (offset >> 8)) & 0xFF

    ret:bytes = bytes(made)

    return ret

def written(
    folder:pathlib.Path,
    more:str="",
    machine:str="snes_apu",
) -> pathlib.Path:
    """
    Write the project.

    Args:
        folder: where to
        more: what to add
        machine: the source image's machine

    Returns:
        the project's file
    """
    data:bytes = sound()
    ret:pathlib.Path = folder / "game.yaml"
    ret.write_text(
        MAP.format(
            sha1=glorp.image.checksum(data),
            machine=machine,
            more=more,
        ),
        encoding="utf-8",
    )

    return ret

def copy_of() -> str:
    """
    Write the copy, with its checksum.

    Returns:
        the patches
    """
    ret:str = COPY.format(
        checksum=glorp.image.checksum(sound()[0x200:0x1200]),
    )

    return ret

def test_the_source_is_read_as_its_own_machine(tmp_path:pathlib.Path) -> None:
    """
    The source loads as sound RAM, from 0 in the sound processor's space,
    and the target as the SNES's HiROM.
    """
    analysis:Any = glorp.analysis.Analysis(written(tmp_path), [sound()])
    spaces:dict[str|None, set[str]] = {}

    for segment in analysis.project.segments:
        start:Any = segment["span"].start
        spaces.setdefault(start.bank, set()).add(start.space)

    assert (spaces == {"sound": {"apu"}, "target": {"snes"}})
    assert (analysis.project.machine_of("sound").name == "snes_apu")
    assert (analysis.project.machine_of("target").name == "snes")

def test_a_range_is_copied_from_the_other_machine(
    tmp_path:pathlib.Path,
) -> None:
    """
    A range of sound RAM is copied into the target at run time.
    """
    analysis:Any = glorp.analysis.Analysis(
        written(tmp_path, copy_of()),
        [sound()],
    )
    runs:list[Any] = analysis.build()["target"]

    assert (len(runs) == 1)
    assert (runs[0].offset == 0x8000)
    assert (runs[0].data == sound()[0x200:0x1200])

def test_data_of_the_other_machine_is_named(tmp_path:pathlib.Path) -> None:
    """
    A variable in the source is read with the source's addresses.
    """
    more:str = (
        "variables:\n"
        "    -   {name: tempo, address: 0x00F0, bank: sound, length: 1}\n"
    )
    analysis:Any = glorp.analysis.Analysis(
        written(tmp_path, more),
        [sound()],
    )
    found:Any = analysis.project.variables[0]

    assert (found["span"].start == glorp.address.Address("apu", "sound", 0xF0))

def test_code_of_the_other_machine_is_set_apart(
    tmp_path:pathlib.Path,
) -> None:
    """
    A function in the source is kept for translation, apart from the
    build's own, and its code is followed with its own processor.
    """
    more:str = (
        "functions:\n"
        "    -   {name: play, address: 0x0200, bank: sound, length: 4}\n"
    )
    project:Any = glorp.analysis.Analysis(
        written(tmp_path, more),
        [sound()],
    ).project

    assert (project.functions == [])
    assert ([f["name"] for f in project.source_functions["sound"]] ==
            ["play"])
    assert (glorp.address.Address("apu", "sound", 0x200) in
            project.source_code("sound").starts())

def test_a_machine_not_built_is_refused(tmp_path:pathlib.Path) -> None:
    """
    A source image of a machine glorp has not got is refused by name.
    """
    with pytest.raises(NotImplementedError, match="'pdp11' is not built"):
        glorp.analysis.Analysis(
            written(tmp_path, machine="pdp11"),
            [sound()],
        )
