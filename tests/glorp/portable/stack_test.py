"""
Tests of the processor's stack as portable statements: `stack_push` and
`stack_pull` lower as `pha` and `pla` and run as the trace says, a block has
to pull all that it pushes, they are raised from the instructions, and the
`Stack` class of the SNES library lays them out where it is called.

Every variable and number here is made up.
"""

import pathlib
from typing import Any

import pytest

from ... import context
from ..snes import main_test
from . import (
    in_place_test,
    lowering_test as mips_lowering,
    raise_machines_test as machines,
    raise_test as raising,
    w65816_lowering_test as lowering,
)

glorp = context.glorp


@pytest.mark.parametrize("source, byte, word, after_byte, after_word", [
    # What is pushed comes back, and a number between does not touch it.
    ("stack_push(UInt16, seen_u16)\n    seen_u16 = 7\n"
     "    seen_u16 = stack_pull(UInt16) + 1", 0, 0x1234, 0, 0x1235),
    ("stack_push(UInt8, seen_u8)\n    seen_u8 = 9\n"
     "    seen_u8 = stack_pull(UInt8)", 0xAB, 0, 0xAB, 0),
    # The last pushed is pulled first.
    ("stack_push(UInt16, 0x1111)\n    stack_push(UInt16, 0x2222)\n"
     "    seen_u16 = stack_pull(UInt16)\n"
     "    seen_u8 = UInt8(stack_pull(UInt16) >> 8)", 0, 0, 0x11, 0x2222),
    # A long one is two words, the low one on top.
    ("stack_push(UInt32, 0x12345678)\n"
     "    seen_u16 = UInt16(stack_pull(UInt32) >> 16)", 0, 0, 0, 0x1234),
    ("stack_push(UInt32, 0x12345678)\n"
     "    seen_u16 = UInt16(stack_pull(UInt32))", 0, 0, 0, 0x5678),
    # A pull alone drops the top.
    ("stack_push(UInt16, 5)\n    stack_pull(UInt16)", 3, 4, 3, 4),
    # A local is read below what is pushed.
    ("n:UInt16 = 5\n    stack_push(UInt16, 9)\n    seen_u16 = n + 1\n"
     "    stack_pull(UInt16)", 0, 0, 0, 6),
    # A push and its pull are in one block, so may be a loop's.
    ("n:UInt8 = 0\n    while (n < 3):\n        stack_push(UInt16, seen_u16)\n"
     "        seen_u16 = seen_u16 + 1\n"
     "        seen_u16 = seen_u16 + stack_pull(UInt16)\n        n = n + 1",
     0, 1, 0, 0xF),
])
def test_a_push_and_pull_do_what_they_mean(
    source:str,
    byte:int,
    word:int,
    after_byte:int,
    after_word:int,
) -> None:
    """
    Checks on the trace that the stack gives back what was pushed, last in
    first out, wide or narrow, and the frame is read from where it is with
    something pushed.
    """
    _, _, got_byte, got_word = in_place_test.run(source, byte, word)

    assert ((got_byte, got_word) == (after_byte, after_word)), source


def test_a_push_is_a_pha_and_a_byte_is_pushed_in_byte_mode() -> None:
    """
    Checks the instructions: a word is pha and pla, and a byte is pushed and
    pulled with the accumulator a byte wide.
    """
    word:str = in_place_test.run(
        "stack_push(UInt16, seen_u16)\n    seen_u16 = stack_pull(UInt16)",
        0, 0,
    )[0]
    byte:str = in_place_test.run(
        "stack_push(UInt8, seen_u8)\n    seen_u8 = stack_pull(UInt8)",
        0, 0,
    )[0]

    assert (word.count("asm.pha()") == 2), word
    assert (word.count("asm.pla()") == 2), word
    assert ("asm.sep(imm8(0x20))\n    asm.pha()" in byte), byte


@pytest.mark.parametrize("source, message", [
    ("stack_push(UInt16, 1)", "pulls all that it pushes"),
    ("stack_pull(UInt16)", "pulls all that it pushes"),
    ("stack_push(UInt16, 1)\n    return\n    stack_pull(UInt16)",
     "return is after a push"),
    ("stack_push(UInt16, 1)\n    if (seen_u8 == 1):\n"
     "        seen_u16 = stack_pull(UInt16)", "pulls all that it pushes"),
])
def test_a_block_has_to_pull_all_it_pushes(
    source:str,
    message:str,
) -> None:
    """
    Checks that a push without its pull in the same block, a pull without a
    push, and a return with something pushed are refused, as they would lose
    the stack.
    """
    with pytest.raises(ValueError, match=message):
        in_place_test.run(source, 0, 0)


@pytest.mark.parametrize("source", [
    "stack_push(UInt8, 1, 2)",
    "stack_pull(UInt16, 1)",
    "x:UInt8 = stack_push(UInt8, 1)",
])
def test_a_push_and_pull_are_given_what_they_take(source:str) -> None:
    """
    Checks that they are refused the wrong number of arguments, and that a
    push is no value.
    """
    with pytest.raises((ValueError, LookupError, TypeError)):
        in_place_test.run(source, 0, 0)


W:str = raising.WORD_AT
B:str = raising.BYTE_AT

