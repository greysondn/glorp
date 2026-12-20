"""
Tests of `Main`, the class that says how a program for the SNES is entered:
each static method of it is a vector, and no map says where anything is.

Every address, name and byte is invented.
"""

import pathlib
from typing import Any

import pytest

from ... import context

glorp = context.glorp

# Nothing else brings it in: it is for programs, not the command.
import glorp.analysis  # noqa: E402

MAP:str = """
include: [glorp:snes/map.yaml]
meta:
    game: made up
    platform: snes
    versions:
        built: {files: {}}
    images:
        -   name: rom
            made: {size: 0x20000, fill: 0, layout: HiROM}
    regions:
        rom:
            free:
                -   {start: 0xC08000, end: 0xC0F000, bank: rom,
                    grade: certain, evidence: made empty}
bodies:
    -   file: bodies.glorp
"""
"""
A made HiROM image with free space in its first bank.
"""

HEAD:str = "from snes.entry import SnesEntry\n\nclass Main(SnesEntry):\n"
"""
What starts a Main.
"""

RESET:str = "    @static\n    def emulation_reset():\n        return\n"
"""
A reset vector that does nothing.
"""

NMI:str = "    @static\n    def native_nmi():\n        return\n"
"""
A frame interrupt that does nothing.
"""


def built(
    folder:pathlib.Path,
    bodies:str,
    project:str|None=None,
) -> bytes:
    """
    Build the project from memory.

    Args:
        folder: where the project says it is
        bodies: the text of bodies.glorp
        project: the text of game.yaml, or None for MAP

    Returns:
        the image, with what no run wrote as 0
    """
    path:pathlib.Path = folder / "game.yaml"
    if (project is None):
        project = MAP

    texts:dict[pathlib.Path, str] = {
        path: project,
        folder / "bodies.glorp": bodies,
    }
    analysis:Any = glorp.analysis.Analysis(path, [], texts=texts)
    ret:bytearray = bytearray(0x20000)

    for run in analysis.build()["rom"]:
        ret[run.offset:run.offset + len(run.data)] = run.data

    return bytes(ret)


def held(image:bytes, offset:int) -> int:
    """
    Read a vector.

    Args:
        image: the image
        offset: where it is

    Returns:
        what it holds
    """
    ret:int = int.from_bytes(image[offset:offset + 2], "little")

    return ret


def test_main_names_the_vectors_and_the_rest_idle(
    tmp_path:pathlib.Path,
) -> None:
    """
    Checks that a vector Main names enters its own body, and each it leaves
    out enters the one idle handler.
    """
    image:bytes = built(tmp_path, HEAD + RESET + NMI)
    reset:int = held(image, 0xFFFC)
    nmi:int = held(image, 0xFFEA)
    cop:int = held(image, 0xFFE4)
    brk:int = held(image, 0xFFE6)

    assert (reset >= 0x8000)
    assert (nmi >= 0x8000)
    assert (len({reset, nmi, cop}) == 3)
    assert (cop == brk)
    assert (image[cop] != 0)


def test_main_has_to_name_reset(tmp_path:pathlib.Path) -> None:
    """
    Checks that the vector the processor starts by cannot be left out.
    """
    with pytest.raises(ValueError, match="emulation_reset"):
        built(tmp_path, HEAD + NMI)


def test_main_has_to_inherit_the_platforms_class(
    tmp_path:pathlib.Path,
) -> None:
    """
    Checks that a Main that is not a SnesEntry is refused.
    """
    with pytest.raises(ValueError, match="SnesEntry"):
        built(tmp_path, "class Main:\n" + RESET)


def test_a_method_that_is_no_vector_is_refused(
    tmp_path:pathlib.Path,
) -> None:
    """
    Checks that a misspelt vector is an error, not a helper no one enters.
    """
    wrong:str = "    @static\n    def native_nmii():\n        return\n"

    with pytest.raises(ValueError, match="no vector"):
        built(tmp_path, HEAD + RESET + wrong)


def test_a_vector_takes_nothing(tmp_path:pathlib.Path) -> None:
    """
    Checks that a vector with a parameter is refused.
    """
    wrong:str = (
        "    @static\n    def native_nmi(x:UInt8):\n        return\n"
    )

    with pytest.raises(ValueError, match="takes nothing"):
        built(tmp_path, HEAD + RESET + wrong)


def test_a_portable_reset_is_entered_after_the_machine_starts(
    tmp_path:pathlib.Path,
) -> None:
    """
    Checks that the reset vector enters the platform's start, which is out of
    emulation mode with the stack set (sei, clc, xce, and the top of the
    stack into X and then S) before it runs the reset Main gives.
    """
    image:bytes = built(tmp_path, HEAD + RESET)
    reset:int = held(image, 0xFFFC)

    assert (image[reset:reset + 3] == bytes((0x78, 0x18, 0xFB)))
    assert (bytes((0xA2, 0xFF, 0x1F, 0x9A)) in image)
    # A long call to where Main's reset was put, and then stp.
    assert (bytes((0x22,)) in image[reset:reset + 40])
    assert (image[reset:reset + 40].find(bytes((0xDB,))) > 0)


def test_the_machine_starts_with_a_and_the_indexes_16_bit(
    tmp_path:pathlib.Path,
) -> None:
    """
    Checks that the platform's start ends with rep #$30 (A, X and Y 16-bit,
    the width most SNES code runs at) just before the long call that enters
    Main's reset.
    """
    image:bytes = built(tmp_path, HEAD + RESET)
    reset:int = held(image, 0xFFFC)
    start:bytes = image[reset:reset + 40]
    call:int = start.find(bytes((0x22,)))

    assert (call > 2)
    assert (start[call - 2:call] == bytes((0xC2, 0x30)))


def test_a_machine_level_reset_is_refused(tmp_path:pathlib.Path) -> None:
    """
    Checks that a reset that is not portable is refused, as the platform
    has started the machine before it is run.
    """
    machine:str = (
        "    @static\n    def emulation_reset():\n        asm.stp()\n"
    )

    with pytest.raises(ValueError, match="portable"):
        built(tmp_path, HEAD + machine)
