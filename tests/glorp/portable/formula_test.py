"""
Tests of raising long formulas and compound conditions on the 65816: a load
and any number of steps of the accumulator and a store are one assignment
that works left to right, and tests joined by `and` and `or`, in the shapes
a compiler makes them, are one condition. The raised function does what the
instructions did on the trace, which also shows that what is written has the
order of its operations right.

Every function here is made up.
"""

from typing import Any

import pytest

from ... import context
from . import (
    raise_machines_test as machines,
    raise_test as raising,
)

glorp = context.glorp

B:str = raising.BYTE_AT
W:str = raising.WORD_AT

BRANCHES:dict[str, str] = {
    "bcc": "90", "bcs": "b0", "bra": "80", "beq": "f0", "bne": "d0",
}
"""
The branches these functions use, by mnemonic.
"""

BUMP_TEN:str = "af" + B + "18" + "690a" + "8f" + B
"""
Load the byte, add 10 and store it.
"""

BUMP_ONE:str = "af" + B + "18" + "6901" + "8f" + B
"""
Load the byte, add 1 and store it.
"""


def assemble(*parts:str|tuple[str, str]) -> str:
    """
    Join bytes in hex, with branches to labels worked out.

    Args:
        parts: hex text; a label as ("label", name); a branch as
               (mnemonic, name)

    Returns:
        the hex of all of it
    """
    places:dict[str, int] = {}
    size:int = 0

    for part in parts:
        if (isinstance(part, str)):
            size += len(part) // 2
        elif (part[0] == "label"):
            places[part[1]] = size
        else:
            size += 2

    ret:str = ""
    size = 0

    for part in parts:
        if (isinstance(part, str)):
            ret += part
            size += len(part) // 2
        elif (part[0] != "label"):
            size += 2
            ret += BRANCHES[part[0]] + f"{(places[part[1]] - size) & 0xFF:02x}"

    return ret


def run_both(code:str, text:str, starts:list[tuple[int, int]]) -> str:
    """
    Raise a function, check what it is written as, and check that the raised
    function lowered again leaves the byte and the word as the instructions
    did, from each start.

    Args:
        code: the function's bytes in hex
        text: what the raised text has to hold
        starts: what the byte and the word hold before each run

    Returns:
        the raised text
    """
    function, was_raised = raising.raised(code)
    written:str = raising.text_of(function)

    assert was_raised, written
    assert text in written, written
    assert "asm." not in written, written
    assert "goto" not in written, written

    machine:Any = raising.lowering.lowered(written, "jsl")
    built:bytes = raising.lowering.built(machine)

    for byte, word in starts:
        wanted:tuple[int, int] = raising.ran_code(
            bytes.fromhex(code), byte, word,
        )
        got:tuple[int, int] = raising.ran_code(built, byte, word)

        assert got == wanted, (written, byte, word)

    return written


BYTES:list[tuple[int, int]] = [(start, 0x1234) for start in range(0, 14)]
"""
Every byte around the made-up limits, 3 and 9.
"""


def test_two_tests_of_one_load_are_an_and() -> None:
    """
    Checks a range: a compare, and a second compare of what the first left
    in A, which both jump over the block.
    """
    code:str = assemble(
        "e220", "af" + B, "c903", ("bcc", "skip"), "c909", ("bcs", "skip"),
        BUMP_TEN, ("label", "skip"), "6b",
    )

    run_both(code, "if ((seen_u8 >= 3) and (seen_u8 < 9)):", BYTES)


def test_two_tests_that_each_load_are_an_and() -> None:
    """
    Checks the same, with each test loading the variable again.
    """
    code:str = assemble(
        "e220", "af" + B, "c903", ("bcc", "skip"),
        "af" + B, "c909", ("bcs", "skip"),
        BUMP_TEN, ("label", "skip"), "6b",
    )

    run_both(code, "if ((seen_u8 >= 3) and (seen_u8 < 9)):", BYTES)


def test_a_test_that_jumps_to_the_block_is_an_or() -> None:
    """
    Checks that a jump to the start of the block, where one test is enough,
    is an `or` with the test after it.
    """
    code:str = assemble(
        "e220", "af" + B, "c903", ("bcc", "body"), "c909", ("bcc", "skip"),
        ("label", "body"), BUMP_TEN, ("label", "skip"), "6b",
    )

    run_both(code, "if ((seen_u8 < 3) or (seen_u8 >= 9)):", BYTES)


def test_three_tests_nest_by_where_each_jumps() -> None:
    """
    Checks an `and` of a test and an `or`: which is inside the other is read
    from where each jump goes.
    """
    code:str = assemble(
        "e220", "af" + B, "c903", ("bcc", "skip"),
        "c906", ("bcc", "body"), "c90a", ("bcc", "skip"),
        ("label", "body"), BUMP_TEN, ("label", "skip"), "6b",
    )

    run_both(
        code,
        "if ((seen_u8 >= 3) and ((seen_u8 < 6) or (seen_u8 >= 0xa))):",
        BYTES,
    )


