"""
Tests that `&`, `|` and `^` each lower and raise, on every processor that
has them: written as portable statements they run as Python's operators do
on the traces, and a decoded function of each is raised to the same
statement.

Every function and number here is made up.
"""

from collections.abc import Callable
from typing import Any

import pytest

from ... import context
from . import (
    in_place_test,
    lowering_test as mips_lowering,
    raise_machines_test as machines,
    raise_mips_test as mips,
    raise_test as w65816,
)

glorp = context.glorp

OPERATORS:dict[str, Callable[[int, int], int]] = {
    "&": lambda left, right: left & right,
    "|": lambda left, right: left | right,
    "^": lambda left, right: left ^ right,
}
"""
Each operator, and what it does.
"""


@pytest.mark.parametrize("operator", OPERATORS)
@pytest.mark.parametrize("source, byte, word, field", [
    ("seen_u8 = seen_u8 {0} 0x5a", 0xC3, 0, "byte"),
    ("seen_u16 = seen_u16 {0} 0x0ff0", 0, 0xA5C3, "word"),
    ("seen_u16 = seen_u16 {0} seen_u16", 0, 0xA5C3, "twice"),
])
def test_the_65816_lowers_each_operator(
    operator:str,
    source:str,
    byte:int,
    word:int,
    field:str,
) -> None:
    work:Callable[[int, int], int] = OPERATORS[operator]
    _, _, got_byte, got_word = in_place_test.run(
        source.format(operator), byte, word,
    )

    if (field == "byte"):
        assert (got_byte, got_word) == (work(byte, 0x5A) & 0xFF, word)
    elif (field == "word"):
        assert (got_byte, got_word) == (byte, work(word, 0x0FF0))
    else:
        assert (got_byte, got_word) == (byte, work(word, word))


@pytest.mark.parametrize("operator", OPERATORS)
@pytest.mark.parametrize("source, held, place, bits", [
    ("seen_u32 = seen_u32 {0} 0x0ff0", (0, 0, 0x12345678), 2, 32),
    ("seen_u8 = seen_u8 {0} 0x5a", (0xC3, 0, 0), 0, 8),
    ("seen_u16 = seen_u16 {0} seen_u16", (0, 0xA5C3, 0), 1, 16),
])
def test_mips_lowers_each_operator(
    operator:str,
    source:str,
    held:tuple[int, int, int],
    place:int,
    bits:int,
) -> None:
    text:str = source.format(operator)
    machine:Any = mips_lowering.lowered(f"def tried():\n    {text}\n")
    got:tuple[int, int, int] = mips.after(
        mips_lowering.built(machine),
        held,
    )
    other:int = held[place] if ("seen_u16 " + operator + " seen" in text) \
        else (0x0FF0 if (bits == 32) else 0x5A)
    expected:list[int] = list(held)

    expected[place] = OPERATORS[operator](held[place], other) & (
        2**bits - 1
    )

    assert got == tuple(expected), text


@pytest.mark.parametrize("operator, opcode", [
    ("&", "29"), ("|", "09"), ("^", "49"),
])
def test_the_65816_raises_each_operator(operator:str, opcode:str) -> None:
    function, was = w65816.raised(
        "e220" + "af" + w65816.BYTE_AT + opcode + "0f" + "8f" +
        w65816.BYTE_AT + "6b",
    )

    assert was, w65816.text_of(function)
    assert f"seen_u8 = seen_u8 {operator} 0xf" in w65816.text_of(function)


@pytest.mark.parametrize("operator, opcode", [
    ("&", "29"), ("|", "09"), ("^", "49"),
])
def test_the_6502_raises_each_operator(operator:str, opcode:str) -> None:
    written, was = machines.raised(
        glorp.isa.mos6502.Reader(),
        machines.NES,
        "a510" + opcode + "0f" + "8511" + "60",
        machines.NAMES,
        machines.BYTES,
    )

    assert was, written
    assert f"second = first {operator} 0xf" in written


@pytest.mark.parametrize("operator, opcode", [
    ("&", "e6"), ("|", "f6"), ("^", "ee"),
])
def test_the_game_boy_raises_each_operator(
    operator:str,
    opcode:str,
) -> None:
    written, was = machines.raised(
        glorp.isa.sm83.Reader(),
        machines.GAME_BOY,
        "fa00c0" + opcode + "0f" + "ea01c0" + "c9",
        {0xC000: "main.first", 0xC001: "main.second"},
        machines.BYTES,
    )

    assert was, written
    assert f"second = first {operator} 0xf" in written


@pytest.mark.parametrize("operator, opcode", [
    ("&", "28"), ("|", "08"), ("^", "48"),
])
def test_the_spc700_raises_each_operator(
    operator:str,
    opcode:str,
) -> None:
    written, was = machines.raised(
        glorp.isa.spc700.InstructionSet(),
        machines.goto_test.APU_START,
        "e50003" + opcode + "0f" + "c50103" + "6f",
        {0x300: "main.first", 0x301: "main.second"},
        machines.BYTES,
    )

    assert was, written
    assert f"second = first {operator} 0xf" in written


@pytest.mark.parametrize("operator, immediate, register", [
    ("&", 0x3129000F, 0x01294824),
    ("|", 0x3529000F, 0x01294825),
    ("^", 0x3929000F, 0x01294826),
])
def test_mips_raises_each_operator(
    operator:str,
    immediate:int,
    register:int,
) -> None:
    for word, other in ((immediate, "0xf"), (register, "seen_u32")):
        written, was = mips.raised(mips.words(
            *mips.address_of(mips.U32),
            mips.WORD_LOAD,
            0,
            word,
            mips.WORD_STORE,
            *mips.END,
        ))

        assert was, written
        assert f"seen_u32 = seen_u32 {operator} {other}" in written
