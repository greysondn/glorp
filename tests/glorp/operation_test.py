"""
Tests of the operation of a register, `reg.a = reg.a + 5`: the
processor's add, subtract, and, or and exclusive or written as the sum they
are. Layout gives the instructions and the decoder writes one back wherever
layout would give those same instructions.

Every function here is made up.
"""

from typing import Any

import pytest

from .. import context
from . import goto_test

glorp = context.glorp

NES_START:Any = glorp.address.Address("nes", None, 0x8000)
"""
Where a 6502 body goes.
"""

SMALL_A:str = "e230"
"""
The 65816's `sep #$30`, which makes a and the index registers one byte.
"""


@pytest.mark.parametrize("code, text", [
    ("1869" + "05", "reg.a = reg.a + 5"),
    ("38e9" + "01", "reg.a = reg.a - 1"),
    ("290f", "reg.a = reg.a & 0xf"),
    ("09f0", "reg.a = reg.a | 0xf0"),
    ("49ff", "reg.a = reg.a ^ 0xff"),
    ("186d3412", "reg.a = reg.a + "),
    ("38ed3412", "reg.a = reg.a - "),
])
def test_the_65816_lifts_an_operation_and_lays_it_out_again(
    code:str,
    text:str,
) -> None:
    """
    Checks that the add, subtract and logic of the accumulator are one
    statement each, and lay out as the same bytes.
    """
    isa:Any = goto_test.snes_isa()
    start:Any = goto_test.SNES_START
    full:str = SMALL_A + code
    written:str = goto_test.decoded_text(bytes.fromhex(full), isa, start)

    assert (text in written), written
    assert ("asm.adc" not in written), written
    assert ("asm.sbc" not in written), written
    assert (goto_test.laid(
        goto_test.parsed(written, "w65816"),
        isa,
        start,
    ) == bytes.fromhex(full)), written


def test_an_add_is_only_one_after_the_carry_is_cleared() -> None:
    """
    Checks that an add on its own, or one after a set carry, stays as the
    instruction, for it would take in what was left in the carry.
    """
    isa:Any = goto_test.snes_isa()
    start:Any = goto_test.SNES_START
    lone:str = goto_test.decoded_text(
        bytes.fromhex(SMALL_A + "6905"),
        isa,
        start,
    )
    wrong:str = goto_test.decoded_text(
        bytes.fromhex(SMALL_A + "386905"),
        isa,
        start,
    )

    assert ("asm.adc(" in lone), lone
    assert ("reg.a" not in lone), lone
    assert ("asm.adc(" in wrong), wrong
    assert ("reg.a" not in wrong), wrong


def test_the_branch_after_an_operation_still_reads_its_flags() -> None:
    """
    Checks that a branch on the carry after an add stays a branch, and the
    whole lays out as the same bytes.
    """
    isa:Any = goto_test.snes_isa()
    start:Any = goto_test.SNES_START
    code:bytes = bytes.fromhex(SMALL_A + "186905b0fb")
    written:str = goto_test.decoded_text(code, isa, start)

    assert ("reg.a = reg.a + 5" in written), written
    assert ("flags.carry" in written), written
    assert (goto_test.laid(
        goto_test.parsed(written, "w65816"),
        isa,
        start,
    ) == code), written


def test_a_label_between_the_carry_and_the_add_keeps_them_apart() -> None:
    """
    Checks that where something jumps between a carry cleared and the add,
    the add is not one, as it may be reached with the carry set.
    """
    isa:Any = goto_test.snes_isa()
    start:Any = goto_test.SNES_START
    split:str = goto_test.decoded_text(
        bytes.fromhex(SMALL_A + "d001" + "18" + "6905"),
        isa,
        start,
    )

    assert ("asm.adc(" in split), split


