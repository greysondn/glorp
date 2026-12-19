"""
Tests of arrays declared in source that are put in the image: in a function's
body where they are written, and a module's in free space once code names it.
"""

import pathlib

import pytest

from .. import context
from . import constants_test, mips_trace, modules_test
from .portable import array_test, class_test
from .snes import project_test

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

ROUTINE:str = (
    CHARSET +
    "def f():\n"
    "    asm.mov(reg.a, imm8(0))\n"
    "    @constant()\n"
    "    NAME:Text[] = [\"CAB\", 0]\n"
    "    @constant()\n"
    "    WIDE:UInt16[2] = [1, 0x203]\n"
    "    @constant()\n"
    "    LOW:Int8[1][2] = [[-1, 2]]\n"
)
"""
A routine with tables after an instruction.
"""


def test_a_constant_in_a_body_is_bytes_where_it_is_written() -> None:
    """
    Checks that a constant array in a function is its bytes there, in the
    machine's byte order, with text and numbers in one list of a charset.
    """
    assert (constants_test.built(ROUTINE) == bytes.fromhex(
        "e800" + "82808100" + "01000302" + "ff02"
    ))


def test_a_constant_in_a_body_is_a_label() -> None:
    """
    Checks that its name is where it is, before and after it is written.
    """
    text:str = (
        "def f():\n"
        "    asm.jmp(absolute(HERE))\n"
        "    @constant()\n"
        "    HERE:UInt8[1] = [7]\n"
    )
    code:bytes = constants_test.built(text)

    assert code[0] == 0x5f
    assert int.from_bytes(code[1:3], "little") & 0xFF == code.index(7) & 0xFF


def test_a_constant_in_a_body_prints_as_it_was_written() -> None:
    """
    Checks that a routine's tables read back from the printer the same.
    """
    printer = lexparse.Printer()
    first:str = printer.print_tree(
        modules_test.read({"main": ROUTINE})["main"],
    )

    assert "    @constant()\n    NAME:Text[] = [\"CAB\", 0]\n" in first
    assert printer.print_tree(
        modules_test.read({"main": first})["main"],
    ) == first


@pytest.mark.parametrize("body, message", [
    ("    @constant()\n    ONE:UInt8 = 1\n", "is no array"),
    ("    @constant()\n    one:UInt8[1] = [1]\n", "upper case"),
    ("    @inline\n    ONE:UInt8[1] = [1]\n", "marks a statement"),
])
def test_what_is_no_table_of_a_body_is_refused(
    body:str,
    message:str,
) -> None:
    """
    Checks that a number, a lower case name and another decorator are each
    errors in a body.
    """
    with pytest.raises(ValueError, match=message):
        constants_test.built("def f():\n    asm.nop()\n" + body)


@pytest.mark.parametrize("body, registers, expected", [
    ("def it(i:UInt32) -> UInt32:\n    return UInt32(TABLE[i])\n", {4: 2}, 7),
    ("def it(i:UInt32) -> UInt32:\n    return UInt32(WIDE[i]) " +
    "+ UInt32(TABLE[1])\n",
     {4: 1}, 0x1236 + 6),
    ("def it(i:UInt32) -> UInt32:\n" +
    "    return UInt32(NAME[i])\n", {4: 0}, 0x82),
    ("def it(i:UInt32, j:UInt32) -> UInt32:\n    return UInt32(GRID[i][j])\n",
     {4: 1, 5: 0}, 3),
])
def test_a_modules_array_is_placed_and_read_when_running(
    tmp_path:pathlib.Path,
    body:str,
    registers:dict[int, int],
    expected:int,
) -> None:
    """
    Checks that an element of a module's constant array, at an index known
    only when running, is read from where the array was placed.
    """
    source:str = (
        CHARSET +
        "@constant()\nTABLE:UInt8[4] = [5, 6, 7, 8]\n"
        "@constant()\nWIDE:UInt16[] = [0x1111, 0x1236]\n"
        "@constant()\nNAME:Text[] = \"CAB\"\n"
        "@constant()\nGRID:UInt8[2][2] = [[1, 2], [3, 4]]\n\n" +
        body
    )
    trace:mips_trace.Trace = array_test.ran(
        array_test.built_with_struct(tmp_path, source),
        registers,
    )

    assert trace.registers[2] == expected


def test_an_instruction_names_a_modules_array(tmp_path:pathlib.Path) -> None:
    """
    Checks that a module's array named only in an operand is placed, and
    that the operand has where it was placed.
    """
    source:str = (
        "@constant()\nTABLE:UInt8[4] = [5, 6, 7, 8]\n\n"
        "def it() -> UInt32:\n"
        "    asm.lui(reg.t0, carried_high(TABLE + 2))\n"
        "    asm.lbu(reg.v0, offset(low(TABLE + 2), reg.t0))\n"
        "    asm.jr(reg.ra)\n"
        "    asm.sll(reg.zero, reg.zero, 0)\n"
    )
    trace:mips_trace.Trace = array_test.ran(
        array_test.built_with_struct(tmp_path, source),
        {},
    )

    assert trace.registers[2] == 7

