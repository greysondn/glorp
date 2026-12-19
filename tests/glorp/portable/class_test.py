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
    "    pitch:UInt16\n" +
    "    volume:UInt8\n" +
    "    table:UInt8[2]\n\n" +
    "    def louder(self, by:UInt8):\n" +
    "        self.volume = self.volume + by\n\n" +
    "    def level(self) -> UInt8:\n" +
    "        return self.volume\n\n" +
    "class Loud(Voice):\n" +
    "    gain:UInt8\n\n" +
    "    def level(self) -> UInt8:\n" +
    "        return Super.level(self) + 1\n\n" +
    "class Tally:\n    n:UInt8\n\n" +
    "    @static\n    def twice(x:UInt32) -> UInt32:\n        return x + x\n" +
    "\n" +
    "class Counter:\n" +
    "    n:UInt8\n\n" +
    "    def bump(self):\n" +
    "        self.n = self.n + 1\n\n" +
    "class Both(Voice, Counter):\n" +
    "    spare:UInt8\n\n"
)
"""
Classes held by variables in the map.
"""

SIZES:dict[str, int] = {"Voice":5, "Loud":6, "Counter":1, "Both":7, "Ticker":1, "Tally":1, "Clock":1, "Meter":1, "Gauge":1, "Wide":1, "Worker":1}
"""
How big each class is.
"""

def built_with_classes(
    folder:pathlib.Path,
    bodies:str,
    rig:str="Loud",
    extra:str="",
    modules:dict[str, str]|None=None,
    classes:str|None=None,
    types:tuple[str, str, int]=("better::Loud", "better::Voice[2]", 6),
) -> bytes:
    """
    Apply `it` over the second function, with a variable `rig` of a class
    and `voices`, an array of another.

    Args:
        folder: a folder
        bodies: the bodies, after the classes
        rig: the class of `rig`
        extra: more classes
        modules: other files of bodies, by their names
        classes: what stands in place of the classes of `CLASSES`, which
                 are more than one module's
        types: the map's type of `rig` and of `voices`, and `rig`'s length,
               where `classes` is given

    Returns:
        the game's bytes after its header
    """
    folder.mkdir(exist_ok=True)

    game:pathlib.Path = array_test.written(
        folder,
        bodies=(CLASSES + extra if (classes is None) else classes) + bodies,
    )

    for name, text in (modules or {}).items():
        (folder / f"{name}.glorp").write_text(text, encoding="utf-8")

    array_test.with_tables(folder)

    path:pathlib.Path = folder / "game.yaml"

    path.write_text(
        path.read_text(encoding="utf-8").replace(
            "variables:\n",
            "variables:\n    -   {name: rig, address: 0x100320, " +
            f"length: {types[2] if (classes) else SIZES[rig]}, " +
            f"type: '{types[0] if (classes) else 'better::' + rig}'}}\n" +
            "    -   {name: voices, address: 0x100340, " +
            f"length: {6 if (classes) else 10}, " +
            f"type: '{types[1]}'}}\n",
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
     "def it() -> UInt32:\n    rig.louder(5)\n" +
     "    return UInt32(rig.level())\n",
     47),
    # The actual type's method runs, and Super reaches the one before it.
    ("Loud", "def it() -> UInt32:\n    return UInt32(rig.level())\n", 43),
    ("Voice", "def it() -> UInt32:\n    return UInt32(rig.level())\n", 42),
    # A method of a later base works on that base's place.
    ("Both",
     "def it() -> UInt32:\n    rig.bump()\n    return UInt32(rig.n)\n",
     46),
    # A method of an inherited class, through self.
    ("Loud",
     "def it() -> UInt32:\n    rig.louder(2)\n    return UInt32(rig.volume)\n",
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
            "def it(i:UInt32):\n    voices[i].louder(1)\n",
        ),
        {4: 1},
    )

    assert trace.peek(0x80100347, 2) == bytes([68, 68])

