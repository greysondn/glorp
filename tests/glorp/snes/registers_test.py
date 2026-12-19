"""
Tests of the registers the SNES platform gives every program as variables,
so that no map has to say where the picture chip or the DMA channels are.

Every address, name and byte is invented but for the chip's own.
"""

import pathlib
from typing import Any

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
