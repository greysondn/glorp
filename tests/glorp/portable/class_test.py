"""
Tests of classes in portable bodies, through projects and the trace.
"""

import pathlib

import pytest

from .. import (
    cli_test,
    made_up,
    mips_trace,
    project_test,
)
from . import array_test

CLASSES:str = (
    "class Voice:\n" +
    "    pitch:U16\n" +
    "    volume:U8\n" +
    "    table:U8[2]\n\n" +
    "    def louder(self, by:U8):\n" +
    "        self.volume = self.volume + by\n\n" +
    "    def level(self) -> U8:\n" +
    "        return self.volume\n\n" +
    "class Loud(Voice):\n" +
    "    gain:U8\n\n" +
    "    def level(self) -> U8:\n" +
    "        return Super.level(self) + 1\n\n" +
    "class Tally:\n    n:U8\n\n" +
    "    @static\n    def twice(x:U32) -> U32:\n        return x + x\n\n" +
    "class Counter:\n" +
    "    n:U8\n\n" +
    "    def bump(self):\n" +
    "        self.n = self.n + 1\n\n" +
    "class Both(Voice, Counter):\n" +
    "    spare:U8\n\n"
)
"""
Classes held by variables in the map.
"""

SIZES:dict[str, int] = {"Voice":5, "Loud":6, "Counter":1, "Both":7}
"""
How big each class is.
"""

def built_with_classes(
    folder:pathlib.Path,
    bodies:str,
    rig:str="Loud",
) -> bytes:
    """
    Apply `it` over the second function, with a variable `rig` of a class
    and `voices`, an array of another.

    Args:
        folder: a folder
        bodies: the bodies, after the classes
        rig: the class of `rig`

    Returns:
        the game's bytes after its header
    """
    folder.mkdir(exist_ok=True)

    game:pathlib.Path = array_test.written(folder, bodies=CLASSES + bodies)

    array_test.with_tables(folder)

    path:pathlib.Path = folder / "game.yaml"

    path.write_text(
        path.read_text(encoding="utf-8").replace(
            "variables:\n",
            "variables:\n    -   {name: rig, address: 0x100320, " +
            f"length: {SIZES[rig]}, type: 'better::{rig}'}}\n" +
            "    -   {name: voices, address: 0x100340, length: 10, " +
            "type: 'better::Voice[2]'}\n",
            1,
        ),
        encoding="utf-8",
    )

    project:pathlib.Path = made_up.patch_file(
        folder,
        "patch.yaml",
        "    - {name: it, what: 'main::second', to: 'better::it'}\n",
    )
    out:pathlib.Path = folder / "out"

    assert cli_test.run("apply", project, "--game", game, "--out", out) == 0

    ret:bytes = cli_test.patched(out)

    return ret

@pytest.mark.parametrize("rig, source, expected", [
    # A method that writes a field, then one that reads it back.
    ("Voice",
     "def it() -> U32:\n    rig.louder(5)\n    return U32(rig.level())\n",
     47),
    # The actual type's method runs, and Super reaches the one before it.
    ("Loud", "def it() -> U32:\n    return U32(rig.level())\n", 43),
    ("Voice", "def it() -> U32:\n    return U32(rig.level())\n", 42),
    # A method of a later base works on that base's place.
    ("Both",
     "def it() -> U32:\n    rig.bump()\n    return U32(rig.n)\n",
     46),
    # A method of an inherited class, through self.
    ("Loud",
     "def it() -> U32:\n    rig.louder(2)\n    return U32(rig.volume)\n",
     44),
])
def test_a_method_runs_the_type_of_the_variable(
    tmp_path:pathlib.Path,
    rig:str,
    source:str,
    expected:int,
) -> None:
    """
    Checks that a call of a method on a map variable runs the method of
    the variable's own class, with Super and later bases working.
    """
    trace:mips_trace.Trace = array_test.ran(
        built_with_classes(tmp_path, source, rig),
        {},
    )

    assert trace.registers[2] == expected

def test_a_method_on_an_element_of_an_array_of_classes(
    tmp_path:pathlib.Path,
) -> None:
    """
    Checks that a method called on `voices[i]` writes that element's field.
    """
    trace:mips_trace.Trace = array_test.ran(
        built_with_classes(
            tmp_path,
            "def it(i:U32):\n    voices[i].louder(1)\n",
        ),
        {4: 1},
    )

    assert trace.peek(0x80100347, 2) == bytes([68, 68])

