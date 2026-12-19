"""
Tests of classes by value: as locals, parameters and results. They run on the
traces of both processors, over made-up games.
"""

import pathlib

import pytest

from ..snes import project_test
from . import array_test

CLASSES:str = (
    "class Pair:\n" +
    "    low:U8\n" +
    "    spare:U8 = 9\n" +
    "    wide:U16\n" +
    "    table:U8[2]\n\n" +
    "    def total(self) -> U32:\n" +
    "        return U32(self.low) + U32(self.wide)\n\n" +
    "    def bump(self):\n" +
    "        self.low = self.low + 1\n\n"
)
"""
A class with a field of each shape.
"""


def result_of(folder:pathlib.Path, source:str) -> int:
    """
    Build bodies and run `it`.

    Args:
        folder: a folder
        source: the bodies, after the classes

    Returns:
        what `it` gives back
    """
    game:bytes = array_test.built_with_struct(folder, CLASSES + source)

    ret:int = array_test.ran(game, {}).registers[2]

    return ret

@pytest.mark.parametrize("source, expected", [
    # A new one is zero, but where a field says otherwise.
    ("def it() -> U32:\n    p:Pair = Pair()\n" +
     "    return U32(p.low) + U32(p.spare)\n", 9),
    ("def it() -> U32:\n    p:Pair = Pair()\n    p.low = 3\n" +
     "    p.wide = 0x100\n    return p.total()\n", 0x103),
    # A copy is its own.
    ("def it() -> U32:\n    p:Pair = Pair()\n    p.low = 3\n" +
     "    q:Pair = p\n    q.bump()\n" +
     "    return U32(q.low) + (U32(p.low) << 4)\n", 0x34),
    ("def it() -> U32:\n    p:Pair = Pair()\n    p.table[1] = 7\n" +
     "    q:Pair = Pair()\n    q = p\n    return U32(q.table[1])\n", 7),
    # A parameter is a copy, so the caller's is as it was.
    ("def changed(v:Pair) -> U32:\n    v.bump()\n    return v.total()\n\n" +
     "def it() -> U32:\n    p:Pair = Pair()\n    p.low = 3\n" +
     "    seen:U32 = changed(p)\n" +
     "    return seen + (U32(p.low) << 8)\n", 0x304),
    # A result is written into the caller's.
    ("def made(low:U8) -> Pair:\n    p:Pair = Pair()\n    p.low = low\n" +
     "    return p\n\n" +
     "def it() -> U32:\n    q:Pair = made(5)\n    q = made(6)\n" +
     "    return q.total()\n", 6),
    ("def more(v:Pair) -> Pair:\n    v.bump()\n    return v\n\n" +
     "def it() -> U32:\n    p:Pair = Pair()\n    q:Pair = more(p)\n" +
     "    p = more(q)\n    return U32(p.low) + (U32(q.low) << 8)\n", 0x102),
    # One of the map's is given by value, and is as it was.
    ("def get(v:Phys) -> U32:\n    v.mode = 1\n" +
     "    return U32(v.mode)\n\n" +
     "def it() -> U32:\n    seen:U32 = get(phys)\n" +
     "    return seen + (U32(phys.mode) << 8)\n", 1 + (40 << 8)),
])
def test_a_class_is_a_value(
    tmp_path:pathlib.Path,
    source:str,
    expected:int,
) -> None:
    """
    Checks that a class is held, copied, given and given back by value.
    """
    assert result_of(tmp_path, source) == expected

@pytest.mark.parametrize("source, message", [
    ("def it() -> U32:\n    p:Pair = 1\n    return 0\n",
     "it takes another one by name"),
    ("def made() -> Pair:\n    p:Pair = Pair()\n    return p\n\n" +
     "def it():\n    made()\n",
     "has to be given to a local"),
    ("def made() -> Pair:\n    p:Pair = Pair()\n    return p\n\n" +
     "def it() -> U32:\n    return U32(made())\n",
     "has to be given to a local"),
    ("def it() -> U32:\n    p:Pair = phys\n    return 0\n",
     "is no better.Pair"),
])
def test_refused(
    tmp_path:pathlib.Path,
    capsys:pytest.CaptureFixture[str],
    source:str,
    message:str,
) -> None:
    """
    Checks what a class value cannot be used as.
    """
    with pytest.raises(AssertionError):
        result_of(tmp_path, source)

    captured:pytest.CaptureResult[str] = capsys.readouterr()

    assert message in (captured.out + captured.err)

def test_on_the_65816(
    tmp_path:pathlib.Path,
    monkeypatch:pytest.MonkeyPatch,
) -> None:
    """
    Checks that a class is held, copied and given back by value there too.
    """
    # The code is long on this processor, so it goes in free space.
    monkeypatch.setattr(project_test, "MAP", project_test.MAP.replace(
        "variables:\n",
        "    regions:\n        rom:\n            free:\n" +
        "                -   {{start: 0x809000, end: 0x809800, " +
        "grade: certain, evidence: e}}\n" +
        "variables:\n",
    ))

    body:str = (
        "from main import seen\n\n" +
        "class Pair:\n    low:U8\n    wide:U16\n\n" +
        "def made() -> Pair:\n" +
        "    p:Pair = Pair()\n" +
        "    p.low = 3\n" +
        "    p.wide = 0x1000\n" +
        "    return p\n\n" +
        "def work():\n" +
        "    q:Pair = made()\n" +
        "    seen = q.wide + U16(q.low)\n\n" +
        "def rewritten():\n" +
        "    work()\n"
    )
    image:bytes = project_test.applied(
        tmp_path, project_test.CALLING_PATCH, bodies=body,
    )

    assert project_test.outcome(image)[0] == 0x1003
