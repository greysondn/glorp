"""
Tests that what is known when building is worked out then.
"""

from typing import Any

import pytest

from . import w65816_lowering_test as lowering_test

from glorp import portable

def folded(source:str) -> str:
    """
    Check one body and print what is left of it.

    Args:
        source: its source

    Returns:
        the body as printed, without its first line
    """
    body:Any = lowering_test.parsed(source)
    checked:portable.Checked = portable.Checker(
        body,
        lowering_test.scope(),
        lowering_test.make_isa().pointer_type,
        portable.Declared(
            args=None,
            returns=None,
            convention="jsr",
            defaults={},
            body=body,
            where="tried",
        ),
    ).check()
    text:str = lowering_test.printed(checked.function)
    ret:str = text.split("\n", 1)[1].strip()

    return ret

@pytest.mark.parametrize("source, left", [
    (
        "    low:UInt8 = 3\n    wide:UInt16 = 0x1000\n" +
        "    seen_u16 = wide + UInt16(low)\n",
        "seen_u16 = 0x1003",
    ),
    # It wraps and shifts as the processor does.
    ("    a:UInt8 = 200\n    seen_u8 = a + 100\n", "seen_u8 = 0x2c"),
    ("    a:Int8 = -128\n    seen_s8 = a >> 7\n", "seen_s8 = -1"),
    (
        "    a:Int16 = -7\n    seen_s16 = a % 2\n",
        "seen_s16 = -1",
    ),
    (
        "    a:UInt16 = 6\n    seen_u16 = multiply(a, divide(a, 4))\n",
        "seen_u16 = 6",
    ),
    # Only the way that is taken is left.
    (
        "    a:UInt8 = 2\n    if (a > 1):\n        seen_u8 = a\n" +
        "    else:\n        seen_u8 = 0\n",
        "seen_u8 = 2",
    ),
])
def test_what_is_known_is_worked_out(source:str, left:str) -> None:
    """
    Checks that a body is left with what it does, and no working.
    """
    assert (folded("def tried():\n" + source) == left)

@pytest.mark.parametrize("source, kept", [
    # What a turn of a loop changes is not known in it or after.
    (
        "    a:UInt8 = 1\n    while (a < 5):\n        a = a + 1\n" +
        "    seen_u8 = a\n",
        ("while (a < 5):", "a = a + 1", "seen_u8 = a"),
    ),
    # What two ways leave differently is not known after them.
    (
        "    a:UInt8 = 1\n    if (seen_u8 > 1):\n        a = 2\n" +
        "    seen_u8 = a\n",
        ("a:UInt8 = 1", "seen_u8 = a"),
    ),
    # A read of memory is made, though nothing uses it.
    ("    a:UInt16 = seen_u16\n", ("a:UInt16 = seen_u16",)),
])
def test_what_is_not_known_is_left(
    source:str,
    kept:tuple[str, ...],
) -> None:
    """
    Checks that only what holds however the body runs is put in.
    """
    text:str = folded("def tried():\n" + source)

    for line in kept:
        assert (line in text), text
