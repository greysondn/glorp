"""
Tests of variables declared in source: their places in free RAM, and what
they are given to start with.
"""

import pathlib

import pytest

from .. import context
from . import made_up, mips_trace, modules_test
from .portable import array_test
from .snes import project_test

glorp = context.glorp
lexparse = glorp.lexparse

RAM:str = (
    "            free:\n"
    "                -   {{start: 0x100400, end: 0x100500, " +
    "grade: certain, evidence: e, ram: true}}\n"
)
"""
The made-up game's free RAM.
"""


@pytest.fixture(name="ran")
def fixture_ran(tmp_path:pathlib.Path, monkeypatch:pytest.MonkeyPatch):
    """
    Give what builds bodies into the made-up game with free RAM, and runs
    `it`.

    Args:
        tmp_path: a folder
        monkeypatch: changes the made-up map for the test

    Returns:
        what takes the bodies and the registers, and gives the trace
    """
    monkeypatch.setattr(
        made_up,
        "MAP",
        made_up.MAP.replace("            free:\n", RAM, 1),
    )

    def build(
        source:str,
        registers:dict[int, int]|None=None,
    ) -> mips_trace.Trace:
        """
        Build and run.

        Args:
            source: the bodies
            registers: what to set first

        Returns:
            the trace, once `it` has returned
        """
        game:bytes = array_test.built_with_struct(tmp_path, source)

        return array_test.ran(game, registers or {})

    return build


@pytest.mark.parametrize("source, expected", [
    # A number, set and then changed.
    (
        "count:UInt32 = 5\n\n"
        "def it() -> UInt32:\n"
        "    start_variables()\n"
        "    count = count + 1\n"
        "    return count\n",
        6,
    ),
    # An array from a list, and a signed number.
    (
        "table:UInt8[4] = [5, 6, 7, 8]\nlow:Int8 = -2\n\n"
        "def it() -> UInt32:\n"
        "    start_variables()\n"
        "    table[1] = 9\n"
        "    return UInt32(table[1]) + UInt32(table[3]) + UInt32(low)\n",
        15,
    ),
    # Text of a charset, and a fill.
    (
        "class Text:\n    @static\n    CHARS = \"ABC 0\"\n\n"
        "name:Text[] = \"CAB\"\nfill:UInt8[3] = 2\n\n"
        "def it() -> UInt32:\n"
        "    start_variables()\n"
        "    return UInt32(name[0]) + UInt32(fill[2])\n",
        4,
    ),
    # A struct, and an array of them at an index known when running.
    (
        "class Pair:\n    x:UInt16\n\n"
        "one:Pair\npairs:Pair[3]\nTOTAL:UInt32\nflag:Bool = 1\n\n"
        "def it(i:UInt32) -> UInt32:\n"
        "    start_variables()\n"
        "    one.x = 100\n"
        "    pairs[2].x = 40\n"
        "    pairs[i].x = 2\n"
        "    TOTAL = UInt32(pairs[0].x) + UInt32(pairs[2].x) + UInt32(one.x)\n"
        "    if (flag != 0):\n"
        "        TOTAL = TOTAL + 1\n"
        "    return TOTAL\n",
        143,
    ),
    # A local of the same name covers the variable.
    (
        "n:UInt32 = 5\n\n"
        "def it() -> UInt32:\n"
        "    start_variables()\n"
        "    n:UInt32 = 9\n"
        "    return n\n",
        9,
    ),
])
def test_a_variable_is_kept_in_free_ram(
    ran,
    source:str,
    expected:int,
) -> None:
    """
    Checks that variables of source are read and written, after being given
    what they start with.
    """
    assert ran(source).registers[2] == expected


@pytest.mark.parametrize("declared, read, expected", [
    ("c:Char = \"A\"", "UInt32(c)", 65),
    ("c:Char[] = \"AB\"", "UInt32(c[1])", 66),
    ("f:UFixed16F8 = 1.5", "UInt32(f)", 0x180),
    ("f:Fixed16F8 = -1.5", "UInt32(UInt16(f))", 0xFE80),
    ("f:UFixed16F8[2] = [1.5, 2]", "UInt32(f[0]) + UInt32(f[1])", 0x380),
    ("@constant()\nHALF:UFixed16F8 = 2.5\nf:UFixed16F8 " +
    "= HALF", "UInt32(f)", 0x280),
])
def test_a_variable_of_a_fixed_point_or_char_type(
    ran,
    declared:str,
    read:str,
    expected:int,
) -> None:
    """
    Checks that such a variable starts as the integers its value is held in,
    which portable code reads.
    """
    trace:mips_trace.Trace = ran(
        f"{declared}\n\n"
        "def it() -> UInt32:\n"
        "    start_variables()\n"
        f"    return {read}\n"
    )

    assert trace.registers[2] == expected


