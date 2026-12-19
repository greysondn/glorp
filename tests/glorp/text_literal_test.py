"""
Tests of text written where an array of a charset is declared, through the
constants pass, projects and the trace.
"""

import pathlib

import pytest

from .. import context
from . import (
    cli_test,
    constants_test,
    made_up,
    mips_trace,
    modules_test,
)
from .portable import (
    array_test,
    class_test,
)

glorp = context.glorp
lexparse = glorp.lexparse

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


@pytest.mark.parametrize("declared, at, expected", [
    ("NAME:Text[] = \"CAB\"", "NAME[0]", 0x82),
    ("NAME:Text[3] = \"CAB\"", "NAME[2]", 0x81),
    ("NAME:Text[2][2] = [\"AB\", \"C0\"]", "NAME[1][1]", 0x10),
    ("NAME:Text[4] = Text(\" \")", "NAME[3]", 0xFF),
    ("@static\n    NAME:Text[] = \"B\"", "Holder.NAME[0]", 0x81),
])
def test_text_is_the_bytes_of_its_charset(
    declared:str,
    at:str,
    expected:int,
) -> None:
    """
    Checks that a constant of a charset's array is its characters' bytes,
    with a length given or left out, by rows, as a fill and as a static.
    """
    if (declared.startswith("@static")):
        source:str = f"class Holder:\n    {declared}\n\n"
    else:
        source = f"@constant()\n{declared}\n\n"

    assert (constants_test.built(
        CHARSET + source + f"def f():\n    asm.mov(reg.a, imm8({at}))\n"
    ) == bytes([0xe8, expected]))


@pytest.mark.parametrize("source, message", [
    ("@constant()\nNAME:Text[] = \"AZ\"\n", "not in the charset Text"),
    ("@constant()\nNAME:Text[3] = \"AB\"\n", "no padding and no zero fill"),
    ("@constant()\nNAME:Text[] = \"\"\n", "cannot be text"),
    ("@constant()\nNAME:UInt8[] = \"AB\"\n", "no charset"),
    ("class Box:\n    n:UInt8\n\n@constant()\nNAME:Box[] = \"AB\"\n", "no " +
    "charset"),
    ("class Box:\n    n:UInt8\n\n@constant()\nNAME:Box[2] = [1, 2]\n", "no " +
    "type of"),
    ("class Box:\n    n:UInt8\n\nclass Holder:\n    held:Box[2] = 0\n",
     "takes no value of its own"),
])
def test_text_that_cannot_be_bytes_is_refused(
    source:str,
    message:str,
) -> None:
    """
    Checks that a character the charset lacks, a wrong length, empty text,
    and text for what is no charset are each errors.
    """
    with pytest.raises(ValueError, match=message):
        constants_test.built(CHARSET + source + "def f():\n    asm.nop()\n")


@pytest.mark.parametrize("body, expected", [
    ("    a:Text[] = \"CAB\"\n    return UInt32(a[0])\n", 0x82),
    ("    a:Text[3] = \"CAB\"\n    a = \"0 B\"\n    return UInt32(a[0])\n",
     0x10),
])
def test_text_is_written_to_arrays_in_portable_code(
    tmp_path:pathlib.Path,
    body:str,
    expected:int,
) -> None:
    """
    Checks that a local of a charset's array is declared and assigned with
    text.
    """
    trace:mips_trace.Trace = array_test.ran(
        array_test.built_with_struct(
            tmp_path,
            CHARSET + "def it() -> UInt32:\n" + body,
        ),
        {},
    )

    assert trace.registers[2] == expected


def test_text_for_an_array_of_no_charset_is_refused_in_portable_code(
    tmp_path:pathlib.Path,
) -> None:
    """
    Checks that text assigned to an array of the map that is of no charset is
    an error.
    """
    message:str = class_test.refused(
        tmp_path,
        CHARSET + "class Counter:\n    n:UInt8\n\n",
        "def it() -> UInt32:\n    flags = \"A0C\"\n    return 0\n",
    )

    assert "no charset" in message


@pytest.mark.parametrize("declared, body, expected", [
    ("{name: title, address: 0x100360, length: 3, type: 'Text[3]'}",
     "    title = \"BA0\"\n    return UInt32(title[2])\n", 0x10),
    ("{name: title, address: 0x100360, length: 3, type: 'Text[]'}",
     "    title = \"ABC\"\n    return UInt32(title[1])\n", 0x81),
    ("{name: named, address: 0x100360, length: 2, type: 'better::Named'}",
     "    named.name = \"CB\"\n    return UInt32(named.name[0])\n", 0x82),
])
def test_text_is_written_to_arrays_of_the_map(
    tmp_path:pathlib.Path,
    declared:str,
    body:str,
    expected:int,
) -> None:
    """
    Checks that a whole array of a charset in the map, and an array field of
    a struct in it, are assigned text.
    """
    game:pathlib.Path = array_test.written(
        tmp_path,
        bodies=(
            CHARSET + "class Named:\n    name:Text[2]\n\n" +
            "def it() -> UInt32:\n" + body
        ),
    )

    array_test.with_tables(tmp_path)
    path:pathlib.Path = tmp_path / "game.yaml"
    path.write_text(
        path.read_text(encoding="utf-8").replace(
            "variables:\n",
            f"variables:\n    -   {declared}\n",
            1,
        ),
        encoding="utf-8",
    )
    project:pathlib.Path = made_up.patch_file(
        tmp_path,
        "patch.yaml",
        "    - {name: it, what: 'main::second', to: 'better::it'}\n",
    )
    out:pathlib.Path = tmp_path / "out"

    assert cli_test.run("apply", project, "--game", game, "--out", out) == 0

    trace:mips_trace.Trace = array_test.ran(cli_test.patched(out), {})

    assert trace.registers[2] == expected


def test_a_text_declaration_prints_as_it_was_written() -> None:
    """
    Checks that text in a constant, a field, a local and an assignment
    reads back from the printer as the same tree.
    """
    text:str = (
        CHARSET +
        "class Named:\n    name:Text[2] = \"AB\"\n\n"
        "@constant()\nNAME:Text[2][1] = [\"A\", \"B\"]\n\n"
        "def f():\n    a:Text[] = \"CAB\"\n    a = \"BAC\"\n"
    )
    first:str = lexparse.Printer().print_tree(modules_test.read({"main": text})["main"])

    assert "name:Text[2] = \"AB\"" in first
    assert "a:Text[] = \"CAB\"" in first
    assert lexparse.Printer().print_tree(modules_test.read({"main": first})["main"]) == first


def test_an_array_of_a_charset_is_passed_to_a_parameter_of_one(
    tmp_path:pathlib.Path,
) -> None:
    """
    Checks that a parameter declared as a charset's array takes a local
    declared with text, by value and by reference, with rows.
    """
    source:str = (
        CHARSET +
        "def last(s:Text[2]) -> UInt32:\n    return UInt32(s[1])\n\n"
        "def clear(s:&Text[2]):\n    s[0] = Text(\" \")\n\n"
        "def it() -> UInt32:\n"
        "    a:Text[2][2] = [\"AB\", \"C0\"]\n"
        "    clear(&a[0])\n"
        "    return (last(a[0]) << 8) + UInt32(a[0][0])\n"
    )
    trace:mips_trace.Trace = array_test.ran(
        array_test.built_with_struct(tmp_path, source),
        {},
    )

    assert trace.registers[2] == 0x81FF
