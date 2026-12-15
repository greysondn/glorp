"""
Tests of a patch accepting what only may be jumps, and of what it cannot.

The game is project_test's made-up one, with a jump into main's middle hidden
behind a byte of data.
"""

import pathlib

import pytest

from ... import context
from .. import (
    cli_test,
    made_up,
)
from . import project_test

glorp = context.glorp

RETURN_BYTE:bytes = b"\x6b"
"""
An rtl, which is bumped's last instruction.
"""

HIDDEN_AT:int = 0x80840B
"""
Where the hidden jump is: a byte past bumped's rtl.
"""

JUMP_BYTES:bytes = b"\x4c\x04\x80"
"""
A jmp into main's middle.
"""

ACCEPTS:str = project_test.QUIET_PATCH.replace(
    "}",
    ", accept_possible_jumps: true}",
)
"""
The patch over main, saying that it accepts what only may be jumps.
"""

KNOWN:str = (
    "    - {address: 0x80840B, kind: inner_entry, namespace: main, " +
    "name: hidden}\n"
)
"""
What a map says once someone has found that the hidden jump is code.
"""

NOT_CODE:str = "    - {address: 0x80840A, kind: inline_data, length: 4}\n"
"""
What a map says once someone has found that it is data.
"""

SLOT:str = """    -   name: slot
        namespace: main
        address: {address}
        length: 3
functions:
"""
"""
A variable in the cartridge, put in before the map's functions.
"""


def hidden_game() -> bytes:
    """
    Make the game with the hidden jump.

    Returns:
        it
    """
    image:bytearray = bytearray(project_test.cartridge())
    at:int = HIDDEN_AT - project_test.MAIN

    assert image[at - 2:at - 1] == RETURN_BYTE

    image[at - 1:at + 3] = b"\xaf" + JUMP_BYTES
    ret:bytes = bytes(image)

    return ret

def made(
    folder:pathlib.Path,
    patches:str,
    more_said:str="",
) -> tuple[pathlib.Path, pathlib.Path]:
    """
    Write the game with the hidden jump, and a project for it.

    Args:
        folder: the folder
        patches: the list of patches
        more_said: what the map says besides the widths

    Returns:
        the project and the game
    """
    ret:tuple[pathlib.Path, pathlib.Path] = project_test.written(
        folder,
        patches,
        said=project_test.SAID + more_said,
        bodies=project_test.BODIES + project_test.QUIET,
        data=hidden_game(),
    )

    return ret

def with_slot(
    folder:pathlib.Path,
    patches:str,
    address:int,
) -> tuple[pathlib.Path, pathlib.Path]:
    """
    Write the plain game, with a variable of it to set.

    Args:
        folder: the folder
        patches: the list of patches
        address: where the variable is

    Returns:
        the project and the game
    """
    ret:tuple[pathlib.Path, pathlib.Path] = project_test.written(
        folder,
        patches,
        bodies=project_test.BODIES + project_test.QUIET,
    )
    map_file:pathlib.Path = folder / "game.yaml"
    text:str = map_file.read_text(encoding="utf-8")

    map_file.write_text(
        text.replace(
            "functions:\n",
            SLOT.format(address=f"0x{address:06X}"),
            1,
        ),
        encoding="utf-8",
    )

    return ret

def test_refusal_names_the_word(
    tmp_path:pathlib.Path,
    capsys:pytest.CaptureFixture[str],
) -> None:
    """
    Unsaid is refused, and the error says what would accept it.
    """
    project, game = made(tmp_path, project_test.QUIET_PATCH)
    out:pathlib.Path = tmp_path / "out"

    assert cli_test.run("apply", project, "-g", game, "-o", out) == 1
    assert "accept_possible_jumps: true" in capsys.readouterr().err
    assert not out.exists()

def test_false_is_as_unsaid(tmp_path:pathlib.Path) -> None:
    """
    Writing false accepts nothing.
    """
    project, game = made(tmp_path, ACCEPTS.replace("true", "false"))
    out:pathlib.Path = tmp_path / "out"

    assert cli_test.run("apply", project, "-g", game, "-o", out) == 1
    assert not out.exists()

def test_patch_can_accept_what_may_be_a_jump(
    tmp_path:pathlib.Path,
    capsys:pytest.CaptureFixture[str],
) -> None:
    """
    It applies, says how many it accepted, and the receipt keeps that.
    """
    project, game = made(tmp_path, ACCEPTS)
    out:pathlib.Path = tmp_path / "out"

    assert cli_test.run("apply", project, "-g", game, "-o", out) == 0
    assert "accepting 1 possible jump" in capsys.readouterr().out

    receipt:str = (out / "glorp.receipt.yaml").read_text(encoding="utf-8")
    image:bytes = (out / "game.sfc").read_bytes()
    at:int = HIDDEN_AT - project_test.MAIN

    assert "possible_jumps: 1" in receipt
    assert image[at:at + 3] == JUMP_BYTES
    assert image[:0x100] != hidden_game()[:0x100]