CASES:list[tuple[str, str, str]] = [
    ("word", "c220" + "af" + W + "48" + "a90700" + "8f" + W + "68" + "8f" + W +
     "6b", "stack_push(UInt16, seen_u16)\n    seen_u16 = 7\n"
     "    seen_u16 = stack_pull(UInt16)"),
    ("byte", "e220" + "af" + B + "48" + "a92a" + "8f" + B + "68" + "8f" + B +
     "6b", "stack_push(UInt8, seen_u8)\n    seen_u8 = 0x2a\n"
     "    seen_u8 = stack_pull(UInt8)"),
    ("dropped", "c220" + "a90500" + "48" + "68" + "6b",
     "stack_push(UInt16, 5)\n    stack_pull(UInt16)"),
    ("number", "c220" + "a93412" + "48" + "af" + W + "1a" + "8f" + W + "68" +
     "8f" + W + "6b", "stack_push(UInt16, 0x1234)\n    seen_u16 = seen_u16 + 1"
     "\n    seen_u16 = stack_pull(UInt16)"),
]
"""
Functions of pha and pla, and what they are written as.
"""


@pytest.mark.parametrize("name, code, text", CASES)
def test_pha_and_pla_are_raised_and_do_the_same(
    name:str,
    code:str,
    text:str,
) -> None:
    """
    Checks that a push and a pull of a variable or a number are written as
    the calls, and the raised function lowered again leaves the byte and
    the word as the instructions did.
    """
    function, was_raised = raising.raised(code)
    written:str = raising.text_of(function)

    assert (was_raised), written
    assert (text in written), written

    wanted:tuple[int, int] = raising.ran_code(
        bytes.fromhex(code), 0x6E, 0xF123,
    )
    machine:Any = lowering.lowered(written, "jsl")
    got:tuple[int, int] = raising.ran_code(
        lowering.built(machine), 0x6E, 0xF123,
    )

    assert (got == wanted), (name, written)


@pytest.mark.parametrize("code", [
    # A push never pulled.
    "c220" + "af" + W + "48" + "6b",
    # A pull before any push.
    "c220" + "68" + "8f" + W + "6b",
])
def test_a_function_that_does_not_pull_what_it_pushes_is_left_whole(
    code:str,
) -> None:
    """
    Checks that unbalanced pushes are not raised, as lowering would refuse
    them.
    """
    function, was_raised = raising.raised(code)

    assert (not was_raised), raising.text_of(function)


def test_the_6502_raises_pha_and_pla_as_a_byte() -> None:
    """
    Checks that the 6502's push and pull, which are always a byte, are
    raised too.
    """
    written, was = machines.raised(
        glorp.isa.mos6502.Reader(),
        machines.NES,
        "a510" + "48" + "a920" + "8510" + "68" + "8511" + "60",
        machines.NAMES,
        machines.BYTES,
    )

    assert was, written
    assert "stack_push(UInt8, first)" in written, written
    assert "second = stack_pull(UInt8)" in written, written


LIBRARY:str = (
    "from snes.entry import SnesEntry\n"
    "from snes.stack import Stack\n\n"
    "keep:UInt16 = 0\n"
    "small:UInt8 = 0\n"
    "wide:UInt32 = 0\n\n"
    "class Main(SnesEntry):\n"
    "    @static\n"
    "    def emulation_reset():\n"
    "        start_variables()\n"
    "        Stack.push_u16(keep)\n"
    "        Stack.push_u8(small)\n"
    "        Stack.push_u32(wide)\n"
    "        keep = 5\n"
    "        Stack.drop_u32()\n"
    "        Stack.pop_u8(small)\n"
    "        Stack.pop_u16(keep)\n"
)
"""
A program that keeps three values on the stack through the Stack class.
"""


def test_the_stack_class_lays_out_a_push_and_a_pull_where_it_is_called(
    tmp_path:pathlib.Path,
    monkeypatch:pytest.MonkeyPatch,
) -> None:
    """
    Checks that the library's `Stack` has no function of its own: each call is
    the push or the pull, so the image has a push of the word at its address,
    a byte push in byte mode, and the pulls back.
    """
    monkeypatch.setattr(main_test, "MAP", main_test.MAP.replace(
        "free:\n",
        "free:\n                -   {start: 0x7E2000, end: 0x7E3000, " +
        "ram: true, grade: certain, evidence: made empty}\n",
        1,
    ))
    image:bytes = main_test.built(tmp_path, LIBRARY)
    # lda long(keep), pha, then sta of it back from a pull
    pushed:bytes = bytes.fromhex("af00207e48")

    assert (pushed in image)
    # sep #$20, pha: the byte of `small` goes in byte mode.
    assert (bytes.fromhex("e22048") in image)
    assert (bytes.fromhex("68" + "8f00207e") in image)


def test_inline_is_read_on_a_method_with_a_self() -> None:
    """
    Checks that a method with a self may be @inline, and a second @inline is
    still refused.
    """
    tree:glorp.lexparse.AST = glorp.lexparse.Parser().parse(
        glorp.lexparse.Lexer().tokenize(
            "class Voice:\n    n:UInt8\n\n    @inline\n"
            "    def set(self):\n        pass\n",
        ),
        namespace="main",
        main_isa="w65816",
    )

    assert (tree.structs[0].methods[0].inline)

    with pytest.raises(ValueError, match="or is there twice"):
        glorp.lexparse.Parser().parse(
            glorp.lexparse.Lexer().tokenize(
                "class Voice:\n    n:UInt8\n\n    @inline\n    @inline\n"
                "    def set(self):\n        pass\n",
            ),
            namespace="main",
            main_isa="w65816",
        )


def test_mips_has_no_stack_to_push_on() -> None:
    """
    Checks that a push on MIPS I is refused with the reason, not as a store.
    """
    with pytest.raises(ValueError, match="no stack to push on"):
        mips_lowering.lowered(
            "def tried():\n    stack_push(UInt32, 1)\n",
        )
