"""
Tests that the 65816 code lowered uses what the registers are known to hold,
and of the tracker that says so.
"""

import types

import pytest

from ... import context
from . import w65816_lowering_test as lowering

glorp = context.glorp

# Nothing else of the tests names it by this module.
import glorp.isa.w65816.registers as registers  # noqa: E402
import glorp.isa.w65816.effects as effects  # noqa: E402
import glorp.isa.w65816.state as states  # noqa: E402


def _line(
    mnemonic:str,
    kind:str|None=None,
    number:int|None=None,
    m:int=0,
    x:int=0,
) -> types.SimpleNamespace:
    """
    Make what the tracker reads of an instruction.

    Args:
        mnemonic: the instruction
        kind: its operand's kind
        number: its number
        m: the accumulator's width flag
        x: the index registers' width flag

    Returns:
        the line
    """
    ret:types.SimpleNamespace = types.SimpleNamespace(
        mnemonic=mnemonic, kind=kind, number=number, m=m, x=x,
    )

    return ret


def _after(
    known:registers.Known,
    line:types.SimpleNamespace,
) -> registers.Known:
    """
    Follow one instruction.

    Args:
        known: what is known
        line: the instruction

    Returns:
        what is known after it
    """
    used:effects.Effects = effects.effects_of(
        line.mnemonic, line.kind, line.number,
        states.State(m=line.m, x=line.x),
    )
    ret:registers.Known = registers.after(known, line, used)

    return ret


def test_a_load_of_a_number_is_known_and_a_step_follows_it() -> None:
    """
    Checks that a load says what a register holds, a byte load leaves the
    byte above, and an increment and a transfer follow it.
    """
    known:registers.Known = _after(
        registers.NOTHING, _line("lda", "imm", 0x1234),
    )

    assert registers.value_of(known, "a", True) == 0x1234

    known = _after(known, _line("inc", "a"))
    assert registers.value_of(known, "a", True) == 0x1235

    known = _after(known, _line("lda", "imm", 0x07, m=1))
    assert registers.value_of(known, "a", True) == 0x1207

    known = _after(known, _line("tax"))
    assert registers.value_of(known, "x", True) == 0x1207

    known = _after(known, _line("clc"))
    assert known.carry == 0


def test_a_label_a_call_and_an_unread_write_forget() -> None:
    """
    Checks that what a call or an instruction that writes a register
    leaves is not known.
    """
    known:registers.Known = _after(
        registers.NOTHING, _line("lda", "imm", 5),
    )

    assert registers.value_of(_after(known, _line("jsr")), "a", True) is None
    assert registers.value_of(
        _after(known, _line("adc", "stack", 3)), "a", True,
    ) is None
    assert _after(_after(known, _line("sec")), _line("adc", "imm", 1)
                  ).carry is None


def test_a_register_that_holds_a_number_is_a_transfer_of_it() -> None:
    """
    Checks that a load of a number that X holds is a transfer, and one that
    no register holds is not.
    """
    known:registers.Known = _after(
        registers.NOTHING, _line("ldx", "imm", 9),
    )

    assert registers.transfer_for(known, _line("lda", "imm", 9)) == "txa"
    assert registers.transfer_for(known, _line("lda", "imm", 8)) is None
    assert registers.transfer_for(known, _line("ldy", "imm", 9)) is None


@pytest.mark.parametrize("seen", ["seen_u8", "seen_u16"])
def test_a_second_load_of_the_same_number_is_left_out(seen:str) -> None:
    """
    Checks that a number loaded twice in a run is loaded once.
    """
    shown:str = lowering.printed(lowering.lowered(
        f"def tried():\n    {seen} = 3\n    {seen} = 3\n",
    ))

    assert shown.count("asm.lda(") == 1
    assert shown.count("asm.sta(") == 2


def test_a_store_of_zero_is_a_store_of_zero_where_there_is_one() -> None:
    """
    Checks that where the variable is reached by an absolute address, a
    store of 0 is stz and no load of 0 is left, and where it takes a long
    address, which stz has not, it is still a load and a store.
    """
    source:str = "def tried():\n    seen_u8 = 0\n"
    near:str = lowering.printed(lowering.lowered(
        source, entered={"m": 0, "x": 0, "db": 0},
    ))
    far:str = lowering.printed(lowering.lowered(source))

    assert "asm.stz(absolute(" in near
    assert "asm.lda(imm8(0))" not in near
    assert "asm.stz(" not in far
    assert "asm.lda(imm8(0))" in far


SAMPLES:tuple[int, ...] = (
    0, 1, 2, 7, 0x80, 0xFF, 0x1234, 0x8001, 0xFFFF, 0x8001C3A5, 0xFFFFFFFF,
)
"""
Values to run through, wrapped to each type.
"""


def _meant(operator:str, value:int, number:int, type_:str) -> int:
    """
    Work out what the program means.

    Args:
        operator: *, / or %
        value: the value, as the type holds it
        number: the number written
        type_: the type

    Returns:
        the result as the type holds it
    """
    meant:int = value * number

    if (operator == "/"):
        meant = value // number
    elif (operator == "%"):
        meant = value % number

    ret:int = lowering.random_program.wrapped(meant, type_)

    return ret


@pytest.mark.parametrize("operator, number", [
    ("*", 2), ("*", 3), ("*", 5), ("*", 8), ("*", 10), ("*", 12), ("*", 40),
    ("*", 100), ("*", 255), ("*", 257), ("*", 0x1001),
    ("/", 1), ("/", 2), ("/", 4), ("/", 16), ("/", 3), ("/", 10),
    ("%", 1), ("%", 2), ("%", 8), ("%", 64), ("%", 10),
])
@pytest.mark.parametrize("type_", lowering.random_program.TYPES)
def test_arithmetic_by_a_number_means_what_it_says(
    type_:str,
    operator:str,
    number:int,
) -> None:
    """
    Checks, on the trace, that a product, a quotient or a remainder by a
    number, however it is written (shifts and adds, a shift, a mask or the
    loop), is what the language means, for every type and value tried.
    """
    if ((operator != "*") and (type_.startswith("Int"))):
        pytest.skip("signed division rounds toward zero, not as Python does")

    if (lowering.random_program.wrapped(number, type_) != number):
        pytest.skip("the number does not fit the type")

    code:bytes = lowering.built(lowering.lowered(
        f"def tried(given:{type_}) -> {type_}:\n" +
        f"    return given {operator} {number}\n"
    ))

    for sample in SAMPLES:
        value:int = lowering.random_program.wrapped(sample, type_)
        words:list[int] = lowering.words_of(value, type_) + [0, 0]
        trace, before = lowering.ran(code, words[:3], {}, 0, False, 1)

        lowering.check_kept(
            trace, before, _meant(operator, value, number, type_), type_,
        )


@pytest.mark.parametrize("source, small", [
    ("given * 8", True),
    ("given * 10", True),
    ("given / 4", True),
    ("given % 8", True),
    ("given * 255", False),
    ("given / 3", False),
])
def test_arithmetic_by_a_number_is_as_small_as_it_can_be(
    source:str,
    small:bool,
) -> None:
    """
    Checks that a number with few bits set, or a power of two for a quotient
    or a remainder, is not the loop that multiplies and divides.
    """
    shown:str = lowering.printed(lowering.lowered(
        f"def tried(given:UInt16) -> UInt16:\n    return {source}\n",
    ))

    assert ("multiply_" in shown or "divide_" in shown) != small
