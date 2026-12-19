"""
Tests of portable bodies through projects, as a person has them applied.

M4 is done when an M3 body written again as portable behaves the same.
"""

import pathlib

import pytest

from ... import context
from .. import (
    cli_test,
    made_up,
    mips_trace,
    project_test,
)

glorp = context.glorp

PORTABLE:str = """
def better() -> UInt32:
    return 7

def larger() -> UInt32:
    count:UInt32 = 7
    count = count + 1
    count = count + 1
    count = count + 1
    return count

def stepped() -> UInt32:
    count:UInt32 = 7
    while (count < 10):
        count = count + 1
    return count

def nothing():
    pass
"""
"""
The M3 bodies again, as portable, and two more.
"""

THIRD:str = """
    -   name: third
        namespace: main
        address: 0x80100048
        length: 0x18
        args:
            - {name: amount, length: 1}
        returns: {length: 1}
"""
"""
A function that says what it takes and gives.
"""

RETURN_TO:int = 0x80000100
"""
Where a trace's caller is.
"""

STACK:int = 0x801F0000
"""
Its stack pointer.
"""


def patched_game(
    folder:pathlib.Path,
    bodies:str,
    what:str,
    body:str,
) -> bytes:
    """
    Apply one body over one function with the command.

    Args:
        folder: where to work, made if need be
        bodies: the bodies
        what: the function
        body: the body

    Returns:
        the game's bytes after its header
    """
    folder.mkdir()

    game:pathlib.Path = made_up.written(folder, bodies=bodies)
    project:pathlib.Path = made_up.patch_file(
        folder,
        "patch.yaml",
        f"    - {{name: change, what: 'main::{what}', " +
        f"to: 'better::{body}'}}\n",
    )
    out:pathlib.Path = folder / "out"

    assert cli_test.run(
        "apply", project, "--game", game, "--out", out,
    ) == 0

    ret:bytes = cli_test.patched(out)

    return ret

def outcome(game:bytes, offset:int) -> list[int]:
    """
    Run a function in a game and say what a caller could tell of it.

    Args:
        game: the game's bytes after its header
        offset: the function's, from the load

    Returns:
        its result, then every register a caller counts on
    """
    trace:mips_trace.Trace = mips_trace.Trace(made_up.LOAD + offset, STACK)

    trace.poke(made_up.LOAD, game)

    for register in range(1, 32):
        trace.registers[register] = 0x11110000 + register

    trace.registers[29] = STACK
    trace.registers[31] = RETURN_TO

    for _ in range(500):
        if (trace.pc == RETURN_TO):
            break

        trace.step()

    assert trace.pc == RETURN_TO

    ret:list[int] = [trace.registers[2], *trace.registers[16:24]]
    ret.extend(trace.registers[28:31])

    return ret

@pytest.mark.parametrize("what, offset, machine, portable_body", [
    ("first", 0x00, "better", "better"),
    ("second", 0x10, "better", "better"),
    ("second", 0x10, "larger", "larger"),
    ("second", 0x10, "larger", "stepped"),
])
def test_portable_rewrite_behaves_the_same(
    tmp_path:pathlib.Path,
    what:str,
    offset:int,
    machine:str,
    portable_body:str,
) -> None:
    """
    An M3 body and the same written portable cannot be told apart.

    Args:
        tmp_path: a folder
        what: the function replaced
        offset: where it is
        machine: M3's body
        portable_body: the portable one
    """
    old:bytes = patched_game(tmp_path / "m3", made_up.BODIES, what, machine)
    new:bytes = patched_game(tmp_path / "m4", PORTABLE, what, portable_body)

    assert outcome(new, offset) == outcome(old, offset)

def test_pass_returns_to_its_caller(tmp_path:pathlib.Path) -> None:
    """
    A body of only pass is a return, where it was once nothing but fill.
    """
    game:bytes = patched_game(tmp_path / "it", PORTABLE, "first", "nothing")

    assert game[0:4] != cli_test.BREAK
    assert outcome(game, 0x00)[1] == 0x11110010

def test_one_at_a_time_matches_all_at_once(tmp_path:pathlib.Path) -> None:
    """
    Lowering gives the same bytes whichever way patches are applied.
    """
    game:pathlib.Path = made_up.written(tmp_path, bodies=PORTABLE)
    first:str = cli_test.REPLACE
    second:str = cli_test.EXTEND
    together:pathlib.Path = made_up.patch_file(
        tmp_path,
        "both.yaml",
        first + second,
    )
    at_once:pathlib.Path = tmp_path / "at_once"
    stacked:pathlib.Path = tmp_path / "stacked"

    assert cli_test.run(
        "apply", together, "--game", game, "--out", at_once,
    ) == 0
    assert cli_test.run(
        "apply",
        made_up.patch_file(tmp_path, "one.yaml", first),
        made_up.patch_file(tmp_path, "two.yaml", second),
        "--game", game,
        "--out", stacked,
    ) == 0
    assert cli_test.patched(stacked) == cli_test.patched(at_once)

