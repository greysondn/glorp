"""
Tests of arrays in portable bodies, through projects and the trace.
"""

import pathlib
from typing import Any

import pytest

from ... import context
from .. import (
    cli_test,
    made_up,
    mips_trace,
    project_test,
)

from glorp import portable

glorp = context.glorp

TABLE:str = (
    "    -   {name: table, address: 0x100300, length: 8, type: 'UInt8[]'}\n" +
    "    -   {name: grid, address: 0x100310, length: " +
    "12, type: 'UInt16[2][3]'}\n"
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


def written(folder:pathlib.Path, bodies:str) -> pathlib.Path:
    """
    Write the made-up game, longer than usual so that bodies fit, with its
    map and bodies.

    Args:
        folder: the folder
        bodies: the bodies

    Returns:
        the game's file
    """
    ret:pathlib.Path = folder / "GAME.EXE"
    data:bytes = made_up.executable(size=0x200)
    ret.write_bytes(data)
    (folder / "game.yaml").write_text(
        made_up.MAP.format(
            sha1=glorp.image.checksum(data),
            grade="unreached",
            extra="",
        ),
        encoding="utf-8",
    )
    (folder / "better.glorp").write_text(bodies, encoding="utf-8")

    return ret

def with_tables(folder:pathlib.Path) -> None:
    """
    Put the arrays in the map's variables.

    Args:
        folder: where the map is
    """
    path:pathlib.Path = folder / "game.yaml"
    text:str = path.read_text(encoding="utf-8")

    # The variables move off the free space, which grows to the game's end,
    # and the first function has room for a longer helper.
    text = text.replace("address: 0x100040", "address: 0x100250")
    text = text.replace("address: 0x100044", "address: 0x100254")
    text = text.replace("start: 0x100020", "start: 0x100040")
    text = text.replace("end: 0x100040", "end: 0x100200")
    text = text.replace(
        "address: 0x80100010\n        length: 0x10",
        "address: 0x80100030\n        length: 0x10",
    )
    text = text.replace(
        "address: 0x80100000\n        length: 0x10",
        "address: 0x80100000\n        length: 0x30",
    )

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

    game:pathlib.Path = written(folder, bodies=bodies)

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
    trace:mips_trace.Trace = mips_trace.Trace(made_up.LOAD + 0x30, STACK)

    trace.poke(made_up.LOAD, game)
    trace.poke(0x80100300, bytes(range(10, 18)))
    trace.poke(0x80100320, bytes(range(40, 60)))
    trace.poke(0x80100340, bytes(range(60, 70)))
    trace.poke(
        0x80100310,
        b"".join(number.to_bytes(2, "little") for number in range(100, 106)),
    )

    for register, value in registers.items():
        trace.registers[register] = value

    trace.registers[29] = STACK
    trace.registers[31] = RETURN_TO

    trace.steps = 0

    for _ in range(2000):
        if (trace.pc == RETURN_TO):
            break

        trace.step()
        trace.steps += 1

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
        "def it(i:UInt32) -> UInt32:\n    return UInt32(table[i])\n",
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
        "def it(i:UInt32, v:UInt8):\n    table[i] = v\n",
    )
    trace:mips_trace.Trace = ran(game, {4: 3, 5: 99})

    assert trace.peek(0x80100300, 8) == bytes([10, 11, 12, 99, 14, 15, 16, 17])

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
        "def it(r:UInt32, c:UInt32) -> UInt32:\n" +
        "    return UInt32(grid[r][c])\n",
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
        "def it() -> UInt32:\n    return UInt32(table[5])\n",
    )

    assert ran(game, {}).registers[2] == 15

    (tmp_path / "out").mkdir()
    written(
        tmp_path / "out",
        bodies="def it() -> UInt32:\n    return UInt32(table[8])\n",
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
    written(
        tmp_path,
        bodies="def it(i:UInt32) -> UInt32:\n" +
        "    return UInt32(grid[table[i]][0])\n",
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
        "def it(i:UInt32) -> UInt32:\n" +
        "    a:UInt8[4] = [5, 6, 7, 8]\n" +
        "    return UInt32(a[i])\n",
        {4: 2},
        7,
    ),
    (
        "def it(i:UInt32) -> UInt32:\n" +
        "    a:UInt16[3] = 9\n" +
        "    a[1] = 300\n" +
        "    return UInt32(a[0]) + UInt32(a[1]) + UInt32(a[i])\n",
        {4: 2},
        318,
    ),
    (
        "def it(r:UInt32, c:UInt32) -> UInt32:\n" +
        "    g:UInt8[2][3] = [[1, 2, 3], [4, 5, 6]]\n" +
        "    return UInt32(g[r][c])\n",
        {4: 1, 5: 2},
        6,
    ),
    (
        "def it(i:UInt32) -> UInt32:\n" +
        "    a:UInt8[40] = 3\n" +
        "    a[39] = 4\n" +
        "    return UInt32(a[39]) + UInt32(a[i])\n",
        {4: 7},
        7,
    ),
    (
        "def it(i:UInt32) -> UInt32:\n" +
        "    a:Int16[2] = [-5, 6]\n" +
        "    return UInt32(a[i] + 5)\n",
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
    ("def it() -> UInt32:\n    a:UInt8[2] = [1, 2]\n    return UInt32(a[2])\n",
     "out of range"),
    ("def it() -> UInt32:\n    a:UInt8[2] = [1, 2, 3]\n    return 1\n",
     "no padding"),
    ("def it() -> UInt32:\n    a:UInt8[2] = 0\n    b:UInt8 = a\n" +
    "    return 1\n",
     "write which element"),
    ("def it() -> UInt32:\n    a:UInt8[2] = 0\n    return UInt32(a[0][1])\n",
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
    written(tmp_path, bodies=source)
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

    game:pathlib.Path = written(folder, bodies=bodies)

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

PUT:str = "def put(a:&UInt8[4], v:UInt8):\n    a[1] = v\n\n"
"""
A function that writes into an array it is given by reference.
"""

@pytest.mark.parametrize("source, expected", [
    # A reference is the callee's to change: nothing was copied.
    (
        PUT +
        "def it() -> UInt32:\n" +
        "    a:UInt8[4] = 0\n" +
        "    put(&a, 9)\n" +
        "    return UInt32(a[1])\n",
        9,
    ),
    # By value, the callee changes a copy, and the original is as it was.
    (
        "def put(a:UInt8[2], v:UInt8):\n    a[1] = v\n\n" +
        "def it() -> UInt32:\n" +
        "    a:UInt8[2] = 3\n" +
        "    put(a, 9)\n" +
        "    return UInt32(a[1])\n",
        3,
    ),
    # An array in the map is given as it is.
    (
        PUT.replace("UInt8[4]", "UInt8[8]") +
        "def it() -> UInt32:\n" +
        "    put(&table, 99)\n" +
        "    return UInt32(table[1])\n",
        99,
    ),
    # By value, a write to a scalar parameter reaches nothing outside.
    (
        "def put(x:UInt8, v:UInt8):\n    x = 0\n\n" +
        "def it() -> UInt32:\n" +
        "    n:UInt8 = 1\n" +
        "    put(n, 7)\n" +
        "    return UInt32(n)\n",
        1,
    ),
    # A scalar by reference: a local, whose address is taken.
    (
        "def put(x:&UInt8, v:UInt8):\n    x = v\n\n" +
        "def it() -> UInt32:\n" +
        "    n:UInt8 = 1\n" +
        "    put(&n, 7)\n" +
        "    return UInt32(n)\n",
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
    ("def put(a:&UInt8[4], v:UInt8):\n    a[1] = v\n" +
     "def it() -> UInt32:\n    a:UInt16[4] = 0\n    put(&a, 1)\n" +
     "    return 1\n",
     "is passed where UInt8"),
    ("def put(a:&UInt8[4], v:UInt8):\n    a[1] = v\n" +
     "def it() -> UInt32:\n    a:UInt8[3] = 0\n    put(&a, 1)\n    return 1\n",
     "is passed where UInt8"),
    ("def put(a:&UInt8[4], v:UInt8):\n    a[1] = v\n" +
     "def it() -> UInt32:\n    put(1, 1)\n    return 1\n",
     "write &name"),
    ("def put(a:&UInt8[4], v:UInt8):\n    a[1] = v\n" +
     "def it() -> UInt32:\n    a:UInt8[4] = 0\n    put(a, 1)\n    return 1\n",
     "write &name"),
    ("def put(a:UInt8[4], v:UInt8):\n    pass\n" +
     "def it() -> UInt32:\n    a:UInt8[4] = 0\n    put(&a, 1)\n    return 1\n",
     "so & is not written"),
    ("def put(a:UInt8, v:UInt8):\n    pass\n" +
     "def it() -> UInt32:\n    n:UInt8 = 0\n    put(&n, 1)\n    return 1\n",
     "is written where a value is taken"),
    ("def put(x:&UInt8, v:UInt8):\n    pass\n" +
     "def it() -> UInt32:\n    put(5, 1)\n    return 1\n",
     "write &name"),
    ("def put(x:&UInt8, v:UInt8):\n    pass\n" +
     "def it() -> UInt32:\n    put(&5, 1)\n    return 1\n",
     "before a variable's name"),
    ("def put(x:&UInt8, v:UInt8):\n    pass\n" +
     "def it() -> UInt32:\n    n:UInt16 = 1\n    put(&n, 1)\n    return 1\n",
     "is passed where UInt8"),
    ("def put(a:UInt8[], v:UInt8):\n    pass\n" +
     "def it(b:UInt8[]) -> UInt32:\n    put(b, 1)\n    return 1\n",
     "no length known"),
    ("def put(a:UInt8[2]) -> UInt8:\n    return a[0]\n" +
     "def it() -> UInt32:\n    a:UInt8[2] = 0\n" +
     "    while (put(a) < 1):\n        a[0] = 1\n    return 1\n",
     "not allowed in a condition"),
    ("def put():\n    pass\n" +
     "def it() -> UInt32:\n    a:UInt8[2] = 0\n    b:UInt8 = &a\n" +
     "    return 1\n",
     "write &name|arguments of a call"),
    ("def put(x:&UInt8):\n    pass\n" +
     "def it() -> UInt32:\n    n:&UInt8 = 1\n    return 1\n",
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
    written(tmp_path, bodies=source)
    with_tables(tmp_path)
    made_up.patch_file(
        tmp_path,
        "patch.yaml",
        "    - {name: put, what: 'main::first', to: 'better::put'}\n" +
        "    - {name: it, what: 'main::second', to: 'better::it'}\n",
    )

    with pytest.raises((ValueError, LookupError), match=reason):
        project_test.opened(tmp_path, "patch.yaml")

@pytest.mark.parametrize("helper, call, expected", [
    # Only read: nothing to tell from a copy.
    ("def put(a:UInt8[2]) -> UInt32:\n    return UInt32(a[1])\n\n",
     "put(a)", 4),
    # Written: the callee changes a copy, and the original stays as it was.
    ("def put(a:UInt8[2]) -> UInt32:\n    a[1] = 9\n" +
    "    return UInt32(a[1])\n\n",
     "put(a) + UInt32(a[1])", 13),
    # Read, but a reference to the same array is also given.
    ("def put(a:UInt8[2], b:&UInt8[2]) -> UInt32:\n" +
     "    b[1] = 9\n    return UInt32(a[1])\n\n",
     "put(a, &a)", 4),
])
def test_a_value_has_the_same_answer_whether_or_not_it_was_copied(
    tmp_path:pathlib.Path,
    helper:str,
    call:str,
    expected:int,
) -> None:
    """
    Checks that what is given by value never lets the callee change the
    caller's array, whichever way it is passed, with the answer the one the
    copy would give.
    """
    game:bytes = built_with_helper(
        tmp_path,
        helper +
        "def it() -> UInt32:\n" +
        "    a:UInt8[2] = [3, 4]\n" +
        f"    return {call}\n",
    )

    assert ran(game, {}).registers[2] == expected

def stores_in(helper:str, call:str) -> int:
    """
    Check a caller against a callee, and count the stores that copy.

    Args:
        helper: the callee, and what it may call
        call: the expression that calls it

    Returns:
        how many stores the caller has, which are the array's start values
        (2) and any copy of it
    """
    tree:Any = glorp.lexparse.Parser().parse(
        glorp.lexparse.Lexer().tokenize(
            helper +
            "def it() -> UInt32:\n" +
            "    a:UInt8[2] = [3, 4]\n" +
            f"    return {call}\n"
        ),
        namespace="main",
        main_isa="mips_i",
    )
    bodies:dict[str, Any] = {body.name: body for body in tree.body}
    functions:dict[str, Any] = {}
    symbols:dict[str, Any] = {}

    for place, (name, body) in enumerate(bodies.items()):
        symbols[f"main.{name}"] = glorp.address.Address(
            "psx", None, 0x80100000 + place * 0x100,
        )
        functions[f"main.{name}"] = portable.Declared(
            args=None,
            returns=None,
            convention=None,
            defaults={},
            body=body,
            where=name,
        )

    scope:portable.Scope = portable.Scope(symbols, {}, functions, "little")
    caller:Any = bodies["it"]
    checked:portable.Checked = portable.Checker(
        caller,
        scope,
        "UInt32",
        functions["main.it"],
    ).check()
    ret:int = sum(
        1 for node in glorp.lexparse.ast.statements_in(checked.function.body)
        if (isinstance(node, glorp.lexparse.ast.ASTFunctionCall)) and
        (node.name == "store")
    )

    return ret

@pytest.mark.parametrize("helper, call, copies", [
    ("def put(a:UInt8[2]) -> UInt32:\n" +
    "    return UInt32(a[1])\n", "put(a)", False),
    ("def put(a:UInt8[2]) -> UInt32:\n    a[1] = 9\n    return UInt32(a[1])\n",
     "put(a)", True),
    ("def put(a:UInt8[2], b:&UInt8[2]) -> UInt32:\n    return UInt32(a[1])\n",
     "put(a, &a)", True),
    ("def put(a:UInt8[2]) -> UInt32:\n    inner(&a)\n" +
    "    return UInt32(a[1])\n" +
     "def inner(b:&UInt8[2]):\n    b[1] = 9\n", "put(a)", True),
    ("def put(a:UInt8[2]) -> UInt32:\n    inner(&a)\n" +
    "    return UInt32(a[1])\n" +
     "def inner(b:&UInt8[2]):\n    pass\n", "put(a)", False),
    ("def put(a:UInt8[2]) -> UInt32:\n    inner(a)\n" +
    "    return UInt32(a[1])\n" +
     "def inner(b:UInt8[2]):\n    b[1] = 9\n", "put(a)", False),
])
def test_a_copy_is_skipped_only_where_nobody_could_tell(
    helper:str,
    call:str,
    copies:bool,
) -> None:
    """
    Checks, on what checking writes, that an array given by value to a
    callee is copied only when the callee may write it, passes it by
    reference to what may, or the same statement holds a reference to it.
    """
    wanted:int = 2

    if (copies):
        wanted += 2

    assert (stores_in(helper, call) == wanted)

def ran_helped(source:str, folder:pathlib.Path, registers:dict) -> Any:
    """
    Build with a helper and run `it`.

    Args:
        source: the bodies
        folder: a folder
        registers: what to set first

    Returns:
        the trace
    """
    return ran(built_with_helper(folder, source), registers)

def test_an_element_is_given_by_reference(tmp_path:pathlib.Path) -> None:
    """
    Checks that `&a[2]` gives the element of a local array, and only it
    changes.
    """
    trace = ran_helped(
        "def put(x:&UInt8, v:UInt8):\n    x = v\n\n" +
        "def it() -> UInt32:\n" +
        "    a:UInt8[4] = 1\n" +
        "    put(&a[2], 7)\n" +
        "    return UInt32(a[0]) + (UInt32(a[1]) << 4) + (UInt32(a[2]) " +
        "<< 8) + " +
        "(UInt32(a[3]) << 12)\n",
        tmp_path,
        {},
    )

    assert trace.registers[2] == 1 + 16 + 7 * 256 + 4096

@pytest.mark.parametrize("source, address, expected", [
    # An element in the map, at a run time index.
    (
        "def put(x:&UInt8, v:UInt8):\n    x = v\n\n" +
        "def it(i:UInt32):\n    put(&table[i], 99)\n",
        0x80100300,
        bytes([10, 11, 12, 99, 14, 15, 16, 17]),
    ),
    # A word of a grid.
    (
        "def put(x:&UInt16, v:UInt16):\n    x = v\n\n" +
        "def it(i:UInt32):\n    put(&grid[1][2], 999)\n",
        0x80100310,
        b"".join(
            number.to_bytes(2, "little")
            for number in (100, 101, 102, 103, 104, 999)
        ),
    ),
    # A row of the grid, by reference, is written by its callee.
    (
        "def put(r:&UInt16[3], v:UInt16):\n    r[1] = v\n\n" +
        "def it(i:UInt32):\n    put(&grid[1], 7)\n",
        0x80100310,
        b"".join(
            number.to_bytes(2, "little")
            for number in (100, 101, 102, 103, 7, 105)
        ),
    ),
])
def test_an_element_or_row_in_the_map_is_given_by_reference(
    tmp_path:pathlib.Path,
    source:str,
    address:int,
    expected:bytes,
) -> None:
    """
    Checks that a reference to an element or a row of an array in the map
    is that place itself.
    """
    trace = ran_helped(source, tmp_path, {4: 3})

    assert trace.peek(address, len(expected)) == expected

@pytest.mark.parametrize("source, registers, expected", [
    # A row of a local grid, by value.
    (
        "def put(r:UInt8[3]) -> UInt32:\n    return UInt32(r[2])\n\n" +
        "def it() -> UInt32:\n" +
        "    g:UInt8[2][3] = [[1, 2, 3], [4, 5, 6]]\n" +
        "    return put(g[1])\n",
        {},
        6,
    ),
    # At a run time index.
    (
        "def put(r:UInt8[3]) -> UInt32:\n    return UInt32(r[1])\n\n" +
        "def it(i:UInt32) -> UInt32:\n" +
        "    g:UInt8[2][3] = [[1, 2, 3], [4, 5, 6]]\n" +
        "    return put(g[i])\n",
        {4: 0},
        2,
    ),
    (
        "def put(r:UInt8[3]) -> UInt32:\n    return UInt32(r[1])\n\n" +
        "def it(i:UInt32) -> UInt32:\n" +
        "    g:UInt8[2][3] = [[1, 2, 3], [4, 5, 6]]\n" +
        "    return put(g[i])\n",
        {4: 1},
        5,
    ),
    # A row of a grid in the map, by value, is copied.
    (
        "def put(r:UInt16[3]) -> UInt32:\n    return UInt32(r[1])\n\n" +
        "def it(i:UInt32) -> UInt32:\n    return put(grid[1])\n",
        {},
        104,
    ),
    # A row of a grid passed in by reference, given on by value.
    (
        "def put(r:UInt16[3]) -> UInt32:\n    return UInt32(r[2])\n\n" +
        "def it(i:UInt32) -> UInt32:\n    return put(grid[0])\n",
        {},
        102,
    ),
])
def test_a_row_is_given_by_value(
    tmp_path:pathlib.Path,
    source:str,
    registers:dict[int, int],
    expected:int,
) -> None:
    """
    Checks that a row of an array of arrays is given as an array of its own,
    for a local, for the map's, and at an index known only when running.
    """
    trace = ran_helped(source, tmp_path, registers)

    assert trace.registers[2] == expected

def test_a_row_by_reference_is_the_locals_own(
    tmp_path:pathlib.Path,
) -> None:
    """
    Checks that a callee changes a local grid's row through a reference and
    not the other row.
    """
    trace = ran_helped(
        "def put(r:&UInt8[3], v:UInt8):\n    r[0] = v\n\n" +
        "def it() -> UInt32:\n" +
        "    g:UInt8[2][3] = 1\n" +
        "    put(&g[1], 9)\n" +
        "    return UInt32(g[0][0]) + (UInt32(g[1][0]) << 4)\n",
        tmp_path,
        {},
    )

    assert trace.registers[2] == 1 + 9 * 16

@pytest.mark.parametrize("source, reason", [
    ("def put():\n    pass\n" +
     "def it() -> UInt32:\n    g:UInt8[2][3] = 0\n    x:UInt8 = g[1]\n" +
     "    return 1\n",
     "is a row"),
    ("def put():\n    pass\n" +
     "def it() -> UInt32:\n    return UInt32(grid[1])\n",
     "is a row"),
    ("def put(x:&UInt8):\n    pass\n" +
     "def it() -> UInt32:\n    g:UInt8[2][3] = 0\n    put(&g[1][2][0])\n" +
     "    return 1\n",
     "indexes"),
    ("def put(r:UInt8[3]) -> UInt32:\n    return 1\n" +
     "def it() -> UInt32:\n    g:UInt8[2][4] = 0\n    return put(g[1])\n",
     "is passed where UInt8"),
    ("def put(r:UInt8[3]) -> UInt32:\n    return 1\n" +
     "def it() -> UInt32:\n    g:UInt8[2][3] = 0\n" +
     "    return put(g[table[0]])\n",
     "worked out more than once"),
    ("def put(x:&UInt8):\n    pass\n" +
     "def it() -> UInt32:\n    g:UInt8[2][3] = 0\n    put(&g[1])\n" +
     "    return 1\n",
     "is passed where UInt8"),
])
def test_a_row_is_refused_where_it_does_not_fit(
    tmp_path:pathlib.Path,
    source:str,
    reason:str,
) -> None:
    """
    Checks that a row is no value, and one given on has to be what is taken.
    """
    tmp_path.mkdir(exist_ok=True)
    written(tmp_path, bodies=source)
    with_tables(tmp_path)
    made_up.patch_file(
        tmp_path,
        "patch.yaml",
        "    - {name: put, what: 'main::first', to: 'better::put'}\n" +
        "    - {name: it, what: 'main::second', to: 'better::it'}\n",
    )

    with pytest.raises((ValueError, LookupError), match=reason):
        project_test.opened(tmp_path, "patch.yaml")

@pytest.mark.parametrize("source, address, expected", [
    ("def it():\n    table = [1, 2, 3, 4, 5, 6, 7, 8]\n",
     0x80100300, bytes([1, 2, 3, 4, 5, 6, 7, 8])),
    ("def it():\n    table = 5\n",
     0x80100300, bytes([5] * 8)),
    ("def it(i:UInt32):\n    table = UInt8(i)\n",
     0x80100300, bytes([3] * 8)),
    ("def it():\n    grid = [[1, 2, 3], [4, 5, 6]]\n",
     0x80100310,
     b"".join(n.to_bytes(2, "little") for n in (1, 2, 3, 4, 5, 6))),
    ("def it():\n    grid = 9\n",
     0x80100310,
     b"".join(n.to_bytes(2, "little") for n in (9,) * 6)),
])
def test_a_list_or_fill_is_assigned_to_a_whole_map_array(
    tmp_path:pathlib.Path,
    source:str,
    address:int,
    expected:bytes,
) -> None:
    """
    Checks that a list or a number assigned to an array in the map writes
    every element.
    """
    game:bytes = built(tmp_path, source)
    trace:mips_trace.Trace = ran(game, {4: 3})

    assert trace.peek(address, len(expected)) == expected

def test_a_map_array_is_refused_a_list_of_the_wrong_length(
    tmp_path:pathlib.Path,
) -> None:
    """
    Checks that a list that is not as long as the map's array is refused.
    """
    tmp_path.mkdir(exist_ok=True)
    written(tmp_path, bodies="def it():\n    table = [1, 2]\n")
    with_tables(tmp_path)
    made_up.patch_file(
        tmp_path,
        "patch.yaml",
        "    - {name: it, what: 'main::second', to: 'better::it'}\n",
    )

    with pytest.raises((ValueError, LookupError), match="a list of 2"):
        project_test.opened(tmp_path, "patch.yaml")

PHYSICS:str = (
    "class Phys:\n" +
    "    mode:UInt8\n" +
    "    force:UInt8[3]\n" +
    "    grid:UInt16[2][3]\n" +
    "    flags:Bool[2]\n" +
    "    gain:UFixed16F8\n\n" +
    "class Voice:\n" +
    "    pitch:UInt16\n" +
    "    volume:UInt8\n" +
    "    table:UInt8[2]\n\n"
)
"""
A struct with arrays in it, held by a variable in the map.
"""

def built_with_struct(
    folder:pathlib.Path,
    bodies:str,
    helper:bool=False,
) -> bytes:
    """
    Apply `it` over the second function, with a variable in the map that is
    an instance of a struct with arrays.

    Args:
        folder: a folder
        bodies: the bodies, after the struct
        helper: whether `put` is applied over the first function too

    Returns:
        the game's bytes after its header
    """
    folder.mkdir(exist_ok=True)

    game:pathlib.Path = written(folder, bodies=PHYSICS + bodies)

    with_tables(folder)

    path:pathlib.Path = folder / "game.yaml"

    path.write_text(
        path.read_text(encoding="utf-8").replace(
            "variables:\n",
            "variables:\n    -   {name: phys, address: 0x100320, " +
            "length: 20, type: 'better::Phys'}\n" +
            "    -   {name: voices, address: 0x100340, length: 10, " +
            "type: 'better::Voice[2]'}\n" +
            "    -   {name: flags, address: 0x100350, length: 3, " +
            "type: 'Bool[]'}\n",
            1,
        ),
        encoding="utf-8",
    )

    project:pathlib.Path = made_up.patch_file(
        folder,
        "patch.yaml",
        (
            "    - {name: put, what: 'main::first', to: 'better::put'}\n"
            if (helper) else ""
        ) +
        "    - {name: it, what: 'main::second', to: 'better::it'}\n",
    )
    out:pathlib.Path = folder / "out"

    assert cli_test.run("apply", project, "--game", game, "--out", out) == 0

    ret:bytes = cli_test.patched(out)

    return ret

@pytest.mark.parametrize("source, registers, expected", [
    ("def it(i:UInt32) -> UInt32:\n" +
    "    return UInt32(phys.force[i])\n", {4: 2}, 43),
    ("def it(i:UInt32) -> UInt32:\n" +
    "    return UInt32(phys.force[1])\n", {4: 0}, 42),
    ("def it(i:UInt32, j:UInt32) -> UInt32:\n" +
    "    return UInt32(phys.grid[i][j])\n",
     {4: 1, 5: 1},
     int.from_bytes(bytes([44 + 8, 44 + 9]), "little")),
])
def test_an_element_of_a_struct_field_array_is_read(
    tmp_path:pathlib.Path,
    source:str,
    registers:dict[int, int],
    expected:int,
) -> None:
    """
    Checks that an element of an array field of a struct in the map is read,
    at an index known when building and one known when running.
    """
    trace:mips_trace.Trace = ran(
        built_with_struct(tmp_path, source),
        registers,
    )

    assert trace.registers[2] == expected

@pytest.mark.parametrize("source, expected", [
    ("def it(i:UInt32):\n    phys.force[i] = 99\n",
     bytes([40, 41, 42, 99])),
    ("def it(i:UInt32):\n    phys.force = 7\n",
     bytes([40, 7, 7, 7])),
    ("def it(i:UInt32):\n    phys.force = [1, 2, 3]\n",
     bytes([40, 1, 2, 3])),
])
def test_a_struct_field_array_is_written(
    tmp_path:pathlib.Path,
    source:str,
    expected:bytes,
) -> None:
    """
    Checks that an element, a fill and a list are written to a struct's
    array field, and nothing past it.
    """
    trace:mips_trace.Trace = ran(
        built_with_struct(tmp_path, source),
        {4: 2},
    )

    assert trace.peek(0x80100320, 4) == expected
    assert trace.peek(0x80100324, 4) == bytes(range(44, 48))

@pytest.mark.parametrize("source, expected", [
    # By reference, the field itself is changed.
    ("def put(a:&UInt8[3], v:UInt8):\n    a[1] = v\n\n" +
     "def it():\n    put(&phys.force, 9)\n",
     bytes([40, 41, 9, 43])),
    # A row of the field's grid, by reference.
    ("def put(r:&UInt16[3], v:UInt16):\n    r[0] = v\n\n" +
     "def it():\n    put(&phys.grid[1], 7)\n",
     None),
    # By value, a copy is changed and the field is not.
    ("def put(a:UInt8[3], v:UInt8):\n    a[1] = v\n\n" +
     "def it():\n    put(phys.force, 9)\n",
     bytes([40, 41, 42, 43])),
])
def test_a_struct_field_array_is_given_to_a_function(
    tmp_path:pathlib.Path,
    source:str,
    expected:bytes|None,
) -> None:
    """
    Checks that an array field, and a row of one, is given by reference as
    itself, and by value as a copy.
    """
    trace:mips_trace.Trace = ran(
        built_with_struct(tmp_path, source, helper=True),
        {},
    )

    if (expected is None):
        assert trace.peek(0x80100320 + 4 + 6, 2) == (7).to_bytes(2, "little")
        assert trace.peek(0x80100320 + 4, 2) == bytes([44, 45])
    else:
        assert trace.peek(0x80100320, 4) == expected

@pytest.mark.parametrize("source, expected", [
    # From being given to a function that takes an array.
    ("def put(a:UInt8[3]) -> UInt32:\n    return UInt32(a[2])\n\n" +
     "def it() -> UInt32:\n    a = [4, 5, 6]\n    return put(a)\n",
     6),
    # From being given by reference.
    ("def put(a:&UInt16[2]):\n    a[1] = 700\n\n" +
     "def it() -> UInt32:\n    a = [1, 2]\n    put(&a)\n" +
     "    return UInt32(a[1])\n",
     700),
    # From an element read into a variable that is declared.
    ("def put():\n    pass\n\n" +
     "def it() -> UInt32:\n    a = [300, 2]\n    x:UInt16 = a[0]\n" +
     "    return UInt32(x)\n",
     300),
    # Of rows.
    ("def put(r:UInt8[2]) -> UInt32:\n    return UInt32(r[1])\n\n" +
     "def it() -> UInt32:\n    g = [[1, 2], [3, 4]]\n    return put(g[1])\n",
     4),
])
def test_a_bare_list_is_typed_from_its_first_use(
    tmp_path:pathlib.Path,
    source:str,
    expected:int,
) -> None:
    """
    Checks that a list written with no type has its element type from what
    it is first used for.
    """
    trace = ran_helped(source, tmp_path, {})

    assert trace.registers[2] == expected

def test_a_bare_list_with_no_use_to_say_is_refused(
    tmp_path:pathlib.Path,
) -> None:
    """
    Checks the error when nothing says what a list's elements are.
    """
    tmp_path.mkdir(exist_ok=True)
    written(
        tmp_path,
        bodies=(
            "def put():\n    pass\n\n" +
            "def it() -> UInt32:\n    a = [1, 2]\n    return 1\n"
        ),
    )
    with_tables(tmp_path)
    made_up.patch_file(
        tmp_path,
        "patch.yaml",
        "    - {name: put, what: 'main::first', to: 'better::put'}\n" +
        "    - {name: it, what: 'main::second', to: 'better::it'}\n",
    )

    with pytest.raises(
        (ValueError, LookupError),
        match="could not be inferred, please declare it",
    ):
        project_test.opened(tmp_path, "patch.yaml")

@pytest.mark.parametrize("source, registers, expected", [
    # A scalar field of an instance.
    ("def it() -> UInt32:\n    return UInt32(phys.mode)\n", {}, 40),
    # A word field.
    ("def it() -> UInt32:\n    return UInt32(phys.gain)\n", {},
     int.from_bytes(bytes([58, 59]), "little")),
    # A field of an element of an array of structs.
    ("def it(i:UInt32) -> UInt32:\n" +
    "    return UInt32(voices[i].volume)\n", {4: 1},
     67),
    # (An odd place would be an unaligned word, which a MIPS load refuses.)
    ("def it(i:UInt32) -> UInt32:\n" +
    "    return UInt32(voices[i].pitch)\n", {4: 0},
     int.from_bytes(bytes([60, 61]), "little")),
    # An array in an element.
    ("def it(i:UInt32, j:UInt32) -> UInt32:\n" +
    "    return UInt32(voices[i].table[j])\n",
     {4: 1, 5: 1}, 69),
    ("def it() -> UInt32:\n    return UInt32(voices[0].table[0])\n", {}, 63),
    # Bools in an array.
    ("def it(i:UInt32) -> UInt32:\n" +
    "    return UInt32(phys.flags[i])\n", {4: 1}, 57),
    ("def it(i:UInt32) -> UInt32:\n    return UInt32(flags[i])\n", {4: 2}, 0),
])
def test_a_field_and_an_element_of_structs_are_read(
    tmp_path:pathlib.Path,
    source:str,
    registers:dict[int, int],
    expected:int,
) -> None:
    """
    Checks that a scalar field, a field of an element of an array of
    structs, and an array in one, are read from portable code, and a Bool
    array is a byte array.
    """
    trace:mips_trace.Trace = ran(
        built_with_struct(tmp_path, source),
        registers,
    )

    assert trace.registers[2] == expected

@pytest.mark.parametrize("source, address, expected", [
    ("def it():\n    phys.mode = 5\n", 0x80100320, bytes([5, 41])),
    ("def it(i:UInt32):\n    voices[i].volume = 99\n", 0x80100347,
     bytes([99, 68])),
    ("def it(i:UInt32):\n    voices[1].table[i] = 7\n", 0x80100348,
     bytes([68, 7])),
])
def test_a_field_of_an_element_is_written(
    tmp_path:pathlib.Path,
    source:str,
    address:int,
    expected:bytes,
) -> None:
    """
    Checks that a scalar field and a field of an element are written, and
    their neighbours are not.
    """
    trace:mips_trace.Trace = ran(
        built_with_struct(tmp_path, source),
        {4: 1},
    )

    assert trace.peek(address, len(expected)) == expected

@pytest.mark.parametrize("source, expected", [
    ("def put(a:&Bool[3], v:UInt8):\n    a[1] = v\n\n" +
     "def it() -> UInt32:\n    a:Bool[3] = 0\n    put(&a, 1)\n" +
     "    return UInt32(a[1]) + UInt32(a[0])\n",
     1),
    ("def put(a:Char[2]) -> UInt32:\n    return UInt32(a[1])\n\n" +
     "def it() -> UInt32:\n    a:Char[2] = [65, 66]\n    return put(a)\n",
     66),
    ("def put(a:&UFixed16F8[2], v:UInt16):\n    a[1] = v\n\n" +
     "def it() -> UInt32:\n    a:UFixed16F8[2] = 0\n    put(&a, 700)\n" +
     "    return UInt32(a[1])\n",
     700),
])
def test_bools_chars_and_fixed_point_numbers_are_arrays_of_their_bytes(
    tmp_path:pathlib.Path,
    source:str,
    expected:int,
) -> None:
    """
    Checks that a local array, and one given on, of bools, chars or fixed
    point numbers is loaded and stored as the integer that holds them.
    """
    trace = ran_helped(source, tmp_path, {})

    assert trace.registers[2] == expected
