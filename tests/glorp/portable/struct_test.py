"""
Tests of structs and classes in portable bodies, taken by reference.
"""

import pathlib

import pytest

from .. import (
    made_up,
    mips_trace,
    project_test,
)
from . import array_test


@pytest.mark.parametrize("source, registers, expected", [
    # A field is read through a reference to a struct in the map.
    ("def get(v:&Phys) -> U32:\n    return U32(v.mode)\n\n" +
     "def it() -> U32:\n    return get(&phys)\n",
     {}, 40),
    # A field is written through it, and the map shows it.
    ("def set(v:&Phys, n:U8):\n    v.mode = n\n\n" +
     "def it() -> U32:\n    set(&phys, 9)\n    return U32(phys.mode)\n",
     {}, 9),
    # An element of an array of structs is given.
    ("def get(v:&Voice) -> U32:\n    return U32(v.volume)\n\n" +
     "def it(i:U32) -> U32:\n    return get(&voices[i])\n",
     {4: 1}, 67),
    # An array in a struct is reached through it.
    ("def get(v:&Voice, i:U32) -> U32:\n    return U32(v.table[i])\n\n" +
     "def it(i:U32) -> U32:\n    return get(&voices[1], i)\n",
     {4: 1}, 69),
    # The reference is passed on.
    ("def inner(v:&Phys) -> U32:\n    return U32(v.mode)\n\n" +
     "def outer(v:&Phys) -> U32:\n    return inner(&v)\n\n" +
     "def it() -> U32:\n    return outer(&phys)\n",
     {}, 40),
])
def test_a_struct_is_taken_by_reference(
    tmp_path:pathlib.Path,
    source:str,
    registers:dict[int, int],
    expected:int,
) -> None:
    """
    Checks that a function takes a struct by reference, reads and writes
    its fields, and an element of an array of structs can be given.
    """
    trace:mips_trace.Trace = array_test.ran(
        array_test.built_with_struct(tmp_path, source),
        registers,
    )

    assert trace.registers[2] == expected

@pytest.mark.parametrize("source, message", [
    # By value is not built: the reference is written.
    ("def get(v:Phys) -> U32:\n    return 1\n\n" +
     "def it() -> U32:\n    return get(phys)\n",
     "by reference"),
    # Another struct than the one taken.
    ("def get(v:&Phys) -> U32:\n    return U32(v.mode)\n\n" +
     "def it() -> U32:\n    return get(&voices[0])\n",
     "better.Voice is passed where better.Phys is taken"),
    # A field the struct does not have.
    ("def get(v:&Phys) -> U32:\n    return U32(v.nothing)\n\n" +
     "def it() -> U32:\n    return get(&phys)\n",
     "nothing"),
])
def test_a_struct_is_refused_where_it_does_not_fit(
    tmp_path:pathlib.Path,
    source:str,
    message:str,
) -> None:
    """
    Checks that a struct taken by value, a struct of the wrong type and a
    field it has not are refused, saying why.
    """
    tmp_path.mkdir(exist_ok=True)
    array_test.written(tmp_path, bodies=array_test.PHYSICS + source)
    array_test.with_tables(tmp_path)
    path:pathlib.Path = tmp_path / "game.yaml"
    path.write_text(
        path.read_text(encoding="utf-8").replace(
            "variables:\n",
            "variables:\n    -   {name: phys, address: 0x100320, " +
            "length: 20, type: 'better::Phys'}\n" +
            "    -   {name: voices, address: 0x100340, length: 10, " +
            "type: 'better::Voice[2]'}\n",
            1,
        ),
        encoding="utf-8",
    )
    made_up.patch_file(
        tmp_path,
        "patch.yaml",
        "    - {name: it, what: 'main::second', to: 'better::it'}\n",
    )

    with pytest.raises((ValueError, LookupError, NotImplementedError)) as c:
        project_test.opened(tmp_path, "patch.yaml")

    assert message in str(c.value)
