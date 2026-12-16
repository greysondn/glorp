"""
Tests of moving one 65816 instruction: each kind of operand, named again
for a new place, and refused where the new place cannot reach.

A body from 0x808100 to 0x808200 moves 0x100 on in its bank; to 0x818100
it moves into the next bank. Every number is invented.
"""

from typing import Any

import pytest

from ... import context

glorp = context.glorp

# Nothing else brings it in.
import glorp.isa.w65816.relocate  # noqa: E402

BODY:tuple[int, int] = (0x808100, 0x808140)
"""
What moves: its first place, and one past its last.
"""


def shifted(to:int) -> Any:
    """
    Make the map of places for the body moved to a place.

    Args:
        to: where its first byte goes

    Returns:
        where each place went, or None
    """
    def moved(number:int) -> int|None:
        """
        Say where a place went.

        Args:
            number: the place

        Returns:
            its new place, or None outside the body
        """
        ret:int|None = None

        if ((number >= BODY[0]) and (number < BODY[1])):
            ret = number - BODY[0] + to

        return ret

    return moved

def relocated(
    mnemonic:str,
    kind:str|None,
    operand:bytes,
    old:int,
    to:int,
    state:dict[str, int]|None=None,
) -> Any:
    """
    Move one instruction of the body.

    Args:
        mnemonic: its mnemonic
        kind: its operand's kind
        operand: its operand's bytes
        old: where it is
        to: where the body's first byte goes
        state: the facts where it is

    Returns:
        what relocate gives
    """
    platform:Any = glorp.snes.platform.Platform()
    isa:Any = platform.instruction_set
    ret:Any = glorp.isa.w65816.relocate.relocated(
        isa.registry.named(mnemonic, kind),
        operand,
        old,
        old - BODY[0] + to,
        isa.initial_state(state),
        shifted(to),
        platform.place,
    )

    return ret

@pytest.mark.parametrize("mnemonic, kind, operand, old, to, wanted", [
    # A branch inside keeps its distance, one out is aimed again.
    ("bra", "relative", b"\x10", 0x808100, 0x808200, b"\x10"),
    ("bra", "relative", b"\x08", 0x808130, 0x808200, b"\x08"),
    ("beq", "relative", b"\x20", 0x808130, 0x808180, b"\xa0"),
    ("brl", "relative", b"\x00\x01", 0x808130, 0x808400, b"\x00\xfe"),
    # A call in the bank, to inside and to outside.
    ("jsr", "absolute", b"\x20\x81", 0x808100, 0x808200, b"\x20\x82"),
    ("jsr", "absolute", b"\x00\x90", 0x808100, 0x808200, b"\x00\x90"),
    # A long address, inside and outside.
    ("jsl", "long", b"\x10\x81\x80", 0x808100, 0x818100, b"\x10\x81\x81"),
    ("lda", "long", b"\x00\x90\x80", 0x808100, 0x818100, b"\x00\x90\x80"),
    ("jml", "long", b"\x3f\x81\x80", 0x808100, 0x808200, b"\x3f\x82\x80"),
])
def test_each_operand_names_where_it_went(
    mnemonic:str,
    kind:str,
    operand:bytes,
    old:int,
    to:int,
    wanted:bytes,
) -> None:
    """
    What an operand names inside the body is named where it went, and
    what it names outside is named where it was.

    Args:
        mnemonic: the instruction
        kind: its operand's kind
        operand: its bytes where it was
        old: where it was
        to: where the body goes
        wanted: its bytes where it goes
    """
    assert relocated(mnemonic, kind, operand, old, to).operand == wanted

def test_a_read_in_a_known_data_bank_follows() -> None:
    """
    A read of the body's own bytes through a data bank that is known is
    named where they went, in that bank.
    """
    found:Any = relocated(
        "lda",
        "absolute",
        b"\x30\x81",
        0x808100,
        0x808200,
        {"m": 1, "db": 0x80},
    )

    assert found.operand == b"\x30\x82"
    assert found.candidates == []

def test_a_read_in_an_unknown_data_bank_is_a_candidate() -> None:
    """
    Where the data bank is not known, a read that may be of the body is
    left as it is and said to be a candidate.
    """
    found:Any = relocated(
        "lda",
        "absolute",
        b"\x30\x81",
        0x808100,
        0x808200,
        {"m": 1},
    )

    assert found.operand == b"\x30\x81"
    assert found.candidates == [0x808130]

def test_an_immediate_that_may_name_it_is_a_candidate() -> None:
    """
    A word that is an address in the body may be one.
    """
    found:Any = relocated(
        "lda",
        "imm",
        b"\x05\x81",
        0x808100,
        0x808200,
        {"m": 0},
    )

    assert found.candidates == [0x808105]

@pytest.mark.parametrize("mnemonic, kind, operand, old, to, says", [
    ("bra", "relative", b"\x7f", 0x808100, 0x808200, "cannot reach"),
    ("bra", "relative", b"\x7f", 0x808100, 0x818100, "not in the bank"),
    ("jsr", "absolute", b"\x00\x90", 0x808100, 0x818100, "not in the bank"),
    ("lda", "absolute", b"\x30\x81", 0x808100, 0x818100, "data bank"),
])
def test_what_cannot_be_reached_is_refused(
    mnemonic:str,
    kind:str,
    operand:bytes,
    old:int,
    to:int,
    says:str,
) -> None:
    """
    A branch too far or out of the bank, a call out of the bank, and a
    read that moves out of its data bank are refused.

    Args:
        mnemonic: the instruction
        kind: its operand's kind
        operand: its bytes where it was
        old: where it was
        to: where the body goes
        says: what the refusal says
    """
    with pytest.raises(ValueError, match=says):
        relocated(mnemonic, kind, operand, old, to, {"m": 1, "db": 0x80})
