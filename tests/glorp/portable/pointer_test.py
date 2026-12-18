"""
Tests of pointers in portable bodies, through projects and the trace.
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
    # A pointer to an element of an array in the map, read.
    ("def it() -> U32:\n    p:Pointer[U8] = *table[2]\n" +
     "    return U32(*p)\n",
     {}, 12),
    # ... and written, the map showing it.
    ("def it() -> U32:\n    p:Pointer[U8] = *table[2]\n    *p = 99\n" +
     "    return U32(table[2])\n",
     {}, 99),
    # A pointer to a local, which is then in memory.
    ("def it() -> U32:\n    x:U8 = 5\n    p:Pointer[U8] = *x\n" +
     "    *p = 9\n    return U32(x)\n",
     {}, 9),
    # A pointer to a variable's field, and a pointer to a scalar of the map.
    ("def it() -> U32:\n    p:Pointer[U8] = *phys.mode\n" +
     "    return U32(*p)\n",
     {}, 40),
    # A pointer steps by the size of what it points at.
    ("def it() -> U32:\n    p:Pointer[U8] = *table[0]\n" +
     "    return U32(*(p + 3))\n",
     {}, 13),
    ("def it() -> U32:\n    p:Pointer[U16] = *grid[0][0]\n" +
     "    return U32(*(p + 2))\n",
     {}, 102),
    ("def it(i:U32) -> U32:\n    p:Pointer[U8] = *table[5]\n" +
     "    return U32(*(p - i))\n",
     {4: 2}, 13),
    # A pointer is a value: given, given back, kept.
    ("def get(p:Pointer[U8]) -> U32:\n    return U32(*p)\n\n" +
     "def it() -> U32:\n    return get(*table[1])\n",
     {}, 11),
    ("def pick(i:U32) -> Pointer[U8]:\n    return *table[i]\n\n" +
     "def it() -> U32:\n    q:Pointer[U8] = pick(3)\n    return U32(*q)\n",
     {}, 13),
    # A pointer and an address are converted by a word that says so.
    ("def it() -> U32:\n    p:Pointer[U8] = *table[0]\n" +
     "    a:U32 = U32(p)\n" +
     "    q:Pointer[U8] = to_pointer(U8, a + 1)\n" +
     "    return U32(*q)\n",
     {}, 11),
    ("def it() -> U32:\n    p:Pointer[U8] = *table[1]\n" +
     "    q:Pointer[U8] = *table[1]\n    r:U32 = 0\n" +
     "    if (p == q):\n        r = 7\n    return r\n",
     {}, 7),
    # A pointer to a struct reaches its fields.
    ("def it() -> U32:\n    p:Pointer[Voice] = *voices[1]\n" +
     "    return U32(p.volume)\n",
     {}, 67),
    ("def it() -> U32:\n    p:Pointer[Voice] = *voices[1]\n" +
     "    p.volume = 7\n    p.table[1] = 8\n" +
     "    return U32(voices[1].volume) + U32(voices[1].table[1])\n",
     {}, 15),
    ("def it(i:U32) -> U32:\n    p:Pointer[Voice] = *voices[i]\n" +
     "    return U32(p.table[1])\n",
     {4: 0}, 64),
    # A pointer to a struct is given to a function that takes it.
    ("def get(v:Pointer[Voice]) -> U32:\n    return U32(v.volume)\n\n" +
     "def it() -> U32:\n    return get(*voices[0])\n",
     {}, 62),
    # What a pointer points at is a reference, too.
    ("def get(v:&Voice) -> U32:\n    return U32(v.volume)\n\n" +
     "def it() -> U32:\n    p:Pointer[Voice] = *voices[0]\n" +
     "    return get(&*p)\n",
     {}, 62),
])
def test_a_pointer_points_at_a_place_and_is_a_value(
    tmp_path:pathlib.Path,
    source:str,
    registers:dict[int, int],
    expected:int,
) -> None:
    """
    Checks that a pointer is made of a place, read and written through,
    stepped, kept, given and converted.
    """
    trace:mips_trace.Trace = array_test.ran(
        array_test.built_with_struct(tmp_path, source),
        registers,
    )

    assert trace.registers[2] == expected


@pytest.mark.parametrize("source, message", [
    ("def it():\n    p:Pointer[U8] = 5\n", "a number is given"),
    ("def it():\n    x:U8 = 1\n    p:Pointer[U8] = *x\n    y:U32 = p\n",
     "which is no pointer"),
    ("def it():\n    x:U16 = 1\n    p:Pointer[U8] = *x\n",
     "pointer to U8"),
    ("def it():\n    x:U8 = 1\n    p:Pointer[U8] = *x\n" +
     "    q:Pointer[U8] = p + p\n",
     "moved by a number"),
    ("def it():\n    p:Pointer[Voice] = *voices[0]\n" +
     "    q:Pointer[Voice] = p + 1\n",
     "does not step"),
    ("def it():\n    x:U8 = 1\n    *x = 2\n", "before a pointer"),
    ("def it():\n    x:U8 = 1\n    p:Pointer[U8] = *x\n    y:U32 = p & 3\n",
     "not of a pointer"),
    ("def it():\n    p:Pointer[Voice] = *voices[0]\n    y:U32 = U32(*p)\n",
     "name a field"),
    ("def get(p:Pointer[U8]) -> U32:\n    return U32(*p)\n\n" +
     "def it() -> U32:\n    return get(5)\n",
     "a number is given"),
])
def test_a_pointer_is_refused_where_it_does_not_fit(
    tmp_path:pathlib.Path,
    source:str,
    message:str,
) -> None:
    """
    Checks that a pointer and a number are not mixed, pointers to other
    things are not, and a pointer is not stepped where it cannot be.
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