@pytest.mark.parametrize("declared, to, read, expected", [
    ("count:UInt32 = 5", "9", "count", 9),
    ("count:UInt32", "9", "count", 9),
    ("low:Int8 = 1", "-3", "UInt32(low)", 0xFFFFFFFD),
    ("table:UInt8[] = [1]", "[4, 5]", "UInt32(table[1])", 5),
    ("f:UFixed16F8 = 1", "2.5", "UInt32(f)", 0x280),
])
def test_a_patch_says_what_a_variable_starts_with(
    ran,
    tmp_path:pathlib.Path,
    monkeypatch:pytest.MonkeyPatch,
    declared:str,
    to:str,
    read:str,
    expected:int,
) -> None:
    """
    Checks that a patch of a variable of source gives its start value, in
    place of the one declared.
    """
    written = made_up.patch_file

    def patch_file(folder:pathlib.Path, name:str, patches:str):
        """
        Write the project with the variable's patch too.

        Args:
            folder: where
            name: the file
            patches: the other patches

        Returns:
            the project
        """
        word:str = declared.partition(":")[0]

        return written(
            folder,
            name,
            patches +
            f"    - {{name: v, what: 'better::{word}', to: {to}}}\n",
        )

    monkeypatch.setattr(made_up, "patch_file", patch_file)

    trace:mips_trace.Trace = ran(
        f"{declared}\n\n"
        "def it() -> UInt32:\n"
        "    start_variables()\n"
        f"    return {read}\n"
    )

    assert trace.registers[2] == expected


def test_an_annotated_variable_goes_in_its_range(
    ran,
    monkeypatch:pytest.MonkeyPatch,
) -> None:
    """
    Checks that a variable that needs something is put in the map's range
    that provides it, and one that needs nothing in free RAM.
    """
    monkeypatch.setattr(made_up, "MAP", made_up.MAP.replace(
        "variables:\n",
        "variables:\n"
        "    -   {{name: fast, address: 0x100600, length: 16, " +
        "type: 'Annotated(UInt8[16], \"zero_page\")'}}\n",
        1,
    ))

    trace:mips_trace.Trace = ran(
        "near:Annotated(UInt32, \"zero_page\")\nfar:UInt32\n\n"
        "def it() -> UInt32:\n"
        "    near = 3\n"
        "    far = 4\n"
        "    return near + far\n"
    )

    assert trace.registers[2] == 7
    assert trace.peek(0x80100600, 4) == (3).to_bytes(4, "little")
    assert trace.peek(0x80100400, 4) == (4).to_bytes(4, "little")


def test_an_annotated_variable_prints_as_it_was_written() -> None:
    """
    Checks that its annotations read back from the printer.
    """
    source:str = "near:Annotated(UInt8, \"zero_page\") = 1\n"
    printer = lexparse.Printer()

    assert printer.print_tree(
        modules_test.read({"main": source})["main"],
    ) == source


def test_an_instruction_names_a_variable(ran) -> None:
    """
    Checks that an operand may be a variable's address.
    """
    trace:mips_trace.Trace = ran(
        "count:UInt32\n\n"
        "def it() -> UInt32:\n"
        "    asm.lui(reg.t0, carried_high(count))\n"
        "    asm.addiu(reg.t1, reg.zero, 9)\n"
        "    asm.sw(reg.t1, offset(low(count), reg.t0))\n"
        "    asm.lw(reg.v0, offset(low(count), reg.t0))\n"
        "    asm.jr(reg.ra)\n"
        "    asm.sll(reg.zero, reg.zero, 0)\n"
    )

    assert trace.registers[2] == 9


def test_a_machine_function_declares_its_own_storage(ran) -> None:
    """
    Checks that a variable declared in a machine level function is its own,
    however another of the module's is named.
    """
    trace:mips_trace.Trace = ran(
        "count:UInt32\n\n"
        "def it() -> UInt32:\n"
        "    count:UInt32\n"
        "    asm.lui(reg.t0, carried_high(count))\n"
        "    asm.addiu(reg.t1, reg.zero, 7)\n"
        "    asm.sw(reg.t1, offset(low(count), reg.t0))\n"
        "    asm.lw(reg.v0, offset(low(count), reg.t0))\n"
        "    asm.jr(reg.ra)\n"
        "    asm.sll(reg.zero, reg.zero, 0)\n"
    )

    assert trace.registers[2] == 7