def test_an_array_is_read_from_a_cartridge(
    tmp_path:pathlib.Path,
    monkeypatch:pytest.MonkeyPatch,
) -> None:
    """
    Checks that portable code on the 65816 reads an element from the array's
    place in free space, at an index known only when running.
    """
    monkeypatch.setattr(project_test, "MAP", project_test.MAP.replace(
        "variables:\n",
        "    regions:\n        rom:\n            free:\n"
        "                -   {{start: 0x809000, end: 0x809100, " +
        "grade: certain, evidence: it is made empty}}\n"
        "variables:\n",
    ))

    image:bytes = project_test.applied(
        tmp_path,
        project_test.CALLING_PATCH,
        bodies=(
            "from main import seen\n\n"
            "@constant()\nTABLE:UInt16[3] = [5, 0x1234, 9]\n\n"
            "def rewritten():\n"
            "    seen = 1\n"
            "    i:UInt16 = seen\n"
            "    seen = TABLE[i]\n"
        ),
    )

    assert project_test.outcome(image)[0] == 0x1234

@pytest.mark.parametrize("body, message", [
    ("def it(i:UInt32):\n    TABLE[i] = 1\n", "cannot be assigned"),
    ("def put(n:&UInt8):\n    n = 1\n\ndef it():\n    put(&TABLE[0])\n",
     "cannot be given by reference"),
])
def test_an_array_in_the_image_is_not_written(
    tmp_path:pathlib.Path,
    body:str,
    message:str,
) -> None:
    """
    Checks that an element of a constant array is neither assigned to nor
    given by reference.
    """
    found:str = class_test.refused(
        tmp_path,
        "class Counter:\n    n:UInt8\n\n@constant()\nTABLE:UInt8[2] " +
        "= [1, 2]\n\n",
        body,
    )

    assert message in found

def _two_banks(monkeypatch:pytest.MonkeyPatch) -> None:
    """
    Give the 65816 test map free space in two banks. The cartridge has the
    first only, so the second can be asked for and never be built into.

    Args:
        monkeypatch: to change the map
    """
    monkeypatch.setattr(project_test, "MAP", project_test.MAP.replace(
        "variables:\n",
        "    regions:\n        rom:\n            free:\n"
        "                -   {{start: 0x809000, end: 0x809100, " +
        "grade: certain, evidence: it is made empty}}\n"
        "                -   {{start: 0x829000, end: 0x829100, " +
        "grade: certain, evidence: it is made empty}}\n"
        "variables:\n",
    ))


def _placed_with_bank(tmp_path:pathlib.Path, annotation:str) -> int:
    """
    Build a project with a table that asks for a bank, and say where in the
    image the table went.

    Args:
        tmp_path: a folder
        annotation: the type of the table, which may be annotated

    Returns:
        where the table's bytes are in the image
    """
    tmp_path.mkdir(parents=True, exist_ok=True)
    image:bytes = project_test.applied(
        tmp_path,
        project_test.CALLING_PATCH,
        bodies=(
            "from main import seen\n\n"
            "@constant()\nTABLE:" + annotation + " = [0x5A, 0xA5, 0x3C, 0xC3]"
            "\n\n"
            "def rewritten():\n"
            "    i:UInt16 = seen\n"
            "    seen = UInt16(TABLE[i])\n"
        ),
    )
    ret:int = image.find(bytes([0x5A, 0xA5, 0x3C, 0xC3]))

    return ret


def test_an_array_goes_in_the_bank_it_asks_for(
    tmp_path:pathlib.Path,
    monkeypatch:pytest.MonkeyPatch,
) -> None:
    """
    Checks that an array asking for the bank the cartridge has is placed, and
    that it is placed in free space of that bank.
    """
    _two_banks(monkeypatch)

    plain:int = _placed_with_bank(tmp_path / "a", "UInt8[4]")
    asked:int = _placed_with_bank(
        tmp_path / "b", "Annotated(UInt8[4], \"bank(0x80)\")",
    )

    assert (asked >= 0)
    assert (asked < 0x8000)
    assert (plain >= 0)


@pytest.mark.parametrize("bank, message", [
    ("0x81", "in the bank 0x81"),
    ("nowhere", "no number and no bank"),
])
def test_an_array_that_asks_for_a_bank_with_no_room_is_refused(
    tmp_path:pathlib.Path,
    monkeypatch:pytest.MonkeyPatch,
    capsys:pytest.CaptureFixture[str],
    bank:str,
    message:str,
) -> None:
    """
    Checks that a bank with no free space, and one that is no bank, are
    refused saying so.
    """
    _two_banks(monkeypatch)

    with pytest.raises(AssertionError):
        _placed_with_bank(
            tmp_path, f"Annotated(UInt8[4], \"bank({bank})\")",
        )

    assert message in capsys.readouterr().err

def test_an_array_of_addresses_is_laid_out_with_the_image() -> None:
    """
    Checks that a constant array may hold a name the image gives an address,
    or a part of it, and the address is written in the array's width.
    """
    code:bytes = constants_test.built(
        "def f():\n"
        "    @constant()\n"
        "    JUMPS:UInt16[3] = [low(table), 0x1234 + 1, low(port)]\n"
    )

    assert code == bytes.fromhex("3412" + "3512" + "f400")

def test_an_address_in_an_array_is_not_read_when_building(
    tmp_path:pathlib.Path,
) -> None:
    """
    Checks that an element that is an address cannot be worked out into a
    number, saying why.
    """
    with pytest.raises(ValueError, match="only when the image is laid out"):
        constants_test.built(
            "@constant()\nJUMPS:UInt16[2] = [low(port), 1]\n\n"
            "def f():\n"
            "    asm.mov(reg.a, imm8(JUMPS[0]))\n"
        )