@pytest.mark.parametrize("source, message", [
    ("def it() -> UInt32:\n    return UInt32(rig.nothing())\n", "nothing"),
    ("def it():\n    x:UInt32 = 1\n    x.louder(1)\n", "x"),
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
    ("class Aa:\n    a:UInt8\n\nclass Bb:\n    b:UInt8\n\n" +
     "class Cc(Aa, Bb):\n    c:UInt8\n\nclass Dd(Bb, Aa):\n    d:UInt8\n\n" +
     "class Ee(Cc, Dd):\n    e:UInt8\n\n" +
     "class Counter:\n    n:UInt8\n\n    def bump(self):\n        pass\n",
     "order"),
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

@pytest.mark.parametrize("method, expected", [
    # An early return.
    ("        if (self.n == 40):\n            return\n        self.n = 99\n",
     40),
    # A label and a goto.
    ("        label top\n        self.n = self.n + 1\n" +
     "        if (self.n < 43):\n            goto top\n",
     43),
])
def test_a_method_is_a_function_of_its_own(
    tmp_path:pathlib.Path,
    method:str,
    expected:int,
) -> None:
    """
    Checks that a method may return early or have a label, as it is a
    function and not laid out in what calls it.
    """
    classes:str = (
        "class Ticker:\n    n:UInt8\n\n    def bump(self):\n" + method + "\n"
    )
    trace:mips_trace.Trace = array_test.ran(
        built_with_classes(
            tmp_path,
            "def it() -> UInt32:\n    rig.bump()\n    return UInt32(rig.n)\n",
            "Ticker",
            classes,
        ),
        {},
    )

    assert trace.registers[2] == expected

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
            "def it() -> UInt32:\n    return Tally.twice(21)\n",
        ),
        {},
    )

    assert trace.registers[2] == 42

SHOW:str = "def show(v:&Voice) -> UInt32:\n    return UInt32(v.level())\n\n"
"""
A function that takes a class, and calls a method of what it is given.
"""

@pytest.mark.parametrize("source, expected", [
    # What it is given is a Loud, so Loud's level runs.
    (SHOW + "def it() -> UInt32:\n    return show(&rig)\n", 43),
    # One function, made for each class it is given.
    (SHOW + "def it() -> UInt32:\n    return show(&rig) + show(&voices[1])\n",
     43 + 67),
])
def test_a_function_that_takes_a_class_is_made_for_the_class_given(
    tmp_path:pathlib.Path,
    source:str,
    expected:int,
) -> None:
    """
    Checks that a function taking a class runs the methods of the class it
    is given, one made for each.
    """
    trace:mips_trace.Trace = array_test.ran(
        built_with_classes(tmp_path, source),
        {},
    )

    assert trace.registers[2] == expected

def test_a_method_of_a_class_passed_in_is_refused_where_it_is_bound(
    tmp_path:pathlib.Path,
) -> None:
    """
    Checks that a function bound to an address, with a class passed in and
    a method called on it, is refused, as what runs cannot be told.
    """
    message:str = refused(
        tmp_path,
        "class Counter:\n    n:UInt8\n\n    def bump(self):\n" +
        "        self.n = 1\n\n",
        "def it(v:&Counter):\n    v.bump()\n",
    )

    assert "not known here" in message

OTHER:str = (
    "class Voice:\n" +
    "    pitch:UInt16\n" +
    "    volume:UInt8\n\n" +
    "    def louder(self, by:UInt8):\n" +
    "        self.volume = self.volume + by\n\n" +
    "    def level(self) -> UInt8:\n" +
    "        return self.volume\n\n" +
    "    @static\n" +
    "    def twice(x:UInt32) -> UInt32:\n" +
    "        return x + x\n"
)
"""
A class in a module of its own.
"""

HERE:str = (
    "from voices import Voice\n" +
    "import voices\n\n" +
    "class Loud(Voice):\n" +
    "    gain:UInt8\n\n" +
    "    def level(self) -> UInt8:\n" +
    "        return Super.level(self) + 1\n\n"
)
"""
A class that has the other module's as its base.
"""

@pytest.mark.parametrize("source, expected", [
    # A method found in the base, in another module.
    ("def it() -> UInt32:\n    rig.louder(3)\n" +
    "    return UInt32(rig.volume)\n", 45),
    # An override that reaches the other module's with Super.
    ("def it() -> UInt32:\n    return UInt32(rig.level())\n", 43),
    # A method called on an array of the other module's class.
    ("def it() -> UInt32:\n    voices[1].louder(2)\n" +
     "    return UInt32(voices[1].level())\n", 67),
    # A static function of the other module's class, by its type.
    ("def it() -> UInt32:\n    return voices.Voice.twice(21)\n", 42),
    # A function of this module that takes the other module's class.
    ("def show(v:&Voice) -> UInt32:\n    return UInt32(v.level())\n\n" +
     "def it() -> UInt32:\n    return show(&rig) + show(&voices[0])\n",
     43 + 62),
])
def test_a_class_of_another_module_is_used_as_in_python(
    tmp_path:pathlib.Path,
    source:str,
    expected:int,
) -> None:
    """
    Checks that a class of another module is the base of one, is called on
    in the map, has its static functions reached through its module, and is
    taken by a function.
    """
    trace:mips_trace.Trace = array_test.ran(
        built_with_classes(
            tmp_path,
            source,
            modules={"voices":OTHER},
            classes=HERE,
            types=("better::Loud", "voices::Voice[2]", 4),
        ),
        {},
    )

    assert trace.registers[2] == expected

