"""
Tests of functions that no patch binds, placed in free space.
"""

import pathlib

import pytest

from .. import (
    cli_test,
    made_up,
    mips_trace,
)
from . import array_test


def built_unbound(folder:pathlib.Path, bodies:str) -> bytes:
    """
    Apply `it` over the second function. Anything else it calls is bound
    to no address.

    Args:
        folder: a folder
        bodies: the bodies

    Returns:
        the game's bytes after its header
    """
    folder.mkdir(exist_ok=True)

    game:pathlib.Path = array_test.written(folder, bodies=bodies)

    array_test.with_tables(folder)

    project:pathlib.Path = made_up.patch_file(
        folder,
        "patch.yaml",
        "    - {name: it, what: 'main::second', to: 'better::it'}\n",
    )
    out:pathlib.Path = folder / "out"

    assert cli_test.run("apply", project, "--game", game, "--out", out) == 0

    ret:bytes = cli_test.patched(out)

    return ret

@pytest.mark.parametrize("source, registers, expected", [
    # A function that is called, and gives a value back.
    ("def twice(x:UInt32) -> UInt32:\n    return x + x\n\n" +
     "def it(a:UInt32) -> UInt32:\n    return twice(a) + 1\n",
     {4: 20}, 41),
    # One that calls another that is placed too.
    ("def twice(x:UInt32) -> UInt32:\n    return x + x\n\n" +
     "def four(x:UInt32) -> UInt32:\n    return twice(twice(x))\n\n" +
     "def it(a:UInt32) -> UInt32:\n    return four(a)\n",
     {4: 5}, 20),
    # One that writes through a reference.
    ("def put(a:&UInt8[8], v:UInt8):\n    a[2] = v\n\n" +
     "def it() -> UInt32:\n    put(&table, 77)\n    return UInt32(table[2])\n",
     {}, 77),
])
def test_a_function_nothing_binds_is_placed_in_free_space(
    tmp_path:pathlib.Path,
    source:str,
    registers:dict[int, int],
    expected:int,
) -> None:
    """
    Checks that a function with no patch is placed where it is called
    from, and runs.
    """
    trace:mips_trace.Trace = array_test.ran(
        built_unbound(tmp_path, source),
        registers,
    )

    assert trace.registers[2] == expected
