"""
Tests of plain functions written more than once with different parameter
types, and the call that runs each, on the trace.
"""

import pathlib

import pytest

from ..snes import project_test
from . import arithmetic_test

HELPERS:str = (
    "def f(a:UInt16) -> UInt16:\n    return a + 1\n\n" +
    "def f(a:UInt8) -> UInt16:\n    return UInt16(a) + 100\n\n" +
    "def g(a:UInt16) -> UInt16:\n    return a\n\n" +
    "def g(a:UInt16, b:UInt16) -> UInt16:\n    return a + b\n\n"
)
"""
Two overloads of `f` by type, and two of `g` by how many arguments.
"""

def seen(
    tmp_path:pathlib.Path,
    monkeypatch:pytest.MonkeyPatch,
    helpers:str,
    statements:str,
) -> int:
    """
    Build helper functions and a body into the made-up SNES game, and run it.

    Args:
        tmp_path: where to write
        monkeypatch: to give the game free space
        helpers: functions that go before the body
        statements: the body's statements, which write `seen`

    Returns:
        what it leaves in `seen`, as 16 bits
    """
    monkeypatch.setattr(project_test, "MAP", arithmetic_test.FREE_MAP)
    body:str = "".join(f"    {line}\n" for line in statements.split("\n"))
    image:bytes = project_test.applied(
        tmp_path,
        project_test.CALLING_PATCH,
        bodies=(
            f"from main import seen\n\n{helpers}" +
            f"def rewritten():\n{body}"
        ),
    )
    ret:int = project_test.outcome(image)[0]

    return ret

@pytest.mark.parametrize("statements, expected", (
    # The type of the argument picks the function.
    ("seen = f(UInt16(5))", 6),
    ("seen = f(UInt8(5))", 105),
    # A written number is the narrowest type that holds it.
    ("seen = f(5)", 105),
    ("seen = f(300)", 301),
    # How many arguments picks, too.
    ("seen = g(7)", 7),
    ("seen = g(7, 8)", 15),
    # A parameter or a local with its type written says its type.
    ("a:UInt8 = 9\nseen = f(a)", 109),
    ("a:UInt16 = 9\nseen = f(a)", 10),
))
def test_the_call_runs_the_overload_its_arguments_name(
    tmp_path:pathlib.Path,
    monkeypatch:pytest.MonkeyPatch,
    statements:str,
    expected:int,
) -> None:
    """
    Checks that each call runs the function whose parameters its arguments
    are, on the trace.
    """
    assert seen(tmp_path, monkeypatch, HELPERS, statements) == expected

def test_an_overload_may_call_another(
    tmp_path:pathlib.Path,
    monkeypatch:pytest.MonkeyPatch,
) -> None:
    """
    Checks that a function of one overload set calls the overloads of
    another, and of its own set, picking by type in each.
    """
    helpers:str = (
        HELPERS +
        "def h(a:UInt8) -> UInt16:\n    return f(a) + f(UInt16(a))\n\n" +
        "def h(a:UInt16) -> UInt16:\n    return g(a, 1)\n\n"
    )

    for place, (call, expected) in enumerate((
        ("h(UInt8(2))", 105),
        ("h(UInt16(2))", 3),
    )):
        folder:pathlib.Path = tmp_path / str(place)
        folder.mkdir()
        found:int = seen(folder, monkeypatch, helpers, f"seen = {call}")

        assert found == expected, call

@pytest.mark.parametrize("helpers, statements, why", (
    # The same parameter types twice.
    (
        "def f(a:UInt8):\n    pass\n\ndef f(a:UInt8):\n    pass\n\n",
        "f(UInt8(1))",
        "f is defined twice with the same parameter types",
    ),
    # A written number two types hold equally.
    (
        "def f(a:UInt16):\n    pass\n\ndef f(a:Int16):\n    pass\n\n",
        "f(3)",
        "more than one takes these arguments equally",
    ),
    # No type that can be told.
    (
        "def f(a:UInt16):\n    pass\n\ndef f(a:UInt8):\n    pass\n\n" +
        "def other() -> UInt16:\n    return 1\n\n",
        "f(other())",
        "the type of an argument is not known here",
    ),
    # No overload takes the number.
    (
        "def f(a:UInt16):\n    pass\n\ndef f(a:UInt8):\n    pass\n\n",
        "f(-3)",
        "no overload of better.f takes these arguments",
    ),
    (
        "def f(a:UInt16):\n    pass\n\ndef f(a:UInt8, b:UInt8):\n    pass\n\n",
        "f(1, 2, 3)",
        "no overload of better.f takes 3 arguments",
    ),
))
def test_a_call_that_cannot_be_told_is_refused(
    tmp_path:pathlib.Path,
    monkeypatch:pytest.MonkeyPatch,
    capsys:pytest.CaptureFixture[str],
    helpers:str,
    statements:str,
    why:str,
) -> None:
    """
    Checks that a function written twice alike, and a call that fits none,
    several or an unknown type, are each refused with the reason.
    """
    with pytest.raises(AssertionError):
        seen(tmp_path, monkeypatch, helpers, statements)

    assert why in capsys.readouterr().err

def test_a_function_the_map_or_a_patch_names_cannot_be_overloaded(
    tmp_path:pathlib.Path,
    monkeypatch:pytest.MonkeyPatch,
    capsys:pytest.CaptureFixture[str],
) -> None:
    """
    Checks that a body a patch names by its name is refused when the name is
    written for more than one set of parameters, as the name no longer says
    which.
    """
    monkeypatch.setattr(project_test, "MAP", arithmetic_test.FREE_MAP)

    with pytest.raises(AssertionError):
        project_test.applied(
            tmp_path,
            project_test.CALLING_PATCH,
            bodies=(
                "from main import seen\n\n" +
                "def rewritten():\n    seen = 1\n\n" +
                "def rewritten(a:UInt8):\n    seen = 2\n"
            ),
        )

    assert "rewritten is overloaded" in capsys.readouterr().err