MORE:str = (
    "class Clock:\n" +
    "    n:UInt8\n\n" +
    "    def bump(self):\n" +
    "        self.n = self.n + 1\n\n" +
    "    def twice(self):\n" +
    "        self.bump()\n" +
    "        self.bump()\n\n" +
    "    def seen(self) -> UInt32:\n" +
    "        return peek(&self)\n\n" +
    "    @static\n" +
    "    def triple(x:UInt32) -> UInt32:\n" +
    "        return x + x + x\n\n"
)
"""
A class whose methods call one another, and a static function.
"""

PEEK:str = "def peek(t:&Clock) -> UInt32:\n    return UInt32(t.n)\n\n"
"""
A function that takes the class, called from one of its methods.
"""

@pytest.mark.parametrize("source, expected", [
    # A method calls another on self.
    ("def it() -> UInt32:\n    rig.twice()\n    return UInt32(rig.n)\n", 42),
    # A method gives its own address to a function that takes the class.
    ("def it() -> UInt32:\n    rig.bump()\n    return rig.seen()\n", 41),
    # A static function is reached from an instance too.
    ("def it() -> UInt32:\n    return rig.triple(5)\n", 15),
])
def test_methods_call_methods_and_pass_themselves_on(
    tmp_path:pathlib.Path,
    source:str,
    expected:int,
) -> None:
    """
    Checks that a method calls another on self, passes self on by
    reference, and that an instance reaches a static function.
    """
    trace:mips_trace.Trace = array_test.ran(
        built_with_classes(
            tmp_path,
            PEEK + source,
            "Clock",
            MORE,
        ),
        {},
    )

    assert trace.registers[2] == expected

def test_a_method_of_what_a_pointer_points_at_is_refused(
    tmp_path:pathlib.Path,
) -> None:
    """
    Checks that a method called on a pointer to a class is refused, as the
    pointer may point at any of the class's children.
    """
    message:str = refused(
        tmp_path,
        "class Counter:\n    n:UInt8\n\n    def bump(self):\n" +
        "        self.n = 1\n\n",
        "def it():\n    p:Pointer[Counter] = *rig\n    p.bump()\n",
    )

    assert "not known here" in message


METER:str = (
    "class Meter:\n" +
    "    n:UInt8\n\n" +
    "    def add(self, other:UInt8) -> UInt8:\n" +
    "        return self.n + other\n\n" +
    "    def neg(self) -> UInt8:\n" +
    "        return 0 - self.n\n\n" +
    "    def is_eq(self, other:UInt8) -> Bool:\n" +
    "        if (self.n == other):\n" +
    "            return True\n\n" +
    "        return False\n\n" +
    "    def less(self, other:UInt8) -> Bool:\n" +
    "        if (self.n < other):\n" +
    "            return True\n\n" +
    "        return False\n\n" +
    "    def mult(self, other:UInt8) -> UInt8:\n" +
    "        return self.n * other\n\n" +
    "    def div(self, other:UInt8) -> UInt8:\n" +
    "        return self.n / other\n\n"
)
"""
A class that defines the operators of a number.
"""

@pytest.mark.parametrize("source, expected", [
    # + is add, and - in front is neg.
    ("    return UInt32(rig + 3)\n", 8),
    ("    return UInt32(-rig)\n", 251),
    # == and != are made of is_eq.
    ("    if (rig == 5):\n        return 1\n    return 2\n", 1),
    ("    if (rig != 5):\n        return 1\n    return 2\n", 2),
    # < is less, >= is its answer negated.
    ("    if (rig < 6):\n        return 1\n    return 2\n", 1),
    ("    if (rig >= 6):\n        return 1\n    return 2\n", 2),
    ("    if (rig >= 5):\n        return 1\n    return 2\n", 1),
])
def test_an_operator_on_a_class_calls_its_method(
    tmp_path:pathlib.Path,
    source:str,
    expected:int,
) -> None:
    """
    Checks that an operator whose left operand is an instance of a class
    runs that class's method, on the trace, and that the comparisons with no
    method of their own are made of `is_eq` and `less`.
    """
    trace:mips_trace.Trace = array_test.ran(
        built_with_classes(
            tmp_path,
            "def it() -> UInt32:\n    rig.n = 5\n" + source,
            "Meter",
            METER,
        ),
        {},
    )

    assert trace.registers[2] == expected

