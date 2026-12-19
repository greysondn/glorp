"""
Tests of raising a decoded 65816 function that branches and loops: a compare
of a variable and the branch on it, with the labels they go to, is an `if`, a
`while` or a `do while`, and the raised function does what the instructions
did on the trace.

Every function here is made up.
"""

from typing import Any

import pytest

from . import raise_test as raising

B:str = raising.BYTE_AT
"""
The long address of the made-up byte.
"""

W:str = raising.WORD_AT
"""
The long address of the made-up word.
"""

BUMP_ONE:str = "af" + B + "18" + "6901" + "8f" + B
"""
Load the byte, add 1 and store it.
"""

BUMP_TEN:str = "af" + B + "18" + "690a" + "8f" + B
"""
Load the byte, add 10 and store it.
"""

CASES:list[tuple[str, str, list[int]]] = [
    # A top-tested loop.
    ("e220" + "af" + B + "c905" + "b00d" + BUMP_ONE + "80eb" + "6b",
     "while (seen_u8 < 5):", [0, 3, 5, 9]),
    # A loop tested at the bottom.
    ("e220" + BUMP_ONE + "af" + B + "c905" + "90ed" + "6b",
     "do while (seen_u8 < 5):", [0, 3, 5, 9]),
    # A branch over a block.
    ("e220" + "af" + B + "c905" + "b00b" + BUMP_TEN + "6b",
     "if (seen_u8 < 5):", [0, 3, 5, 9]),
    # A branch over a block and a jump over the else.
    ("e220" + "af" + B + "c905" + "b00d" + BUMP_TEN + "800b" + BUMP_ONE + "6b",
     "else:", [0, 3, 5, 9]),
    # A branch on zero.
    ("e220" + "af" + B + "f00b" + BUMP_TEN + "6b",
     "if (seen_u8 != 0):", [0, 3, 255]),
    # A loop on zero.
    ("e220" + "af" + B + "f00d" + BUMP_TEN + "80ed" + "6b",
     "while (seen_u8 != 0):", [0, 250, 6]),
]
"""
Functions that branch, a text each has to be raised with, and what the byte
holds before each run of it.
"""


@pytest.mark.parametrize("code, text, starts", CASES)
def test_a_function_that_branches_is_raised_and_does_the_same(
    code:str,
    text:str,
    starts:list[int],
) -> None:
    function, was_raised = raising.raised(code)
    written:str = raising.text_of(function)

    assert was_raised, written
    assert text in written, written
    assert "asm." not in written, written
    assert "goto" not in written, written

    machine:Any = raising.lowering.lowered(written, "jsl")
    built:bytes = raising.lowering.built(machine)

    for start in starts:
        wanted:tuple[int, int] = raising.ran_code(
            bytes.fromhex(code), start, 0,
        )

        assert raising.ran_code(built, start, 0) == wanted, (written, start)


def test_a_while_in_an_if_is_raised_whole() -> None:
    # If the byte is not zero, then count it up to 5.
    code:str = (
        "e220" + "af" + B + "f015" + "af" + B + "c905" + "b00d" + BUMP_ONE +
        "80eb" + "6b"
    )
    function, was_raised = raising.raised(code)
    written:str = raising.text_of(function)

    assert was_raised, written
    assert "if (seen_u8 != 0):" in written
    assert "while (seen_u8 < 5):" in written


def test_a_block_that_changes_the_width_is_left_as_it_is() -> None:
    # Only the branch is taken with the width the rest is read with.
    function, was_raised = raising.raised(
        "e220" + "af" + B + "c905" + "b00b" + "c220" + "af" + W + "1a" +
        "8f" + W + "6b",
    )

    assert not was_raised, raising.text_of(function)


def test_a_branch_to_a_label_gone_to_twice_is_left_as_it_is() -> None:
    function, was_raised = raising.raised(
        "e220" + "af" + B + "c905" + "b00d" + BUMP_ONE + "80eb" + "6b",
    )

    assert was_raised

    # The same, with a second jump to the label at the top.
    function, was_raised = raising.raised(
        "e220" + "af" + B + "c905" + "b00d" + BUMP_ONE + "80eb" + "80e9" +
        "6b",
    )

    assert not was_raised, raising.text_of(function)