def test_an_else_is_kept_with_a_compound_condition() -> None:
    """
    Checks that the block that is jumped over has its else, as with one test.
    """
    code:str = assemble(
        "e220", "af" + B, "c903", ("bcc", "else"), "c909", ("bcs", "else"),
        BUMP_TEN, ("bra", "done"), ("label", "else"), BUMP_ONE,
        ("label", "done"), "6b",
    )

    text:str = run_both(
        code, "if ((seen_u8 >= 3) and (seen_u8 < 9)):", BYTES,
    )

    assert "else:" in text, text


def test_a_while_runs_on_a_compound_condition() -> None:
    """
    Checks a loop tested at the top by two tests that both leave it.
    """
    code:str = assemble(
        "e220", ("label", "top"), "af" + B, "c903", ("bcc", "out"),
        "c909", ("bcs", "out"), BUMP_ONE, ("bra", "top"),
        ("label", "out"), "6b",
    )

    run_both(
        code,
        "while ((seen_u8 >= 3) and (seen_u8 < 9)):",
        [(start, 0) for start in (0, 3, 5, 8, 9, 12)],
    )


def test_tests_that_are_not_one_condition_are_nested_ifs() -> None:
    """
    Checks that a test whose jump goes somewhere else is a block of its own:
    the first test's block holds the second test and more that follows it.
    """
    code:str = assemble(
        "e220", "af" + B, "c903", ("bcc", "outer"),
        "af" + B, "c909", ("bcs", "inner"), BUMP_TEN, ("label", "inner"),
        BUMP_ONE, ("label", "outer"), "6b",
    )

    text:str = run_both(code, "if (seen_u8 >= 3):", BYTES)

    assert "if (seen_u8 < 9):" in text, text


FORMULAS:list[tuple[str, str]] = [
    # A sum and a difference and a mask.
    ("c220" + "af" + W + "18" + "6f" + W + "38" + "e90300" + "2900f0" +
     "8f" + W, "seen_u16 = seen_u16 + seen_u16 - 3 & 0xf000"),
    # A mask, then an or: the order is the order of the instructions.
    ("c220" + "af" + W + "29f00f" + "0900ff" + "8f" + W,
     "seen_u16 = seen_u16 & 0xff0 | 0xff00"),
    ("c220" + "af" + W + "090f00" + "29f003" + "8f" + W,
     "seen_u16 = (seen_u16 | 0xf) & 0x3f0"),
    # Steps, an exclusive or and a shift of a byte.
    ("e220" + "af" + B + "18" + "69c8" + "1a" + "1a" + "4955" + "0a" +
     "8f" + B, "seen_u8 = (seen_u8 + 0xc8 + 2 ^ 0x55) << 1"),
    # A number first, and a sum that needs the carry set twice.
    ("c220" + "a90500" + "18" + "6f" + W + "38" + "e90100" + "38" +
     "e90100" + "8f" + W, "seen_u16 = 5 + seen_u16 - 1 - 1"),
]
"""
Formulas of the accumulator, and what each is written as.
"""


@pytest.mark.parametrize("code, text", FORMULAS)
def test_a_long_formula_is_one_assignment(code:str, text:str) -> None:
    """
    Checks that a load, many steps and a store are one statement worked from
    the left, and what is written does the same.
    """
    code += "6b"
    function, was_raised = raising.raised(code)
    written:str = raising.text_of(function)

    assert was_raised, written
    assert text in written, written

    machine:Any = raising.lowering.lowered(written, "jsl")
    built:bytes = raising.lowering.built(machine)

    for byte, word in ((0x6E, 0xF123), (0, 0), (255, 0xFFFF), (9, 7)):
        wanted:tuple[int, int] = raising.ran_code(
            bytes.fromhex(code), byte, word,
        )

        assert raising.ran_code(built, byte, word) == wanted, written


def test_a_formula_with_a_step_that_is_not_one_is_left_whole() -> None:
    """
    Checks that a call in the middle of a formula, or an add with the carry
    not made ready, leaves the function as the instructions.
    """
    for code in (
        "c220" + "af" + W + "18" + "6f" + W + "ea" + "8f" + W + "6b",
        "c220" + "af" + W + "18" + "6f" + W + "6f" + W + "8f" + W + "6b",
    ):
        function, was_raised = raising.raised(code)

        assert not was_raised, raising.text_of(function)


def test_the_6502_reads_two_variables_in_one_condition() -> None:
    """
    Checks that the tests of a condition may be of different variables, on a
    processor with one width.
    """
    written, was = machines.raised(
        glorp.isa.mos6502.Reader(),
        machines.NES,
        "a510" + "c903" + "900d" + "a511" + "c909" + "b007" +
        "a510" + "18" + "6901" + "8510" + "60",
        machines.NAMES,
        machines.BYTES,
    )

    assert was, written
    assert "if ((first >= 3) and (second < 9)):" in written, written
