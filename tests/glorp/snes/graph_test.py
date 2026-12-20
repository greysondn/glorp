"""
Tests of the one graph of known code, by the safety bugs it was built for.

Each test is the recipe of one of the safety bugs S1 to S5, fixed in milestone
M5a, on the made-up game of project_test. Main at 0x808000 is replaced with
quiet, which leaves stp at 0x808004, so a jump there would land in the fill.
Every address, name and byte is invented.
"""

import pathlib

import pytest

from ... import context
from .. import cli_test
from . import project_test

from glorp import cli

glorp = context.glorp

INTO_MAIN:bytes = bytes((0x4C, 0x04, 0x80))
"""
jmp to main's middle, which quiet fills.
"""

HIDING:bytes = bytes((0x48, 0xAF)) + INTO_MAIN + bytes((0x68, 0x0A, 0x60))
"""
pha, lda long, pla, asl, rts: the jmp is lda's operand.
"""

ACCEPTING:str = (
    "    - {name: quiet, what: 'main::main', to: 'better::quiet'" +
    ", accept_possible_jumps: true}\n"
)
"""
Quiet over main, accepting what only may be jumps.
"""

SWITCH:str = (
    "variables:\n" +
    "    -   {name: switch, namespace: main, address: 0x808200, length: 1}\n"
)
"""
A one byte variable at the start of doubled.
"""

FLIP:str = "    - {name: flip, what: 'main::switch', to: 0xE2}\n"
"""
It set to sep, whose operand then takes lda's opcode.
"""

TABLE:str = (
    "annotations:\n" +
    "    - {address: 0x808500, kind: jump_table, count: 1}\n"
)
"""
A later map's one entry table at 0x808500.
"""


def patched(at:int, code:bytes, image:bytes|None=None) -> bytes:
    """
    Put bytes into the made-up game.

    Args:
        at: where, as an address
        code: the bytes
        image: the game, or None for the made-up one

    Returns:
        the game
    """
    if (image is None):
        image = project_test.cartridge()

    changed:bytearray = bytearray(image)
    offset:int = at - project_test.MAIN
    changed[offset:offset + len(code)] = code

    glorp.snes.header.write_checksum(
        changed,
        glorp.snes.header.MapLayout.LOROM,
    )
    ret:bytes = bytes(changed)

    return ret

def refused(
    folder:pathlib.Path,
    capsys:pytest.CaptureFixture[str],
    patches:str,
    data:bytes,
    said:str=project_test.SAID,
    variables:str="",
) -> str:
    """
    Apply patches to a game, which has to be refused.

    Args:
        folder: where to work
        capsys: what captures the command's output
        patches: the list of them
        data: the game
        said: what is said of the widths, and other annotations
        variables: more of the map

    Returns:
        what was said to be wrong
    """
    project, game = project_test.written(
        folder,
        patches,
        said=said,
        bodies=project_test.QUIET,
        data=data,
    )

    if (variables != ""):
        map_file:pathlib.Path = folder / "game.yaml"
        map_file.write_text(
            map_file.read_text(encoding="utf-8").replace(
                "variables:\n",
                variables,
            ),
            encoding="utf-8",
        )

    out:pathlib.Path = folder / "out"

    assert (cli_test.run("apply", project, "-g", game, "-o", out) == 1)
    assert (not out.exists())

    ret:str = capsys.readouterr().err

    return ret

def test_jump_known_from_another_function_is_not_dismissed(
    tmp_path:pathlib.Path,
    capsys:pytest.CaptureFixture[str],
) -> None:
    """
    S1: bumped jumps into doubled's operand, which is a jump into main.
    """
    data:bytes = patched(
        project_test.BUMPED,
        bytes((0x4C, 0x02, 0x82)),
        patched(project_test.DOUBLED, HIDING),
    )

    assert ("jump" in refused(
        tmp_path,
        capsys,
        project_test.QUIET_PATCH,
        data,
    ))