@pytest.mark.parametrize("source, message", [
    # No method of that name.
    (
        "def it() -> UInt32:\n    return UInt32(rig - 1)\n",
        "Counter has no method sub, so - is not defined on it",
    ),
    (
        "def it() -> UInt32:\n    return UInt32(rig & 1)\n",
        "Counter has no method bit_and",
    ),
])
def test_an_operator_is_refused_where_the_class_has_no_method(
    tmp_path:pathlib.Path,
    source:str,
    message:str,
) -> None:
    """
    Checks that an operator on an instance of a class with no method for it
    is refused, naming the class and the method.
    """
    found:str = refused(
        tmp_path,
        "class Counter:\n    n:UInt8\n\n",
        source,
    )

    assert message in found

def test_a_comparison_has_to_give_back_a_bool(tmp_path:pathlib.Path) -> None:
    """
    Checks that a method that compares and gives back a number is refused.
    """
    found:str = refused(
        tmp_path,
        "class Counter:\n    n:UInt8\n\n" +
        "    def is_eq(self, other:UInt8) -> UInt8:\n" +
        "        return self.n\n\n",
        "def it() -> UInt32:\n    if (rig == 1):\n        return 1\n" +
        "    return 2\n",
    )

    assert "gives back a Bool" in found

def test_greater_and_not_greater_are_made_of_less_and_is_eq(
    tmp_path:pathlib.Path,
) -> None:
    """
    Checks that `>` and `<=` are asked of the left operand with a written
    number on the right, as `>` is neither less nor equal and `<=` is either.
    """
    for source, expected in (
        ("    if (rig > 3):\n        return 1\n    return 2\n", 1),
        ("    if (rig > 5):\n        return 1\n    return 2\n", 2),
        ("    if (rig <= 5):\n        return 1\n    return 2\n", 1),
        ("    if (rig <= 4):\n        return 1\n    return 2\n", 2),
    ):
        trace:mips_trace.Trace = array_test.ran(
            built_with_classes(
                tmp_path / f"{expected}{abs(hash(source))}",
                "def it() -> UInt32:\n    rig.n = 5\n" + source,
                "Meter",
                METER,
            ),
            {},
        )

        assert trace.registers[2] == expected, source

def test_greater_than_needs_both_methods(tmp_path:pathlib.Path) -> None:
    """
    Checks that `>` on a class that has `less` and no `is_eq` says which
    method is missing.
    """
    found:str = refused(
        tmp_path,
        "class Counter:\n    n:UInt8\n\n" +
        "    def less(self, other:UInt8) -> Bool:\n" +
        "        if (self.n < other):\n" +
        "            return True\n\n" +
        "        return False\n\n",
        "def it() -> UInt32:\n    if (rig > 1):\n        return 1\n" +
        "    return 2\n",
    )

    assert "Counter has no method is_eq, so > is not defined on it" in found

GAUGE:str = (
    "class Gauge:\n" +
    "    n:UInt8\n\n" +
    "    def add(self, other:UInt8) -> UInt32:\n" +
    "        return UInt32(self.n) + UInt32(other)\n\n" +
    "    def add(self, other:UInt16) -> UInt32:\n" +
    "        return UInt32(self.n) + UInt32(other) + 1000\n\n" +
    "class Wide(Gauge):\n" +
    "    def add(self, other:UInt8) -> UInt32:\n" +
    "        return UInt32(self.n) + UInt32(other) + 50\n\n"
)
"""
A class with two overloads of `add`, and a child that overrides one.
"""

@pytest.mark.parametrize("rig, source, expected", [
    # A written number is the narrowest type that holds it.
    ("Gauge", "UInt32(rig + 3)", 8),
    ("Gauge", "UInt32(rig + 300)", 1305),
    # A conversion says the type.
    ("Gauge", "UInt32(rig + UInt16(3))", 1008),
    ("Gauge", "UInt32(rig.add(UInt8(3)))", 8),
    # A child's method with the same types overrides, and the other stays.
    ("Wide", "UInt32(rig + 3)", 58),
    ("Wide", "UInt32(rig + 300)", 1305),
])
def test_an_overload_is_picked_by_the_type_of_the_argument(
    tmp_path:pathlib.Path,
    rig:str,
    source:str,
    expected:int,
) -> None:
    """
    Checks that the overload that runs is the one whose parameter type the
    argument is, on the trace, and that a child's method of the same types
    overrides its parent's while one of other types is another overload.
    """
    trace:mips_trace.Trace = array_test.ran(
        built_with_classes(
            tmp_path,
            f"def it() -> UInt32:\n    rig.n = 5\n    return {source}\n",
            rig,
            GAUGE,
        ),
        {},
    )

    assert trace.registers[2] == expected

