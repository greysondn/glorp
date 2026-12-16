"""
Tests of the coverage gate, on the made-up game of project_test.

Main stores to seen, at 0x7E0010, with an sta long. Every address, name
and byte is invented.
"""

import pathlib

import pytest

from ... import context
from .. import cli_test
from . import (
    graph_test,
    project_test,
)

glorp = context.glorp

WATCHED:str = (
    "    - {address: 0x7E0010, kind: watched, length: 2, label: seen}\n"
)
"""
The range that is watched: seen.
"""

STORE:bytes = bytes((0x8F, 0x10, 0x00, 0x7E))
"""
sta long to seen.
"""


def stored_at(image:bytes) -> int:
    """
    Find main's store to seen.

    Args:
        image: the game

    Returns:
        its address
    """
    ret:int = project_test.MAIN + image.index(STORE)

    return ret

def gated(
    folder:pathlib.Path,
    capsys:pytest.CaptureFixture[str],
    said:str,
    data:bytes|None=None,
) -> tuple[int, str]:
    """
    Apply nothing to the game, through the gate.

    Args:
        folder: where to work
        capsys: what captures the command's output
        said: the annotations past the widths
        data: the game, or None for the made-up one

    Returns:
        the exit status and what was said to be wrong
    """
    if (data is None):
        data = project_test.cartridge()

    project, game = project_test.written(
        folder,
        "    []\n",
        said=project_test.SAID + said,
        data=data,
    )
    status:int = cli_test.run("apply", project, "-g", game, "-o", folder / "out")
    ret:tuple[int, str] = (status, capsys.readouterr().err)

    return ret

def test_accounted_store_passes(
    tmp_path:pathlib.Path,
    capsys:pytest.CaptureFixture[str],
) -> None:
    """
    Main's store, accounted for, is all there is.
    """
    at:int = stored_at(project_test.cartridge())
    status, _ = gated(
        tmp_path,
        capsys,
        WATCHED + f"    - {{address: {at:#x}, kind: accounted}}\n",
    )

    assert (status == 0)

def test_unaccounted_store_is_refused(
    tmp_path:pathlib.Path,
    capsys:pytest.CaptureFixture[str],
) -> None:
    """
    Nothing accounts for main's store.
    """
    status, said = gated(tmp_path, capsys, WATCHED)

    assert (status == 1)
    assert ("nothing accounts for it" in said)
    assert ("(followed)" in said)

def test_account_with_no_access_is_refused(
    tmp_path:pathlib.Path,
    capsys:pytest.CaptureFixture[str],
) -> None:
    """
    An account one byte off is of nothing, and the store is unaccounted.
    """
    at:int = stored_at(project_test.cartridge()) + 1
    status, said = gated(
        tmp_path,
        capsys,
        WATCHED + f"    - {{address: {at:#x}, kind: accounted}}\n",
    )

    assert (status == 1)
    assert ("none to a watched range is there" in said)

@pytest.mark.parametrize("marked, status", [(False, 1), (True, 0)])
def test_swept_store_is_found_unless_it_is_data(
    tmp_path:pathlib.Path,
    capsys:pytest.CaptureFixture[str],
    marked:bool,
    status:int,
) -> None:
    """
    A store in code nothing reaches is found, and data marks settle it.

    Args:
        tmp_path: a folder
        capsys: what captures the command's output
        marked: whether inline_data says it is data
        status: what the command ends with
    """
    data:bytes = graph_test.patched(0x808700, STORE)
    at:int = stored_at(data)
    said:str = WATCHED + f"    - {{address: {at:#x}, kind: accounted}}\n"

    if (marked):
        said += "    - {address: 0x808700, kind: inline_data, length: 4}\n"

    found, message = gated(tmp_path, capsys, said, data)

    assert (found == status)

    if (not marked):
        assert ("(swept)" in message)

def test_block_move_into_the_bank_is_found(
    tmp_path:pathlib.Path,
    capsys:pytest.CaptureFixture[str],
) -> None:
    """
    An mvn whose source bank is watched is a move, and is gated.
    """
    data:bytes = graph_test.patched(0x808700, bytes((0x54, 0x7F, 0x7E)))
    at:int = stored_at(data)
    status, said = gated(
        tmp_path,
        capsys,
        WATCHED + f"    - {{address: {at:#x}, kind: accounted}}\n",
        data,
    )

    assert (status == 1)
    assert ("mvn at snes 0x808700" in said)

def test_what_cannot_be_judged_is_counted(
    tmp_path:pathlib.Path,
    capsys:pytest.CaptureFixture[str],
) -> None:
    """
    An indirect store is told as not judged, and does not fail the gate.
    """
    data:bytes = graph_test.patched(0x808700, bytes((0x91, 0x20)))
    status, said = gated(tmp_path, capsys, WATCHED, data)

    assert (status == 1)
    assert ("could not be judged" in said)

def test_site_accounts_for_its_access(
    tmp_path:pathlib.Path,
    capsys:pytest.CaptureFixture[str],
) -> None:
    """
    A site at main's store accounts for it, so the gate passes.
    """
    at:int = stored_at(project_test.cartridge())
    project, game = project_test.written(
        tmp_path,
        "    -   name: known store\n" +
        "        site:\n" +
        f"            address: {at:#x}\n" +
        "            state: {m: 0}\n" +
        "            expect: sta\n" +
        "            change: track\n",
        said=project_test.SAID + WATCHED,
    )

    assert (cli_test.run(
        "apply", project, "-g", game, "-o", tmp_path / "out",
    ) == 0)