def test_nothing_accepted_is_not_written(tmp_path:pathlib.Path) -> None:
    """
    A receipt with none to accept is as it was before there was the word.
    """
    project, game = project_test.written(
        tmp_path,
        project_test.MACHINE_PATCH,
    )
    out:pathlib.Path = tmp_path / "out"

    assert cli_test.run("apply", project, "-g", game, "-o", out) == 0

    receipt:str = (out / "glorp.receipt.yaml").read_text(encoding="utf-8")

    assert "possible_jumps" not in receipt

def test_word_is_for_its_own_patch_only(
    tmp_path:pathlib.Path,
    capsys:pytest.CaptureFixture[str],
) -> None:
    """
    Another patch's saying it does nothing for this one.
    """
    other:str = project_test.PORTABLE_PATCH.replace(
        "}",
        ", accept_possible_jumps: true}",
    )
    project, game = made(tmp_path, other + project_test.QUIET_PATCH)
    out:pathlib.Path = tmp_path / "out"

    assert cli_test.run("apply", project, "-g", game, "-o", out) == 1
    assert "may be jumps" in capsys.readouterr().err
    assert not out.exists()

def test_known_jump_is_refused_though_accepting(
    tmp_path:pathlib.Path,
    capsys:pytest.CaptureFixture[str],
) -> None:
    """
    The word is only for what is not known, and is not offered here.
    """
    project, game = made(tmp_path, ACCEPTS, KNOWN)
    out:pathlib.Path = tmp_path / "out"

    assert cli_test.run("apply", project, "-g", game, "-o", out) == 1

    said:str = capsys.readouterr().err

    assert "enters at" in said
    assert "accept_possible_jumps" not in said
    assert not out.exists()

def test_reached_jump_is_refused_though_accepting(
    tmp_path:pathlib.Path,
    capsys:pytest.CaptureFixture[str],
) -> None:
    """
    One that flow reaches is known, also after a call.
    """
    image:bytearray = bytearray(project_test.cartridge())
    at:int = project_test.BUMPED - project_test.MAIN

    image[at:at + 7] = b"\x22\x00\x82\x80" + JUMP_BYTES
    project, game = project_test.written(
        tmp_path,
        ACCEPTS,
        bodies=project_test.QUIET,
        data=bytes(image),
    )
    out:pathlib.Path = tmp_path / "out"

    assert cli_test.run("apply", project, "-g", game, "-o", out) == 1
    assert "enters at" in capsys.readouterr().err
    assert not out.exists()

def test_known_jump_before_what_cannot_be_read_is_refused(
    tmp_path:pathlib.Path,
    capsys:pytest.CaptureFixture[str],
) -> None:
    """
    A function that cannot all be followed still shows the jumps it has.
    """
    image:bytearray = bytearray(project_test.cartridge())
    at:int = project_test.BUMPED - project_test.MAIN

    # A beq around the jump, to a plp and then a width nobody said.
    image[at:at + 11] = (
        b"\xf0\x03" + JUMP_BYTES + b"\x28\xa9\x00\x6b\xdb\xdb"
    )
    project, game = project_test.written(
        tmp_path,
        ACCEPTS,
        bodies=project_test.QUIET,
        data=bytes(image),
    )
    out:pathlib.Path = tmp_path / "out"

    assert cli_test.run("apply", project, "-g", game, "-o", out) == 1
    assert "enters at" in capsys.readouterr().err
    assert not out.exists()

def test_known_beside_possible_does_not_offer_the_word(
    tmp_path:pathlib.Path,
    capsys:pytest.CaptureFixture[str],
) -> None:
    """
    The word is not suggested where it would not be enough.
    """
    said:str = project_test.SAID.replace("{m: 1, x: 0}", "{x: 0}")
    project, game = project_test.written(
        tmp_path,
        project_test.QUIET_PATCH,
        said=said + KNOWN,
        bodies=project_test.QUIET,
        data=hidden_game(),
    )
    out:pathlib.Path = tmp_path / "out"

    assert cli_test.run("apply", project, "-g", game, "-o", out) == 1

    error:str = capsys.readouterr().err

    assert "enters at" in error
    assert "may be jumps" in error
    assert "accept_possible_jumps" not in error

def test_running_off_the_end_proves_no_operand(
    tmp_path:pathlib.Path,
    capsys:pytest.CaptureFixture[str],
) -> None:
    """
    A function with no way out may have the wrong extent or width.
    """
    image:bytearray = bytearray(project_test.cartridge())
    at:int = project_test.BUMPED - project_test.MAIN
    end:int = at + project_test.SPAN

    image[at + 5:end] = b"\xea" * (project_test.SPAN - 5)
    project, game = project_test.written(
        tmp_path,
        project_test.QUIET_PATCH,
        bodies=project_test.QUIET,
        data=bytes(image),
    )
    out:pathlib.Path = tmp_path / "out"

    assert cli_test.run("apply", project, "-g", game, "-o", out) == 1
    assert "may be jumps" in capsys.readouterr().err
    assert not out.exists()

def test_map_can_say_it_is_data(tmp_path:pathlib.Path) -> None:
    """
    What is said to be data needs no accepting.
    """
    project, game = made(tmp_path, project_test.QUIET_PATCH, NOT_CODE)
    out:pathlib.Path = tmp_path / "out"

    assert cli_test.run("apply", project, "-g", game, "-o", out) == 0