@pytest.mark.parametrize("source, message", [
    # Two overloads take a 3 and neither is its own type.
    (
        "def it() -> UInt32:\n    return UInt32(rig + 3)\n",
        "more than one takes these arguments equally",
    ),
    # The type of the argument is not known here.
    (
        "def it() -> UInt32:\n    return UInt32(rig + seen_u8)\n",
        "the type of an argument is not known here",
    ),
    # Nothing takes it.
    (
        "def it() -> UInt32:\n    return UInt32(rig + -3)\n",
        "no overload of Counter.add takes these arguments",
    ),
])
def test_an_overload_that_cannot_be_picked_is_refused(
    tmp_path:pathlib.Path,
    source:str,
    message:str,
) -> None:
    """
    Checks that an ambiguous call, one whose argument type is not known, and
    one no overload takes are each refused with the reason.
    """
    two:str = "Int16" if ("+ 3" in source) else "UInt32"
    found:str = refused(
        tmp_path,
        "class Counter:\n    n:UInt8\n\n" +
        "    def add(self, other:UInt16) -> UInt32:\n" +
        "        return UInt32(other)\n\n" +
        f"    def add(self, other:{two}) -> UInt32:\n" +
        "        return 0\n\n",
        source,
    )

    assert message in found

def test_star_and_slash_call_mult_and_div_on_a_class(
    tmp_path:pathlib.Path,
) -> None:
    """
    Checks that `rig * 3` and `rig / 2` run the class's `mult` and `div`.
    """
    for source, expected in (
        ("    return UInt32(rig * 3)\n", 15),
        ("    return UInt32(rig / 2)\n", 2),
    ):
        trace:mips_trace.Trace = array_test.ran(
            built_with_classes(
                tmp_path / f"{expected}",
                "def it() -> UInt32:\n    rig.n = 5\n" + source,
                "Meter",
                METER,
            ),
            {},
        )

        assert trace.registers[2] == expected

def test_a_method_calls_an_overloaded_function(tmp_path:pathlib.Path) -> None:
    """
    Checks that a method's body picks among the overloads of a plain
    function as any body does.
    """
    trace:mips_trace.Trace = array_test.ran(
        built_with_classes(
            tmp_path,
            "def twice(a:UInt8) -> UInt32:\n    return UInt32(a) * 2\n\n" +
            "def twice(a:UInt16) -> UInt32:\n    return UInt32(a) * 3\n\n" +
            "def it() -> UInt32:\n    rig.n = 5\n    return rig.work()\n",
            "Worker",
            "class Worker:\n    n:UInt8\n\n" +
            "    def work(self) -> UInt32:\n" +
            "        return twice(UInt8(self.n)) + twice(300)\n\n",
        ),
        {},
    )

    assert trace.registers[2] == 910

INLINE_CLASSES:str = (
    "class Ticker:\n"
    "    n:UInt8\n\n"
    "    @inline\n"
    "    def bump(self, by:UInt8):\n"
    "        self.n = self.n + by\n\n"
    "    @inline\n"
    "    def twice(self):\n"
    "        self.bump(2)\n\n"
)
"""
A class whose methods are laid out where they are called.
"""

@pytest.mark.parametrize("source, expected", [
    ("def it() -> UInt32:\n    rig.bump(3)\n    return UInt32(rig.n)\n", 43),
    # An inline method calls another on the same self.
    ("def it() -> UInt32:\n    rig.twice()\n    rig.twice()\n" +
     "    return UInt32(rig.n)\n", 44),
])
def test_an_inline_method_is_laid_out_where_it_is_called(
    tmp_path:pathlib.Path,
    source:str,
    expected:int,
) -> None:
    """
    Checks that a method marked @inline takes the called instance's place for
    its self, and no function of its own is made.
    """
    trace:mips_trace.Trace = array_test.ran(
        built_with_classes(tmp_path, source, "Ticker", INLINE_CLASSES),
        {},
    )

    assert trace.registers[2] == expected

def test_an_inline_method_on_an_element_of_an_array_of_classes(
    tmp_path:pathlib.Path,
) -> None:
    """
    Checks that an inline method called on `voices[i]` writes that element.
    """
    trace:mips_trace.Trace = array_test.ran(
        built_with_classes(
            tmp_path,
            "def it(i:UInt32):\n    voices[i].bump(1)\n",
            "Ticker",
            classes=INLINE_CLASSES,
            types=("better::Ticker", "better::Ticker[6]", 1),
        ),
        {4: 1},
    )

    assert trace.peek(0x80100341, 1) == bytes([62])
