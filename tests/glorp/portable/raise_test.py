"""
Tests of raising a decoded 65816 function to portable statements: where all
of it is sums and copies of variables, it is written as them, and the
raised function does what the instructions did on the trace. The bytes the
compiler builds from it are its own, and may be fewer.

Every function here is made up.
"""

import functools
from typing import Any

import pytest

from ... import context
from .. import goto_test
from . import (
    in_place_test,
    w65816_lowering_test as lowering,
)

glorp = context.glorp
Address = glorp.address.Address
AddressRange = glorp.address.AddressRange

NAMES:dict[Any, str] = {
    Address("snes", None, in_place_test.BYTE): "main.seen_u8",
    Address("snes", None, in_place_test.WORD): "main.seen_u16",
}
"""
What the made-up variables are called where the decoder finds them.
"""

WIDTHS:dict[str, int] = {"main.seen_u8": 8, "main.seen_u16": 16}
"""
How many bits each is.
"""

BYTE_AT:str = "34127e"
"""
The long address of the byte, low first.
"""

WORD_AT:str = "ff3f7e"
"""
The long address of the word.
"""


def raised(code:str) -> tuple[Any, bool]:
    """
    Decode a made-up function, lift its jumps, and try to raise it.

    Args:
        code: its bytes, in hex

    Returns:
        the function, and whether it was raised
    """
    isa:Any = goto_test.snes_isa()
    start:Any = goto_test.SNES_START
    held:bytes = bytes.fromhex(code)
    function:Any = glorp.decoder.Decoder(
        isa,
        functools.partial(goto_test.copy_read, {start: held}),
        NAMES,
    ).decode("tried", AddressRange(start, start.offset + len(held)), "main")

    glorp.decoder.lift_jumps(function, isa)
    ret:tuple[Any, bool] = (
        function,
        glorp.decoder.raise_function(function, isa, WIDTHS),
    )

    return ret


def text_of(function:Any) -> str:
    """
    Print a function as the lowering tests read it.

    Args:
        function: the function

    Returns:
        its source, with its names as they are written there
    """
    tree:Any = glorp.lexparse.ast.AST()

    tree.add_node(function)

    ret:str = glorp.lexparse.Printer().print_tree(tree).replace("main.", "")

    return ret


def ran_code(
    code:bytes,
    byte:int,
    word:int,
) -> tuple[int, int]:
    """
    Run a body, and read the byte and the word after it.

    Args:
        code: the body
        byte: what the byte holds before
        word: what the word holds before

    Returns:
        what they hold after
    """
    memory:dict[int, int] = {
        in_place_test.BYTE: byte,
        in_place_test.WORD: word & 0xFF,
        in_place_test.WORD + 1: word >> 8,
    }
    trace, _ = lowering.ran(code, [0, 0, 0], memory, 0, True, 1)
    ret:tuple[int, int] = (
        trace.peek(in_place_test.BYTE, 1),
        trace.peek(in_place_test.WORD, 2),
    )

    return ret


CASES:list[tuple[str, str]] = [
    ("e220" + "18af" + BYTE_AT + "6905" + "8f" + BYTE_AT + "6b",
     "seen_u8 = seen_u8 + 5"),
    ("c220" + "38af" + WORD_AT + "e9e803" + "8f" + WORD_AT + "6b",
     "seen_u16 = seen_u16 - 0x3e8"),
    ("c220" + "af" + WORD_AT + "29ff00" + "8f" + WORD_AT + "6b",
     "seen_u16 = seen_u16 & 0xff"),
    ("c220" + "af" + WORD_AT + "0900f0" + "8f" + WORD_AT + "6b",
     "seen_u16 = seen_u16 | 0xf000"),
    ("c220" + "af" + WORD_AT + "1a1a1a" + "8f" + WORD_AT + "6b",
     "seen_u16 = seen_u16 + 3"),
    ("c220" + "af" + WORD_AT + "3a" + "8f" + WORD_AT + "6b",
     "seen_u16 = seen_u16 - 1"),
    ("e220" + "a92a" + "8f" + BYTE_AT + "6b",
     "seen_u8 = 0x2a"),
    ("c220" + "af" + WORD_AT + "8f" + WORD_AT + "6b",
     "seen_u16 = seen_u16"),
    ("c220" + "18af" + WORD_AT + "6f" + WORD_AT + "8f" + WORD_AT + "6b",
     "seen_u16 = seen_u16 + seen_u16"),
    ("c220" + "af" + WORD_AT + "0a" + "8f" + WORD_AT + "6b",
     "seen_u16 = seen_u16 << 1"),
    ("c220" + "af" + WORD_AT + "4a" + "8f" + WORD_AT + "6b",
     "seen_u16 = seen_u16 >> 1"),
]
"""
Functions of the fragments, and what they are written as.
"""


@pytest.mark.parametrize("code, text", [
    case for case in CASES
])
def test_a_function_of_fragments_is_raised_and_does_the_same(
    code:str,
    text:str,
) -> None:
    """
    Checks that the statements are written, nothing else is left, and the
    function raised and lowered again leaves the byte and the word as the
    instructions did.
    """
    function, was_raised = raised(code)
    written:str = text_of(function)

    assert (was_raised), written
    assert (text in written), written
    assert ("asm." not in written), written

    wanted:tuple[int, int] = ran_code(bytes.fromhex(code), 0x6E, 0xF123)
    machine:Any = lowering.lowered(written, "jsl")
    got:tuple[int, int] = ran_code(lowering.built(machine), 0x6E, 0xF123)

    assert (got == wanted), written


def test_a_function_with_anything_else_is_left_whole() -> None:
    """
    Checks that a function is not partly raised: a sum then a branch, a
    sum of a variable that is not as wide as A, and an add with no carry
    cleared are left as the instructions.
    """
    for code in (
        # A sum, then a call.
        "e220" + "18af" + BYTE_AT + "6905" + "8f" + BYTE_AT + "ea6b",
        # A word sum on a byte.
        "c220" + "18af" + BYTE_AT + "6905" + "00" + "8f" + BYTE_AT + "6b",
        # An add with no carry cleared.
        "e220" + "af" + BYTE_AT + "6905" + "8f" + BYTE_AT + "6b",
    ):
        function, was_raised = raised(code)
        written:str = text_of(function)

        assert (not was_raised), written
        assert ("asm." in written), written


def test_a_return_that_is_not_the_end_is_no_fragment() -> None:
    """
    Checks that an `rtl` in the middle keeps the function as it is.
    """
    function, was_raised = raised(
        "e220" + "18af" + BYTE_AT + "6905" + "8f" + BYTE_AT + "6b" + "6b",
    )

    assert (not was_raised), text_of(function)