def test_body_with_no_code_is_refused(tmp_path:pathlib.Path) -> None:
    """
    A body of only a label is not laid out as a function full of break.
    """
    bodies:str = "def empty():\n    label here\n"
    game:pathlib.Path = made_up.written(tmp_path, bodies=bodies)
    project:pathlib.Path = made_up.patch_file(
        tmp_path,
        "patch.yaml",
        "    - {name: empty, what: 'main::first', to: 'main::empty'}\n",
    )
    out:pathlib.Path = tmp_path / "out"

    assert cli_test.run("apply", project, "--game", game, "--out", out) != 0
    assert not (out / "GAME.EXE").exists()

@pytest.mark.parametrize("bodies, reason", [
    ("import main\ndef one():\n    main.first()\n", "come back round"),
    ("def one():\n    one()\n", "come back round"),
    (
        "from main import first, second\n" +
        "def one():\n    second()\n\ndef two():\n    first()\n",
        "come back round",
    ),
    ("from main import second\ndef one():\n    second(1)\n", "list args"),
    ("def one() -> UInt8:\n    return 256\n", "does not fit"),
])
def test_bad_body_is_found_when_the_project_is_read(
    tmp_path:pathlib.Path,
    bodies:str,
    reason:str,
) -> None:
    """
    It is found before a byte is written.

    Args:
        tmp_path: a folder
        bodies: the bodies
        reason: some of what is said
    """
    patches:str = "    - {name: one, what: 'main::first', to: 'better::one'}\n"

    if ("def two" in bodies):
        patches += (
            "    - {name: two, what: 'main::second', to: 'better::two'}\n"
        )

    made_up.written(tmp_path, bodies=bodies)
    made_up.patch_file(tmp_path, "patch.yaml", patches)

    with pytest.raises(ValueError, match=reason):
        project_test.opened(tmp_path, "patch.yaml")

def test_replacing_body_says_what_a_caller_may_give(
    tmp_path:pathlib.Path,
) -> None:
    """
    Where an entry is silent, the one body that replaces it speaks.
    """
    bodies:str = (
        "def one() -> UInt32:\n" +
        "    return two(5)\n" +
        "\n" +
        "def two(amount:UInt8) -> UInt32:\n" +
        "    return UInt32(amount)\n"
    )

    made_up.written(tmp_path, bodies=bodies)
    made_up.patch_file(
        tmp_path,
        "patch.yaml",
        "    - {name: one, what: 'main::first', to: 'better::one'}\n" +
        "    - {name: two, what: 'main::second', to: 'better::two'}\n",
    )

    assert len(project_test.opened(tmp_path, "patch.yaml").patches) == 2

def test_entry_gives_the_types(tmp_path:pathlib.Path) -> None:
    """
    A body need not write what its function's entry says.
    """
    game:pathlib.Path = made_up.written(
        tmp_path,
        extra=THIRD,
        bodies="def up(amount):\n    return amount + 1\n",
    )
    project:pathlib.Path = made_up.patch_file(
        tmp_path,
        "patch.yaml",
        "    - {name: up, what: 'main::third', to: 'better::up'}\n",
    )
    out:pathlib.Path = tmp_path / "out"

    assert cli_test.run("apply", project, "--game", game, "--out", out) == 0

    trace:mips_trace.Trace = mips_trace.Trace(made_up.LOAD + 0x48, STACK)
    trace.poke(made_up.LOAD, cli_test.patched(out))
    trace.registers[4] = 0xABCDEFFF
    trace.registers[31] = RETURN_TO

    for _ in range(20):
        if (trace.pc == RETURN_TO):
            break

        trace.step()

    assert trace.pc == RETURN_TO
    assert trace.registers[2] == 0

@pytest.mark.parametrize("extra, bodies, what, reason", [
    (
        THIRD,
        "def it(amount:UInt16):\n    return amount\n",
        "third",
        "in the body and",
    ),
    (
        "    -   {name: load, namespace: main, address: 0x80100048," +
        " length: 8}\n",
        "from main import load\n" +
        "def it() -> UInt16:\n    return load(UInt16, 0x80100040)\n",
        "first",
        "import it as another name",
    ),
])
def test_entry_and_body_cannot_disagree(
    tmp_path:pathlib.Path,
    extra:str,
    bodies:str,
    what:str,
    reason:str,
) -> None:
    """
    Where the map and a body could mean two things, neither is picked.

    Args:
        tmp_path: a folder
        extra: more of the map
        bodies: the body
        what: the function it replaces
        reason: some of what is said
    """
    made_up.written(tmp_path, extra=extra, bodies=bodies)
    made_up.patch_file(
        tmp_path,
        "patch.yaml",
        f"    - {{name: it, what: 'main::{what}', to: 'better::it'}}\n",
    )

    with pytest.raises(ValueError, match=reason):
        project_test.opened(tmp_path, "patch.yaml")
