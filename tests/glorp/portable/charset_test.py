"""
Tests of charset classes in portable bodies, through projects and the trace.
"""

import pathlib

import pytest

from .. import (
    made_up,
    mips_trace,
)
from . import (
    array_test,
    class_test,
)

CHARSET:str = (
    "class Text:\n"
    "    @static\n"
    "    CHARS = \"ABC 0\"\n"
    "    @static\n"
    "    CODES:UInt8[5] = [0x80, 0x81, 0x82, 0xFF, 0x10]\n\n"
)
"""
A charset whose codes are not the places of its characters.
"""

@pytest.mark.parametrize("source, expected", [
    ("def it() -> UInt32:\n    return UInt32(Text(\"C\"))\n", 0x82),
    ("def it() -> UInt32:\n    x:UInt8 = Text(\" \")\n    return UInt32(x) " +
    "+ 1\n",
     0x100),
    ("def it() -> UInt32:\n    return UInt32(table[1]) " +
    "+ UInt32(Text(\"0\"))\n", 27),
])
def test_a_charset_gives_a_character_its_byte(
    tmp_path:pathlib.Path,
    source:str,
    expected:int,
) -> None:
    """
    Checks that a character looked up in a charset is its byte in portable
    code, built when the project is.
    """
    trace:mips_trace.Trace = array_test.ran(
        array_test.built_with_struct(tmp_path, CHARSET + source),
        {},
    )

    assert trace.registers[2] == expected

def test_a_character_outside_the_charset_is_refused_in_portable_code(
    tmp_path:pathlib.Path,
) -> None:
    """
    Checks that a character the charset lacks cannot be resolved.
    """
    message:str = class_test.refused(
        tmp_path,
        CHARSET + "class Counter:\n    n:UInt8\n\n",
        "def it() -> UInt32:\n    return UInt32(Text(\"Z\"))\n",
    )

    assert "not in the charset" in message

@pytest.mark.parametrize("source, expected", [
    ("def it() -> UInt32:\n    v:UInt8[2] = Text(\"AB\")\n" +
    "    return UInt32(v[1])\n", 0x81),
    ("def it() -> UInt32:\n    v:Text[2] = \"AB\"\n" +
    "    v = Text(\"CA\")\n    return UInt32(v[0])\n", 0x82),
    ("def it() -> UInt32:\n    c:Text = \"B\"\n    return UInt32(c)\n",
     0x81),
    ("def it() -> UInt32:\n    c:Text = Text(\"C\")\n" +
    "    return UInt32(c) + 1\n", 0x83),
    ("def it() -> UInt32:\n    c:Text = \"A\"\n    c = Text(\" \")\n" +
    "    return UInt32(c)\n", 0xFF),
])
def test_a_charset_call_takes_a_whole_text_and_a_character_has_its_type(
    tmp_path:pathlib.Path,
    source:str,
    expected:int,
) -> None:
    """
    Checks that a charset call on several characters gives their bytes
    outside a declaration, and that a variable of the charset's type is one
    byte of it.
    """
    trace:mips_trace.Trace = array_test.ran(
        array_test.built_with_struct(tmp_path, CHARSET + source),
        {},
    )

    assert trace.registers[2] == expected
