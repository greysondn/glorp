"""
Tests for multiply and divide, the portable level's named calls for them,
and for %.

That what they give is right, on both processors, is the random programs'
to show (lowering_test.py and w65816_lowering_test.py). These are the edges
of each width and what is refused.
"""

import pathlib

import pytest

from ..snes import project_test

FREE_MAP:str = project_test.MAP.replace(
    "variables:\n",
    "    regions:\n        rom:\n            free:\n"
    "                -   {{start: 0x809000, end: 0x809800, grade: certain,"
    " evidence: e}}\n"
    "variables:\n",
)
"""
The made-up game, with somewhere to put a body that outgrows what it
replaces.
"""


def seen(
    tmp_path:pathlib.Path,
    monkeypatch:pytest.MonkeyPatch,
    statements:str,
) -> int:
    """
    Build a body into the made-up SNES game and run it.

    Args:
        tmp_path: where to write
        monkeypatch: to give the game free space
        statements: the body's statements, which write `seen`

    Returns:
        what it leaves in `seen`, as 16 bits
    """
    monkeypatch.setattr(project_test, "MAP", FREE_MAP)
    body:str = "".join(f"    {line}\n" for line in statements.split("\n"))
    image:bytes = project_test.applied(
        tmp_path,
        project_test.CALLING_PATCH,
        bodies=f"from main import seen\n\ndef rewritten():\n{body}",
    )
    ret:int = project_test.outcome(image)[0]

    return ret

@pytest.mark.parametrize("call, expected", (
    ("multiply(U16(300), 7)", 2100),
    # Only what fits the type is kept.
    ("multiply(U16(0x1234), 0x100)", 0x3400),
    ("U16(multiply(U8(200), 3))", 600 % 0x100),
    ("U16(multiply(S8(-3), 5))", 0x10000 - 15),
    ("U16(multiply(U32(0x10001), 0x10001) >> 16)", 2),
    ("divide(U16(2100), 7)", 300),
    ("divide(U16(0xFFFF), 0x8001)", 1),
    ("divide(U16(6), 7)", 0),
    # Toward zero, whichever is below it.
    ("U16(divide(S16(-7), 2))", 0x10000 - 3),
    ("U16(divide(S16(7), -2))", 0x10000 - 3),
    ("U16(divide(S16(-7), -2))", 3),
    ("U16(divide(S8(-128), 2))", 0x10000 - 64),
    ("U16(divide(S16(-32768), -32768))", 1),
    # The one quotient with no room wraps, as all arithmetic does.
    ("U16(divide(S8(-128), -1))", 0x10000 - 128),
    ("U16(divide(U32(0x30000), 3) >> 4)", 0x1000),
    ("U16(divide(U32(0xFFFFFFFF), 0x80000001))", 1),
    ("divide(multiply(U16(9), 9), multiply(U16(3), 3))", 9),
    ("U16(2100) % 16", 4),
    ("U16(0xFFFF) % 0x8001", 0x7FFE),
    ("U16(6) % 7", 6),
    # It has the dividend's sign, as the quotient rounds toward zero.
    ("U16(S16(-7) % 2)", 0x10000 - 1),
    ("U16(S16(7) % -2)", 1),
    ("U16(S8(-128) % -1)", 0),
    ("U16(U32(0x30005) % 0x10000)", 5),
    # It binds tighter than a sum, as in Python.
    ("U16(10) + 7 % 4", 13),
))
def test_the_edges_of_each_width(
    tmp_path:pathlib.Path,
    monkeypatch:pytest.MonkeyPatch,
    call:str,
    expected:int,
) -> None:
    found:int = seen(tmp_path, monkeypatch, f"seen = {call}")

    assert found == expected

@pytest.mark.parametrize("statements, why", (
    ("seen = multiply(3, 4)", "Two bare numbers give multiply no type"),
    ("seen = divide(seen, 0)", "Nothing divides by zero"),
    ("seen = seen % 0", "Nothing divides by zero"),
    ("seen = multiply(seen)", "multiply takes 2 and is given 1"),
    ("multiply(seen, seen)", "by itself does nothing"),
    ("a:U8 = 1\nseen = multiply(seen, a)", "U8 where U16 is wanted"),
    ("p:Pointer[U16] = *seen\nseen = multiply(p, 2)", "pointer"),
))
def test_what_is_refused(
    tmp_path:pathlib.Path,
    monkeypatch:pytest.MonkeyPatch,
    capsys:pytest.CaptureFixture[str],
    statements:str,
    why:str,
) -> None:
    with pytest.raises(AssertionError):
        seen(tmp_path, monkeypatch, statements)

    assert why in capsys.readouterr().err
