"""
Tests of the model of the SM83 itself (tests/glorp/sm83_model.py), against
results the processor's manuals give, so that what it is trusted to judge is
itself judged.
"""

import pytest

from . import sm83_model as model


def made(registers:dict[str, int], flags:str="") -> model.State:
    """
    Make a state of given registers, the rest zero, and flags named by letter.

    Args:
        registers: the registers that are not zero
        flags: the flags that are set, as letters from znhc

    Returns:
        the state
    """
    values:dict[str, int] = {
        name: 0 for name in (*model.REGISTERS, "sp")
    }
    values.update(registers)
    ret:model.State = model.State(
        values,
        {name: int(name in flags) for name in model.FLAGS},
        0,
    )

    return ret


def flags_of(result:model.Result) -> str:
    """
    Say which flags a result has set.

    Args:
        result: the run

    Returns:
        their letters, in the order znhc
    """
    ret:str = "".join(
        name for name in model.FLAGS if (result.state.flags[name])
    )

    return ret


@pytest.mark.parametrize(("code", "registers", "flags", "a", "after"), [
    # add a,b: 0x3A + 0xC6 is 0x100: zero, half carry and carry.
    ("80", {"a": 0x3A, "b": 0xC6}, "", 0x00, "zhc"),
    # adc a,b with a carry in: 0x0F + 0x00 + 1 is a half carry only.
    ("88", {"a": 0x0F, "b": 0x00}, "c", 0x10, "h"),
    # sub b: 0x3E - 0x3E is zero and sets n; no borrow.
    ("90", {"a": 0x3E, "b": 0x3E}, "", 0x00, "zn"),
    # sub b: 0x3E - 0x40 borrows from the top, not from bit 4.
    ("90", {"a": 0x3E, "b": 0x40}, "", 0xFE, "nc"),
    # sbc a,b: 0x10 - 0x00 - 1 borrows from bit 4.
    ("98", {"a": 0x10, "b": 0x00}, "c", 0x0F, "nh"),
    # cp b leaves a alone.
    ("b8", {"a": 0x3C, "b": 0x2F}, "", 0x3C, "nh"),
    # and sets h; xor a is zero.
    ("a0", {"a": 0xF0, "b": 0x0F}, "", 0x00, "zh"),
    ("af", {"a": 0x77}, "hc", 0x00, "z"),
    # daa after 0x45 + 0x38 = 0x7D: 0x83.
    ("27", {"a": 0x7D}, "", 0x83, ""),
    # daa after 0x99 + 0x01 = 0x9A with no carry: 0x00 and carry.
    ("27", {"a": 0x9A}, "", 0x00, "zc"),
    # daa after a subtract: 0x83 - 0x38 = 0x4B, the half borrow, gives 0x45.
    ("27", {"a": 0x4B}, "nh", 0x45, "n"),
    # rlca: 0x85 goes to 0x0B with the carry from the top.
    ("07", {"a": 0x85}, "", 0x0B, "c"),
    # rra with a carry in: 0x01 gives 0x80 and carry out.
    ("1f", {"a": 0x01}, "c", 0x80, "c"),
    # cpl sets n and h.
    ("2f", {"a": 0x35}, "", 0xCA, "nh"),
    # cb swap a.
    ("cb37", {"a": 0xF1}, "zc", 0x1F, ""),
    # cb sra b keeps the top bit; here it is a, 0x8A to 0xC5, carry 0.
    ("cb2f", {"a": 0x8A}, "", 0xC5, ""),
    # cb bit 7, a: bit set, so z is clear; h is set.
    ("cb7f", {"a": 0x80}, "", 0x80, "h"),
    # cb bit 0, a: clear, so z.
    ("cb47", {"a": 0x80}, "c", 0x80, "zhc"),
    # inc a at 0xFF: zero, half carry, the carry is kept.
    ("3c", {"a": 0xFF}, "c", 0x00, "zhc"),
    # dec a at 0x00: n, h, and the carry is kept.
    ("3d", {"a": 0x00}, "", 0xFF, "nh"),
])
def test_the_accumulator_is_as_the_manuals_say(
    code:str,
    registers:dict[str, int],
    flags:str,
    a:int,
    after:str,
) -> None:
    """
    Arithmetic, rotates, daa and CB bit operations on the accumulator give
    the result and flags the manuals' worked examples give.

    Args:
        code: the instruction's bytes, in hex
        registers: the registers before
        flags: the flags before
        a: the accumulator after
        after: the flags after
    """
    result:model.Result = model.run(
        made(registers, flags),
        bytes.fromhex(code),
    )

    assert result.state.registers["a"] == a
    assert flags_of(result) == "".join(
        name for name in model.FLAGS if (name in after)
    )

def test_add_hl_has_its_carries_from_bits_11_and_15() -> None:
    """
    add hl,bc carries from bit 11 into the half carry, and from bit 15, and
    leaves the zero flag.
    """
    state:model.State = made({"h": 0x0F, "l": 0xFF, "b": 0x00, "c": 0x01}, "z")
    result:model.Result = model.run(state, bytes((0x09,)))

    assert result.state.registers["h"] == 0x10
    assert result.state.registers["l"] == 0x00
    assert flags_of(result) == "zh"

    state = made({"h": 0xFF, "l": 0xFF, "b": 0x00, "c": 0x01})
    result = model.run(state, bytes((0x09,)))

    assert (result.state.registers["h"], result.state.registers["l"]) == (0, 0)
    assert flags_of(result) == "hc"

def test_sp_offsets_take_their_flags_from_the_low_byte() -> None:
    """
    add sp,e8 and ld hl,sp+e8 set h and c from the low byte of sp and the
    unsigned operand, whatever the sign, and clear z and n.
    """
    state:model.State = made({"sp": 0x00FF})
    result:model.Result = model.run(state, bytes((0xE8, 0x01)))

    assert result.state.registers["sp"] == 0x0100
    assert flags_of(result) == "hc"

    state = made({"sp": 0xFFF8})
    result = model.run(state, bytes((0xF8, 0xFE)))

    assert result.state.registers["sp"] == 0xFFF8
    assert (result.state.registers["h"], result.state.registers["l"]) == (
        0xFF, 0xF6,
    )
    assert flags_of(result) == "hc"

def test_push_pop_and_the_hl_steps() -> None:
    """
    push and pop move sp by two and round trip, pop af clears the low
    nibble of f, and ld (hl+),a steps hl.
    """
    state:model.State = made({"sp": 0x8000, "b": 0x12, "c": 0xFF})
    pushed:model.Result = model.run(state, bytes((0xC5,)))

    assert pushed.state.registers["sp"] == 0x7FFE
    assert pushed.sp_change == -2

    popped:model.Result = model.run(pushed.state, bytes((0xF1,)))

    assert popped.state.registers["sp"] == 0x8000
    assert popped.state.registers["a"] == 0x12
    assert flags_of(popped) == "znhc"

    stepped:model.Result = model.run(
        made({"a": 7, "h": 0x80, "l": 0xFF}),
        bytes((0x22,)),
    )

    assert stepped.state.memory[0x80FF] == 7
    assert (stepped.state.registers["h"], stepped.state.registers["l"]) == (
        0x81, 0x00,
    )
