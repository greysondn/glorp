"""
Tests of arrays in portable bodies, through projects and the trace.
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

TABLE:str = (
    "    -   {name: table, address: 0x100100, length: 8, type: 'U8[]'}\n" +
    "    -   {name: grid, address: 0x100110, length: 12, type: 'U16[2][3]'}\n"
)
"""
A byte array and a grid of words, in the made-up map.
"""

RETURN_TO:int = 0x80000100
"""
Where a trace's caller is.
"""

STACK:int = 0x801F0000
"""
Its stack pointer.
"""


def with_tables(folder:pathlib.Path) -> None:
    """
    Put the arrays in the map's variables.

    Args:
        folder: where the map is
    """
    path:pathlib.Path = folder / "game.yaml"
    text:str = path.read_text(encoding="utf-8")

    # The variables move off the free space, which grows to the game's end.
    text = text.replace("address: 0x100040", "address: 0x100150")
    text = text.replace("address: 0x100044", "address: 0x100154")
    text = text.replace("end: 0x100040", "end: 0x100080")

    path.write_text(
        text.replace("variables:\n", "variables:\n" + TABLE, 1),
        encoding="utf-8",
    )

def built(
    folder:pathlib.Path,
    bodies:str,
) -> bytes:
    """
    Apply a body over the first function.

    Args:
        folder: a folder
        bodies: the bodies, of which `it` is applied

    Returns:
        the game's bytes after its header
    """
    folder.mkdir(exist_ok=True)

    game:pathlib.Path = made_up.written(folder, bodies=bodies)

    with_tables(folder)

    project:pathlib.Path = made_up.patch_file(
        folder,
        "patch.yaml",
        "    - {name: it, what: 'main::second', to: 'better::it'}\n",
    )
    out:pathlib.Path = folder / "out"

    assert cli_test.run("apply", project, "--game", game, "--out", out) == 0

    ret:bytes = cli_test.patched(out)

    return ret

def ran(game:bytes, registers:dict[int, int]) -> mips_trace.Trace:
    """
    Run the first function.

    Args:
        game: the game's bytes after its header
        registers: what to set first

    Returns:
        the trace, once it has returned
    """
    trace:mips_trace.Trace = mips_trace.Trace(made_up.LOAD + 0x10, STACK)

    trace.poke(made_up.LOAD, game)
    trace.poke(0x80100100, bytes(range(10, 18)))
    trace.poke(
        0x80100110,
        b"".join(number.to_bytes(2, "little") for number in range(100, 106)),
    )

    for register, value in registers.items():
        trace.registers[register] = value

    trace.registers[29] = STACK
    trace.registers[31] = RETURN_TO

    for _ in range(2000):
        if (trace.pc == RETURN_TO):
            break

        trace.step()

    assert trace.pc == RETURN_TO

    return trace

@pytest.mark.parametrize("index", range(8))
def test_an_element_is_read_at_a_run_time_index(
    tmp_path:pathlib.Path,
    index:int,
) -> None:
    """
    Checks that a byte array in the map is read at an index given when
    running.
    """
    game:bytes = built(
        tmp_path,
        "def it(i:U32) -> U32:\n    return U32(table[i])\n",
    )

    assert ran(game, {4: index}).registers[2] == 10 + index

def test_an_element_is_written_at_a_run_time_index(
    tmp_path:pathlib.Path,
) -> None:
    """
    Checks that an element is written at an index given when running and
    the others are left alone.
    """
    game:bytes = built(
        tmp_path,
        "def it(i:U32, v:U8):\n    table[i] = v\n",
    )
    trace:mips_trace.Trace = ran(game, {4: 3, 5: 99})

    assert trace.peek(0x80100100, 8) == bytes([10, 11, 12, 99, 14, 15, 16, 17])

@pytest.mark.parametrize("row, column", [(0, 0), (1, 1), (1, 2), (0, 2)])
def test_a_grid_is_read_with_each_index_at_its_own_step(
    tmp_path:pathlib.Path,
    row:int,
    column:int,
) -> None:
    """
    Checks that an array of arrays steps by a row for the first index and an
    element for the second, with indexes known and not.
    """
    game:bytes = built(
        tmp_path,
        "def it(r:U32, c:U32) -> U32:\n    return U32(grid[r][c])\n",
    )

    assert ran(game, {4: row, 5: column}).registers[2] == (
        100 + row * 3 + column
    )

def test_an_index_known_when_building_is_checked_then(
    tmp_path:pathlib.Path,
) -> None:
    """
    Checks that an index that is a number is loaded at its place, and one
    past the end fails the build.
    """
    game:bytes = built(
        tmp_path / "in",
        "def it() -> U32:\n    return U32(table[5])\n",
    )

    assert ran(game, {}).registers[2] == 15

    (tmp_path / "out").mkdir()
    made_up.written(
        tmp_path / "out",
        bodies="def it() -> U32:\n    return U32(table[8])\n",
    )
    with_tables(tmp_path / "out")
    made_up.patch_file(
        tmp_path / "out",
        "patch.yaml",
        "    - {name: it, what: 'main::second', to: 'better::it'}\n",
    )

    with pytest.raises(IndexError, match="out of range"):
        project_test.opened(tmp_path / "out", "patch.yaml")

def test_an_index_worked_out_twice_has_to_be_plain(
    tmp_path:pathlib.Path,
) -> None:
    """
    Checks that an index whose step is not a power of two, which is worked
    out once for each bit, may not hold another element.
    """
    tmp_path.mkdir(exist_ok=True)
    made_up.written(
        tmp_path,
        bodies="def it(i:U32) -> U32:\n    return U32(grid[table[i]][0])\n",
    )
    with_tables(tmp_path)
    made_up.patch_file(
        tmp_path,
        "patch.yaml",
        "    - {name: it, what: 'main::second', to: 'better::it'}\n",
    )

    with pytest.raises(ValueError, match="write it in a local first"):
        project_test.opened(tmp_path, "patch.yaml")

@pytest.mark.parametrize("source, registers, expected", [
    (
        "def it(i:U32) -> U32:\n" +
        "    a:U8[4] = [5, 6, 7, 8]\n" +
        "    return U32(a[i])\n",
        {4: 2},
        7,
    ),
    (
        "def it(i:U32) -> U32:\n" +
        "    a:U16[3] = 9\n" +
        "    a[1] = 300\n" +
        "    return U32(a[0]) + U32(a[1]) + U32(a[i])\n",
        {4: 2},
        318,
    ),
    (
        "def it(r:U32, c:U32) -> U32:\n" +
        "    g:U8[2][3] = [[1, 2, 3], [4, 5, 6]]\n" +
        "    return U32(g[r][c])\n",
        {4: 1, 5: 2},
        6,
    ),
    (
        "def it(i:U32) -> U32:\n" +
        "    a:U8[40] = 3\n" +
        "    a[39] = 4\n" +
        "    return U32(a[39]) + U32(a[i])\n",
        {4: 7},
        7,
    ),
    (
        "def it(i:U32) -> U32:\n" +
        "    a:S16[2] = [-5, 6]\n" +
        "    return U32(a[i] + 5)\n",
        {4: 0},
        0,
    ),
])
def test_a_local_array_is_kept_in_the_frame(
    tmp_path:pathlib.Path,
    source:str,
    registers:dict[int, int],
    expected:int,
) -> None:
    """
    Checks that a local array, from a list or a fill, is read and written
    at constant and run time indexes, of arrays of arrays too, and that a
    long fill is a loop.
    """
    game:bytes = built(tmp_path, source)

    assert ran(game, registers).registers[2] == expected

@pytest.mark.parametrize("source, reason", [
    ("def it() -> U32:\n    a:U8[2] = [1, 2]\n    return U32(a[2])\n",
     "out of range"),
    ("def it() -> U32:\n    a:U8[2] = [1, 2, 3]\n    return 1\n",
     "no padding"),
    ("def it() -> U32:\n    a:U8[2] = 0\n    b:U8 = a\n    return 1\n",
     "write which element"),
    ("def it() -> U32:\n    a:U8[2] = 0\n    return U32(a[0][1])\n",
     "lengths"),
])
def test_a_local_array_is_refused_when_wrong(
    tmp_path:pathlib.Path,
    source:str,
    reason:str,
) -> None:
    """
    Checks the errors of a local array.
    """
    tmp_path.mkdir(exist_ok=True)
    made_up.written(tmp_path, bodies=source)
    with_tables(tmp_path)
    made_up.patch_file(
        tmp_path,
        "patch.yaml",
        "    - {name: it, what: 'main::second', to: 'better::it'}\n",
    )

    with pytest.raises((ValueError, LookupError), match=reason):
        project_test.opened(tmp_path, "patch.yaml")

def built_with_helper(folder:pathlib.Path, bodies:str) -> bytes:
    """
    Apply `it` over the second function and `put` over the first, which
    `it` calls.

    Args:
        folder: a folder
        bodies: the bodies

    Returns:
        the game's bytes after its header
    """
    folder.mkdir(exist_ok=True)

    game:pathlib.Path = made_up.written(folder, bodies=bodies)

    with_tables(folder)

    project:pathlib.Path = made_up.patch_file(
        folder,
        "patch.yaml",
        "    - {name: put, what: 'main::first', to: 'better::put'}\n" +
        "    - {name: it, what: 'main::second', to: 'better::it'}\n",
    )
    out:pathlib.Path = folder / "out"

    assert cli_test.run("apply", project, "--game", game, "--out", out) == 0

    ret:bytes = cli_test.patched(out)

    return ret

PUT:str = "def put(a:&U8[4], v:U8):\n    a[1] = v\n\n"
"""
A function that writes into an array it is given by reference.
"""

@pytest.mark.parametrize("source, expected", [
    # A reference is the callee's to change: nothing was copied.
    (
        PUT +
        "def it() -> U32:\n" +
        "    a:U8[4] = 0\n" +
        "    put(&a, 9)\n" +
        "    return U32(a[1])\n",
        9,
    ),
    # By value, the callee changes a copy, and the original is as it was.
    (
        "def put(a:U8[2], v:U8):\n    a[1] = v\n\n" +
        "def it() -> U32:\n" +
        "    a:U8[2] = 3\n" +
        "    put(a, 9)\n" +
        "    return U32(a[1])\n",
        3,
    ),
    # An array in the map is given as it is.
    (
        PUT.replace("U8[4]", "U8[8]") +
        "def it() -> U32:\n" +
        "    put(&table, 99)\n" +
        "    return U32(table[1])\n",
        99,
    ),
    # A scalar by reference: a local, whose address is taken.
    (
        "def put(x:&U8, v:U8):\n    x = v\n\n" +
        "def it() -> U32:\n" +
        "    n:U8 = 1\n" +
        "    put(&n, 7)\n" +
        "    return U32(n)\n",
        7,
    ),
])
def test_a_reference_is_the_callers_own_and_a_value_is_a_copy(
    tmp_path:pathlib.Path,
    source:str,
    expected:int,
) -> None:
    """
    Checks that what is given to a reference is the caller's to change, and
    what is given by value is not, for arrays and scalars.
    """
    game:bytes = built_with_helper(tmp_path, source)

    assert ran(game, {}).registers[2] == expected

@pytest.mark.parametrize("source, reason", [
    ("def put(a:&U8[4], v:U8):\n    a[1] = v\n" +
     "def it() -> U32:\n    a:U16[4] = 0\n    put(&a, 1)\n    return 1\n",
     "is passed where U8"),
    ("def put(a:&U8[4], v:U8):\n    a[1] = v\n" +
     "def it() -> U32:\n    a:U8[3] = 0\n    put(&a, 1)\n    return 1\n",
     "is passed where U8"),
    ("def put(a:&U8[4], v:U8):\n    a[1] = v\n" +
     "def it() -> U32:\n    put(1, 1)\n    return 1\n",
     "write &name"),
    ("def put(a:&U8[4], v:U8):\n    a[1] = v\n" +
     "def it() -> U32:\n    a:U8[4] = 0\n    put(a, 1)\n    return 1\n",
     "write &name"),
    ("def put(a:U8[4], v:U8):\n    pass\n" +
     "def it() -> U32:\n    a:U8[4] = 0\n    put(&a, 1)\n    return 1\n",
     "so & is not written"),
    ("def put(a:U8, v:U8):\n    pass\n" +
     "def it() -> U32:\n    n:U8 = 0\n    put(&n, 1)\n    return 1\n",
     "is written where a value is taken"),
    ("def put(x:&U8, v:U8):\n    pass\n" +
     "def it() -> U32:\n    put(5, 1)\n    return 1\n",
     "write &name"),
    ("def put(x:&U8, v:U8):\n    pass\n" +
     "def it() -> U32:\n    put(&5, 1)\n    return 1\n",
     "before a variable's name"),
    ("def put(x:&U8, v:U8):\n    pass\n" +
     "def it() -> U32:\n    n:U16 = 1\n    put(&n, 1)\n    return 1\n",
     "is passed where U8"),
    ("def put(a:U8[], v:U8):\n    pass\n" +
     "def it(b:U8[]) -> U32:\n    put(b, 1)\n    return 1\n",
     "no length known"),
    ("def put(a:U8[2]) -> U8:\n    return a[0]\n" +
     "def it() -> U32:\n    a:U8[2] = 0\n" +
     "    while put(a) < 1:\n        a[0] = 1\n    return 1\n",
     "not allowed in a condition"),
    ("def put():\n    pass\n" +
     "def it() -> U32:\n    a:U8[2] = 0\n    b:U8 = &a\n    return 1\n",
     "write &name|arguments of a call"),
    ("def put(x:&U8):\n    pass\n" +
     "def it() -> U32:\n    n:&U8 = 1\n    return 1\n",
     "Expected symbol"),
])
def test_passing_is_refused_when_it_does_not_fit(
    tmp_path:pathlib.Path,
    source:str,
    reason:str,
) -> None:
    """
    Checks that a reference is written at both ends and has to match, in
    its element and lengths, and that nothing but a variable is one.
    """
    tmp_path.mkdir(exist_ok=True)
    made_up.written(tmp_path, bodies=source)
    with_tables(tmp_path)
    made_up.patch_file(
        tmp_path,
        "patch.yaml",
        "    - {name: put, what: 'main::first', to: 'better::put'}\n" +
        "    - {name: it, what: 'main::second', to: 'better::it'}\n",
    )

    with pytest.raises((ValueError, LookupError), match=reason):
        project_test.opened(tmp_path, "patch.yaml")