@pytest.mark.parametrize("is_set_first", [False, True])
def test_value_that_makes_an_operand_a_jump_is_refused(
    tmp_path:pathlib.Path,
    capsys:pytest.CaptureFixture[str],
    is_set_first:bool,
) -> None:
    """
    S2: setting a byte of doubled shifts it, so 0x808202 starts a jump.

    Args:
        tmp_path: a folder
        capsys: what captures the command's output
        is_set_first: whether the byte is set before main is replaced
    """
    patches:str = project_test.QUIET_PATCH + FLIP

    if (is_set_first):
        patches = FLIP + project_test.QUIET_PATCH

    assert ("jump" in refused(
        tmp_path,
        capsys,
        patches,
        patched(project_test.DOUBLED, HIDING),
        variables=SWITCH,
    ))

@pytest.mark.parametrize("way_in", ["inner_entry", "jump"])
def test_code_entered_outside_a_function_is_known(
    tmp_path:pathlib.Path,
    capsys:pytest.CaptureFixture[str],
    way_in:str,
) -> None:
    """
    S3: code the map enters outside every function is known, not possible.

    Accepting what only may be jumps does not cover it.

    Args:
        tmp_path: a folder
        capsys: what captures the command's output
        way_in: an inner_entry there, or a known jmp from bumped
    """
    data:bytes = patched(0x808600, INTO_MAIN)
    said:str = project_test.SAID

    if (way_in == "inner_entry"):
        said += "    - {address: 0x808600, kind: inner_entry}\n"
    else:
        data = patched(project_test.BUMPED, bytes((0x4C, 0x00, 0x86)), data)

    assert ("jump" in refused(tmp_path, capsys, ACCEPTING, data, said=said))

def test_later_map_jump_table_is_checked(
    tmp_path:pathlib.Path,
    capsys:pytest.CaptureFixture[str],
) -> None:
    """
    S4: a table a later map says points into what is replaced.
    """
    data:bytes = patched(0x808500, bytes((0x04, 0x80, 0x80)))
    project, game = project_test.written(
        tmp_path,
        project_test.QUIET_PATCH,
        bodies=project_test.QUIET,
        data=data,
    )
    out:pathlib.Path = tmp_path / "out"

    assert (cli_test.run("apply", project, "-g", game, "-o", out) == 0)

    later:pathlib.Path = tmp_path / "later.yaml"
    later.write_text(
        "include: [game.yaml]\n" +
        "patches: []\n" +
        TABLE,
        encoding="utf-8",
    )

    assert (cli_test.run("apply", later, "-o", out) == 1)
    assert ("points to" in capsys.readouterr().err)

@pytest.mark.parametrize("vector, field", [
    ("emulation_nmi", 0x7FFA),
    ("emulation_reset", 0x7FFC),
    ("native_nmi", 0x7FEA),
])
def test_vector_is_a_known_entry(
    tmp_path:pathlib.Path,
    capsys:pytest.CaptureFixture[str],
    vector:str,
    field:int,
) -> None:
    """
    S5: a vector into main's middle is an entry, whatever is accepted.

    Args:
        tmp_path: a folder
        capsys: what captures the command's output
        vector: its name
        field: where it is in the file
    """
    data:bytes = patched(
        project_test.MAIN + field,
        ((project_test.MAIN + 4) & 0xFFFF).to_bytes(2, "little"),
    )

    assert (f"the {vector} vector enters" in refused(
        tmp_path,
        capsys,
        ACCEPTING,
        data,
    ))

def test_vector_outside_what_is_replaced_is_no_bar(
    tmp_path:pathlib.Path,
) -> None:
    """
    The reset vector at main's start lets main be replaced.
    """
    data:bytes = patched(
        project_test.MAIN + 0x7FFC,
        (project_test.MAIN & 0xFFFF).to_bytes(2, "little"),
    )
    project, game = project_test.written(
        tmp_path,
        project_test.QUIET_PATCH,
        bodies=project_test.QUIET,
        data=data,
    )

    assert (cli.main([
        "apply", str(project), "-g", str(game), "-o", str(tmp_path / "out"),
    ]) is None)