def test_later_map_is_not_bound_by_the_word(
    tmp_path:pathlib.Path,
    capsys:pytest.CaptureFixture[str],
) -> None:
    """
    What one map only guessed and the next knows is refused, untouched.
    """
    project, game = made(tmp_path, ACCEPTS)
    out:pathlib.Path = tmp_path / "out"

    assert cli_test.run("apply", project, "-g", game, "-o", out) == 0

    before:bytes = (out / "game.sfc").read_bytes()
    receipt:bytes = (out / "glorp.receipt.yaml").read_bytes()
    map_file:pathlib.Path = tmp_path / "game.yaml"
    text:str = map_file.read_text(encoding="utf-8")

    map_file.write_text(text + KNOWN, encoding="utf-8")
    project.write_text(
        project.read_text(encoding="utf-8").replace(
            ACCEPTS,
            project_test.PORTABLE_PATCH,
        ),
        encoding="utf-8",
    )
    capsys.readouterr()

    assert cli_test.run("apply", project, "-o", out) == 1
    assert "quiet replaced" in capsys.readouterr().err
    assert (out / "game.sfc").read_bytes() == before
    assert (out / "glorp.receipt.yaml").read_bytes() == receipt

def test_accepting_is_one_fold(tmp_path:pathlib.Path) -> None:
    """
    One at a time gives the same bytes and receipt, count and all.
    """
    project, game = made(tmp_path, ACCEPTS + project_test.PORTABLE_PATCH)
    once:pathlib.Path = tmp_path / "once"
    serial:pathlib.Path = tmp_path / "serial"

    assert cli_test.run("apply", project, "-g", game, "-o", once) == 0
    assert cli_test.run(
        "apply", project, "-g", game, "-o", serial, "-p", "quiet",
    ) == 0
    assert cli_test.run("apply", project, "-o", serial, "-p", "twice") == 0

    for name in ("game.sfc", "glorp.receipt.yaml"):
        assert (once / name).read_bytes() == (serial / name).read_bytes()

@pytest.mark.parametrize("order", ("before", "after"))
@pytest.mark.parametrize("accepting", (False, True))
def test_value_that_may_be_a_jump(
    tmp_path:pathlib.Path,
    order:str,
    accepting:bool,
) -> None:
    """
    Whichever patch comes later answers for what a value may be.
    """
    setting:str = "    - {name: set, what: slot, to: [0x4C, 0x04, 0x80]}\n"
    replacing:str = project_test.QUIET_PATCH
    expected:int = 1

    if (accepting):
        expected = 0

        if (order == "before"):
            replacing = ACCEPTS
        else:
            setting = setting.replace("]}", "], accept_possible_jumps: true}")

    patches:str = setting + replacing

    if (order == "after"):
        patches = replacing + setting

    project, game = with_slot(tmp_path, patches, 0x808600)
    out:pathlib.Path = tmp_path / "out"

    assert cli_test.run("apply", project, "-g", game, "-o", out) == expected

@pytest.mark.parametrize("distance", (0, 2))
def test_value_over_code_is_a_known_jump(
    tmp_path:pathlib.Path,
    capsys:pytest.CaptureFixture[str],
    distance:int,
) -> None:
    """
    A value over a known instruction cannot be accepted as a maybe.
    """
    setting:str = (
        "    - {name: set, what: slot, to: [0x4C, 0x04, 0x80], " +
        "accept_possible_jumps: true}\n"
    )
    project, game = with_slot(
        tmp_path,
        project_test.QUIET_PATCH + setting,
        project_test.BUMPED + distance,
    )
    out:pathlib.Path = tmp_path / "out"

    assert cli_test.run("apply", project, "-g", game, "-o", out) == 1
    assert "the jump at" in capsys.readouterr().err
    assert not out.exists()

@pytest.mark.parametrize("word", ("'true'", "1", "", "perhaps"))
def test_word_is_true_or_false(
    tmp_path:pathlib.Path,
    capsys:pytest.CaptureFixture[str],
    word:str,
) -> None:
    """
    Nothing that only looks like true accepts.
    """
    patches:str = ACCEPTS.replace(": true}", f": {word}}}")
    project, game = made(tmp_path, patches)
    out:pathlib.Path = tmp_path / "out"

    assert cli_test.run("apply", project, "-g", game, "-o", out) == 1
    assert "expected true or false" in capsys.readouterr().err
    assert not out.exists()

def test_word_is_refused_where_all_jumps_are_known(
    tmp_path:pathlib.Path,
    capsys:pytest.CaptureFixture[str],
) -> None:
    """
    On MIPS it would do nothing, so it is not let seem to.
    """
    game:pathlib.Path = made_up.written(tmp_path)
    plan:pathlib.Path = made_up.patch_file(
        tmp_path,
        "a.yaml",
        cli_test.REPLACE.replace("}", ", accept_possible_jumps: true}"),
    )

    assert cli_test.run("apply", plan, "-g", game, "-o", tmp_path / "out") == 1
    assert "means nothing on mips_i" in capsys.readouterr().err
