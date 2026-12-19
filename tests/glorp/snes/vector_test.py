"""
Tests of a patch that points an interrupt vector at a body, so that a
program that owns its own entry points names no address for them.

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
meta:
    game: made up
    platform: snes
    versions:
        built: {{files: {{}}}}
    images:
        -   name: rom
            made: {{size: 0x20000, fill: 0, layout: HiROM}}
    regions:
        rom:
            free:
{free}
bodies:
    -   file: bodies.glorp
patches:
{patches}
"""
"""
A made HiROM image, its free space and its patches.
"""

FREE:str = (
    "                -   {start: 0xC08000, end: 0xC0F000, bank: rom, "
    "grade: certain, evidence: made empty}\n"
)
"""
Space in the first bank, where a vector reaches.
"""

BODIES:str = """
def entry():
    return

def other():
    entry()
    return
"""
"""
Two bodies that nothing in a map binds to an address.
"""

PATCHES:str = (
    "    -   {name: start, vector: emulation_reset, bank: rom, " +
    "to: 'bodies::entry'}\n"
)
"""
The reset vector enters a body.
"""

RESET:int = 0xFFFC
"""
Where the reset vector is, in the image.
"""


def built(
    folder:pathlib.Path,
    patches:str=PATCHES,
    free:str=FREE,
    bodies:str=BODIES,
) -> Any:
    """
    Build the project from memory.

    Args:
        folder: where the project says it is
        patches: the patches
        free: the free space
        bodies: the bodies

    Returns:
        the image, with what no run wrote as 0
    """
    path:pathlib.Path = folder / "game.yaml"
    texts:dict[pathlib.Path, str] = {
        path: MAP.format(free=free, patches=patches),
        folder / "bodies.glorp": bodies,
    }
    analysis:Any = glorp.analysis.Analysis(path, [], texts=texts)
    ret:bytearray = bytearray(0x20000)

    for run in analysis.build()["rom"]:
        ret[run.offset:run.offset + len(run.data)] = run.data

    return bytes(ret)


def test_a_vector_enters_a_body_that_no_map_places(
    tmp_path:pathlib.Path,
) -> None:
    """
    Checks that the vector holds where the body was put, in the first bank's
    ROM, which is where free space is, without the map giving it an address.
    """
    image:bytes = built(tmp_path)
    held:int = int.from_bytes(image[RESET:RESET + 2], "little")

    assert (held >= 0x8000)
    assert (held < 0xF000)
    # Something was put there: the free space was fill.
    assert (image[held] != 0)


def test_a_vector_in_other_space_is_refused(tmp_path:pathlib.Path) -> None:
    """
    Checks that space a vector cannot reach is not used for what it enters.
    """
    free:str = (
        "                -   {start: 0xC18000, end: 0xC1F000, bank: rom, "
        "grade: certain, evidence: made empty}\n"
    )

    with pytest.raises(ValueError, match="no free space|first bank"):
        built(tmp_path, free=free)


def test_an_unknown_vector_is_refused(tmp_path:pathlib.Path) -> None:
    """
    Checks that a vector the platform does not have says which there are.
    """
    patches:str = (
        "    -   {name: start, vector: nowhere, bank: rom, " +
        "to: 'bodies::entry'}\n"
    )

    with pytest.raises(ValueError, match="emulation_reset"):
        built(tmp_path, patches=patches)


def test_what_a_vector_enters_calls_is_placed_too(
    tmp_path:pathlib.Path,
) -> None:
    """
    Checks that a body a vector enters may call another, which is placed
    where the vector need not reach.
    """
    patches:str = (
        "    -   {name: start, vector: native_nmi, bank: rom, " +
        "to: 'bodies::other'}\n"
    )
    image:bytes = built(tmp_path, patches=patches)
    held:int = int.from_bytes(image[0xFFEA:0xFFEC], "little")

    assert (held >= 0x8000)
    assert (image[held] != 0)


def test_a_vector_body_returns_by_rti(tmp_path:pathlib.Path) -> None:
    """
    Checks that what a vector enters ends in rti, where what is placed for a
    call ends in rtl.
    """
    patches:str = (
        "    -   {name: start, vector: native_nmi, bank: rom, " +
        "to: 'bodies::entry'}\n"
    )
    bodies:str = "def entry():\n    return\n"
    image:bytes = built(tmp_path, patches=patches, bodies=bodies)
    held:int = int.from_bytes(image[0xFFEA:0xFFEC], "little")
    code:bytes = image[held:held + 11]

    assert (code[-1] == 0x40)
    assert (0x6B not in code)


def test_nothing_calls_what_a_vector_enters(tmp_path:pathlib.Path) -> None:
    """
    Checks that a call to a body that ends in rti is refused.
    """
    patches:str = (
        "    -   {name: start, vector: native_nmi, bank: rom, " +
        "to: 'bodies::entry'}\n" +
        "    -   {name: more, vector: emulation_nmi, bank: rom, " +
        "to: 'bodies::other'}\n"
    )

    with pytest.raises(ValueError, match="nothing calls it"):
        built(tmp_path, patches=patches)