def test_a_declaration_in_a_body_prints_as_it_was_written() -> None:
    """
    Checks that it reads back from the printer the same.
    """
    printer = lexparse.Printer()
    first:str = printer.print_tree(modules_test.read(
        {"main": "def f():\n    count:UInt8\n    asm.nop()\n"},
    )["main"])

    assert "    count:UInt8\n    asm.nop()\n" in first


@pytest.mark.parametrize("source, message", [
    (
        "def it() -> UInt32:\n    n:UInt32\n    return 1\n",
        "only a machine level function declares storage",
    ),
    (
        "count:UInt32 = 5\n\ndef it() -> UInt32:\n    return count\n",
        "nothing built calls start_variables",
    ),
    (
        "big:UInt8[4096]\n\ndef it() -> UInt32:\n    return UInt32(big[0])\n",
        "there is no free RAM for better.big",
    ),
    (
        "class Pair:\n    x:UInt16\n\np:Pair = 1\n\n"
        "def it() -> UInt32:\n    return UInt32(p.x)\n",
        "cannot be given a value",
    ),
    (
        "count = 5\n\ndef it() -> UInt32:\n    return UInt32(count)\n",
        "say its type",
    ),
    (
        "a:Annotated(UInt8, \"zero_page\")\n\ndef it() -> UInt32:\n" +
        "    return UInt32(a)\n",
        "needs \"zero_page\"",
    ),
    (
        "a:UInt8[]\n\ndef it() -> UInt32:\n    return UInt32(a[0])\n",
        "has no length",
    ),
])
def test_what_is_no_variable_is_refused(
    ran,
    capsys:pytest.CaptureFixture,
    source:str,
    message:str,
) -> None:
    """
    Checks that each of these is an error that says why.
    """
    with pytest.raises(AssertionError):
        ran(source)

    assert message in capsys.readouterr().err


def test_a_variable_prints_as_it_was_written() -> None:
    """
    Checks that variables read back from the printer the same.
    """
    source:str = "count:UInt8\ntable:UInt16[] = [1, 2]\n"
    printer = lexparse.Printer()
    first:str = printer.print_tree(
        modules_test.read({"main": source})["main"],
    )

    assert first == source


def test_variables_on_a_cartridge(
    tmp_path:pathlib.Path,
    monkeypatch:pytest.MonkeyPatch,
) -> None:
    """
    Checks the 65816 with a variable of another module, set where
    `start_variables` is written.
    """
    monkeypatch.setattr(project_test, "MAP", project_test.MAP.replace(
        "variables:\n",
        "    regions:\n        rom:\n            free:\n"
        "                -   {{start: 0x809000, end: 0x809100, " +
        "grade: certain, evidence: e}}\n"
        "                -   {{start: 0x7E1000, end: 0x7E1100, " +
        "grade: certain, evidence: e, ram: true}}\n"
        "variables:\n",
    ))
    (tmp_path / "other.glorp").write_text(
        "base:UInt16 = 0x1000\ntable:UInt16[3] = [5, 0x234, 9]\n",
        encoding="utf-8",
    )

    image:bytes = project_test.applied(
        tmp_path,
        project_test.CALLING_PATCH,
        bodies=(
            "from main import seen\n"
            "from other import base, table\n\n"
            "def rewritten():\n"
            "    start_variables()\n"
            "    base = base + 1\n"
            "    seen = 1\n"
            "    i:UInt16 = seen\n"
            "    seen = base + table[i]\n"
        ),
    )

    assert project_test.outcome(image)[0] == 0x1235


def test_annotated_code_builds_and_runs(ran) -> None:
    """
    Checks that annotations on a class, its method and field, a function, a
    parameter and a local leave what runs as it was.
    """
    trace:mips_trace.Trace = ran(
        "@constant()\n"
        "TWICE:Annotated(UInt32, \"factor\") = 2\n\n"
        "@annotate(\"wire\")\n"
        "class Pair:\n"
        "    x:Annotated(UInt16, \"odd\")\n"
        "    @annotate(\"reader\")\n"
        "    def doubled(self) -> UInt32:\n"
        "        return UInt32(self.x) + UInt32(self.x)\n\n"
        "one:Pair\n\n"
        "@annotate(\"hot\")\n"
        "def it(a:Annotated(UInt32, \"left\"))"
        " -> Annotated(UInt32, \"sum\"):\n"
        "    one.x = 20\n"
        "    b:Annotated(UInt32, \"kept\") = a\n"
        "    return one.doubled() + b + TWICE - 2\n",
        {4: 2},
    )

    assert trace.registers[2] == 42