def test_the_width_of_a_number_is_chosen_by_the_state() -> None:
    """
    Checks that the same text lays out one byte wide where a is a byte, and
    two where it is a word, and that it is refused where it is not known.
    """
    isa:Any = goto_test.snes_isa()
    start:Any = goto_test.SNES_START
    text:str = "reg.a = reg.a + 0x1234"
    byte:Any = goto_test.parsed(
        goto_test.body(["asm.sep(imm8(0x20))", "reg.a = reg.a + 5"]),
        "w65816",
    )
    word:Any = goto_test.parsed(
        goto_test.body(["asm.rep(imm8(0x20))", text]),
        "w65816",
    )
    unknown:Any = goto_test.parsed(goto_test.body([text]), "w65816")

    assert (goto_test.laid(byte, isa, start) == bytes.fromhex("e2201869" + "05"))
    assert (goto_test.laid(word, isa, start) == bytes.fromhex("c2201869" + "3412"))

    with pytest.raises(ValueError, match="not known"):
        goto_test.laid(unknown, isa, start)


def test_a_word_wide_operation_lifts_and_lays_out_again() -> None:
    """
    Checks that an add of a word is the number with no width, which the
    state gives back.
    """
    isa:Any = goto_test.snes_isa()
    start:Any = goto_test.SNES_START
    code:bytes = bytes.fromhex("c220186d3412")
    written:str = goto_test.decoded_text(code, isa, start)

    assert ("reg.a = reg.a + absolute(0x1234)" in written), written
    assert (goto_test.laid(
        goto_test.parsed(written, "w65816"),
        isa,
        start,
    ) == code), written

    code = bytes.fromhex("c2201869" + "3412")
    written = goto_test.decoded_text(code, isa, start)

    assert ("reg.a = reg.a + 0x1234" in written), written
    assert (goto_test.laid(
        goto_test.parsed(written, "w65816"),
        isa,
        start,
    ) == code), written


def test_the_6502_lifts_an_operation_too() -> None:
    """
    Checks that the 6502, which has the same accumulator operations, reads
    them the same.
    """
    isa:Any = glorp.isa.mos6502.Reader()
    written:str = goto_test.decoded_text(
        bytes.fromhex("186905"),
        isa,
        NES_START,
    )

    assert ("reg.a = reg.a + 5" in written), written


def test_an_operation_is_written_with_the_register_on_both_sides() -> None:
    """
    Checks that the sum is read only as the register worked with an operand,
    and that anything else is refused with what it should have been.
    """
    for line in (
        "reg.a = 1",
        "reg.a = reg.a * 1",
    ):
        with pytest.raises((TypeError, ValueError)):
            goto_test.parsed(goto_test.body([line]), "w65816")

    # It reads, as a processor with three registers has it, and the 65816
    # refuses it where it is laid out.
    other:Any = goto_test.parsed(
        goto_test.body(["reg.a = reg.x + 1"]),
        "w65816",
    )

    with pytest.raises(ValueError, match="works a"):
        goto_test.laid(
            other,
            goto_test.snes_isa(),
            goto_test.SNES_START,
        )


def test_a_shift_is_by_one_where_the_processor_shifts_by_one() -> None:
    """
    Checks that `asl a` and `lsr a` are a shift of a by a number, and that
    the processor is refused a number of more than one.
    """
    isa:Any = goto_test.snes_isa()
    start:Any = goto_test.SNES_START
    written:str = goto_test.decoded_text(bytes.fromhex("0a4a"), isa, start)

    assert ("reg.a = reg.a << 1" in written), written
    assert ("reg.a = reg.a >> 1" in written), written
    assert (goto_test.laid(
        goto_test.parsed(written, "w65816"),
        isa,
        start,
    ) == bytes.fromhex("0a4a")), written

    with pytest.raises(ValueError, match="one at a time"):
        goto_test.laid(
            goto_test.parsed(
                goto_test.body(["reg.a = reg.a << 3"]),
                "w65816",
            ),
            isa,
            start,
        )