@pytest.mark.parametrize("source, message", [
    ("def it() -> U32:\n    return U32(rig.nothing())\n", "nothing"),
    ("def it():\n    x:U32 = 1\n    x.louder(1)\n", "x"),
])
def test_a_call_is_refused_when_the_method_is_not_found(
    tmp_path:pathlib.Path,
    source:str,
    message:str,
) -> None:
    """
    Checks that a method that does not exist, and one on a value whose
    class is not known, are refused.
    """
    tmp_path.mkdir(exist_ok=True)
    array_test.written(tmp_path, bodies=CLASSES + source)
    array_test.with_tables(tmp_path)
    path:pathlib.Path = tmp_path / "game.yaml"
    path.write_text(
        path.read_text(encoding="utf-8").replace(
            "variables:\n",
            "variables:\n    -   {name: rig, address: 0x100320, " +
            "length: 6, type: 'better::Loud'}\n",
            1,
        ),
        encoding="utf-8",
    )
    made_up.patch_file(
        tmp_path,
        "patch.yaml",
        "    - {name: it, what: 'main::second', to: 'better::it'}\n",
    )

    with pytest.raises((ValueError, LookupError), match=message):
        project_test.opened(tmp_path, "patch.yaml")

def refused(tmp_path:pathlib.Path, classes:str, source:str) -> str:
    """
    Build a project and give the error it is refused with.

    Args:
        tmp_path: a folder
        classes: the classes
        source: the bodies after them

    Returns:
        the message
    """
    tmp_path.mkdir(exist_ok=True)
    array_test.written(tmp_path, bodies=classes + source)
    array_test.with_tables(tmp_path)
    path:pathlib.Path = tmp_path / "game.yaml"
    path.write_text(
        path.read_text(encoding="utf-8").replace(
            "variables:\n",
            "variables:\n    -   {name: rig, address: 0x100320, " +
            "length: 1, type: 'better::Counter'}\n",
            1,
        ),
        encoding="utf-8",
    )
    made_up.patch_file(
        tmp_path,
        "patch.yaml",
        "    - {name: it, what: 'main::second', to: 'better::it'}\n",
    )

    with pytest.raises((ValueError, LookupError)) as caught:
        project_test.opened(tmp_path, "patch.yaml")

    return str(caught.value)

IT:str = "def it():\n    rig.bump()\n"
"""
A body that calls a method of `rig`.
"""

@pytest.mark.parametrize("classes, message", [
    # An inconsistent order of bases.
    ("class Aa:\n    a:U8\n\nclass Bb:\n    b:U8\n\n" +
     "class Cc(Aa, Bb):\n    c:U8\n\nclass Dd(Bb, Aa):\n    d:U8\n\n" +
     "class Ee(Cc, Dd):\n    e:U8\n\n" +
     "class Counter:\n    n:U8\n\n    def bump(self):\n        pass\n",
     "order"),
    # A body with a label.
    ("class Counter:\n    n:U8\n\n    def bump(self):\n" +
     "        label top\n        self.n = 1\n        goto top\n",
     "label"),
    # An early return.
    ("class Counter:\n    n:U8\n\n    def bump(self):\n" +
     "        if (self.n == 1):\n            return\n        self.n = 1\n",
     "return"),
])
def test_a_method_is_refused_where_it_cannot_be_laid_out(
    tmp_path:pathlib.Path,
    classes:str,
    message:str,
) -> None:
    """
    Checks that an inconsistent order and a body that cannot be put in at
    the call are refused, saying why.
    """
    assert message in refused(tmp_path, classes, IT)

def test_a_static_function_is_reached_by_the_type_or_an_instance(
    tmp_path:pathlib.Path,
) -> None:
    """
    Checks that a `@static` function is a plain function with the type's
    name in front, whether it is named by the type or by an instance.
    """
    trace:mips_trace.Trace = array_test.ran(
        built_with_classes(
            tmp_path,
            "def it() -> U32:\n    return Tally.twice(21)\n",
        ),
        {},
    )

    assert trace.registers[2] == 42
