"""
Tests of the operation of a register on the 6502, the Game Boy, the SPC700
and MIPS I: each processor's add, subtract, logic and shift written as the
sum it is, and laid out as the same bytes.

Every function here is made up.
"""

import struct
from typing import Any

import pytest

from .. import context
from . import (
    branch_test,
    goto_test,
)

glorp = context.glorp


def words(*held:int) -> str:
    """
    Write MIPS words as their bytes.

    Args:
        held: the words

    Returns:
        the bytes, in hex
    """
    ret:str = b"".join(struct.pack("<I", word) for word in held).hex()

    return ret


def round_trip(
    code:str,
    isa:Any,
    start:Any,
    name:str,
    expected:list[str],
    lays:bool=True,
) -> str:
    """
    Decode a made-up function, check what it says, and lay it out again,
    where the processor can be laid out and is not only read.

    Args:
        code: its bytes, in hex
        isa: its processor
        start: where it goes
        name: the processor's name in source
        expected: what its text has to hold
        lays: whether the processor writes bytes as well as reads them

    Returns:
        the text
    """
    written:str = goto_test.decoded_text(bytes.fromhex(code), isa, start)

    for text in expected:
        assert (text in written), written

    if (lays):
        assert (goto_test.laid(
            goto_test.parsed(written, name),
            isa,
            start,
        ) == bytes.fromhex(code)), written
    else:
        # It still reads back, as the text of a function that is read.
        goto_test.parsed(written, name)
        assert ("asm.adc" not in written), written
        assert ("asm.add(" not in written), written

    return written


@pytest.mark.parametrize("code, expected", [
    ("186905", ["reg.a = reg.a + 5"]),
    ("38e905", ["reg.a = reg.a - 5"]),
    ("2905" + "0905" + "4905", ["& 5", "| 5", "^ 5"]),
    ("0a4a", ["reg.a = reg.a << 1", "reg.a = reg.a >> 1"]),
    ("186d0012", ["reg.a = reg.a + absolute(0x1200)"]),
])
def test_the_6502_raises_an_operation(
    code:str,
    expected:list[str],
) -> None:
    """
    Checks the 6502's accumulator: the same instructions as the 65816's,
    with one width. It is read and not written, so it is raised only.
    """
    round_trip(
        code,
        glorp.isa.mos6502.Reader(),
        branch_test.NES_START,
        "mos6502",
        expected,
        lays=False,
    )


@pytest.mark.parametrize("code, expected", [
    ("c605", ["reg.a = reg.a + 5"]),
    ("d605", ["reg.a = reg.a - 5"]),
    ("e605" + "f605" + "ee05", ["& 5", "| 5", "^ 5"]),
    ("80" + "90" + "a0" + "b0" + "a8", [
        "reg.a = reg.a + reg.b",
        "reg.a = reg.a - reg.b",
        "reg.a = reg.a & reg.b",
        "reg.a = reg.a | reg.b",
        "reg.a = reg.a ^ reg.b",
    ]),
    ("cb27" + "cb3f", ["reg.a = reg.a << 1", "reg.a = reg.a >> 1"]),
])
def test_the_game_boy_raises_an_operation(
    code:str,
    expected:list[str],
) -> None:
    """
    Checks the Game Boy's accumulator, which needs no carry set for an add
    or a subtract, and works with a register as well as a number. It is read
    and not written, so it is raised only.
    """
    round_trip(
        code,
        glorp.isa.sm83.Reader(),
        branch_test.GB_START,
        "sm83",
        expected,
        lays=False,
    )


@pytest.mark.parametrize("code, expected", [
    ("608805", ["reg.a = reg.a + 5"]),
    ("80a805", ["reg.a = reg.a - 5"]),
    ("2805" + "0805" + "4805", ["& 5", "| 5", "^ 5"]),
    ("1c5c", ["reg.a = reg.a << 1", "reg.a = reg.a >> 1"]),
    ("608410", ["reg.a = reg.a + direct(0x10)"]),
])
def test_the_spc700_raises_and_lowers_an_operation(
    code:str,
    expected:list[str],
) -> None:
    """
    Checks the sound processor's accumulator, with the carry cleared or set
    by the instruction before.
    """
    round_trip(
        code,
        glorp.isa.spc700.InstructionSet(),
        goto_test.APU_START,
        "spc700",
        expected,
    )


@pytest.mark.parametrize("code, expected", [
    (words(0x012A4021), ["reg.t0 = reg.t1 + reg.t2"]),
    (words(0x012A4023), ["reg.t0 = reg.t1 - reg.t2"]),
    (words(0x25280005), ["reg.t0 = reg.t1 + 5"]),
    (words(0x2528FFFB), ["reg.t0 = reg.t1 - 5"]),
    (words(0x01284024, 0x01284025, 0x01284026), [
        "reg.t0 = reg.t1 & reg.t0",
        "reg.t0 = reg.t1 | reg.t0",
        "reg.t0 = reg.t1 ^ reg.t0",
    ]),
    (words(0x31280FFF, 0x35280F00, 0x39280001), [
        "reg.t1 & 0xfff",
        "reg.t1 | 0xf00",
        "reg.t1 ^ 1",
    ]),
    (words(0x00094080, 0x00094082), [
        "reg.t0 = reg.t1 << 2",
        "reg.t0 = reg.t1 >> 2",
    ]),
])
def test_mips_raises_and_lowers_an_operation_of_three_registers(
    code:str,
    expected:list[str],
) -> None:
    """
    Checks MIPS I, where the register set is not the one worked on, and a
    number is the immediate that fits it.
    """
    round_trip(
        code,
        glorp.isa.mips_i.InstructionSet(),
        goto_test.PSX_START,
        "mips_i",
        expected,
    )


def test_mips_leaves_the_nop_and_what_has_no_sum_as_instructions() -> None:
    """
    Checks that a write to `zero` is no work, and that a shift that fills
    with the sign, which the operators do not mean, stays an instruction.
    """
    written:str = goto_test.decoded_text(
        bytes.fromhex(words(0x00000000, 0x00094083)),
        glorp.isa.mips_i.InstructionSet(),
        goto_test.PSX_START,
    )

    assert ("asm.sll(reg.zero, reg.zero, 0)" in written), written
    assert ("asm.sra(" in written), written
    assert ("reg.t0 =" not in written), written


def test_mips_refuses_a_number_that_does_not_fit_the_instruction() -> None:
    """
    Checks that a number beyond the immediate is an error and not a wrong
    instruction, and that a number is not worked with an operand of a mode.
    """
    isa:Any = glorp.isa.mips_i.InstructionSet()

    for line in (
        "reg.t0 = reg.t1 + 40000",
        "reg.t0 = reg.t1 & 70000",
        "reg.t0 = reg.t1 << 32",
        "reg.t0 = reg.t1 + absolute(1)",
    ):
        function:Any = goto_test.parsed(goto_test.body([line]), "mips_i")

        with pytest.raises(ValueError):
            goto_test.laid(function, isa, goto_test.PSX_START)
