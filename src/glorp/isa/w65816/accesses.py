"""
What memory a 65816 instruction says it reaches, as far as its bytes and
its state say.

It knows nothing of what a register or the direct page holds unless the
state says, and it never guesses: what it cannot place is said to be so.
"""

from typing import (
    Any,
    NamedTuple,
)

from glorp.address import Address
from glorp.isa.w65816.definitions import (
    Definition,
    Takes,
)

DIRECT:str = "direct"
"""
The instruction names the address outright.
"""

MOVE:str = "move"
"""
A block move, which names banks.
"""

INDIRECT:str = "indirect"
"""
The address is in memory or a register, and cannot be judged.
"""

UNBANKED:str = "unbanked"
"""
The address is named, but the bank or page it is in is not known.
"""

BANK_BYTES:int = 0x10000
"""
How many addresses one bank has.
"""


class Access(NamedTuple):
    """
    What one instruction reaches.

    Attributes:
        kind: direct, move, indirect or unbanked
        target: the address, for direct and unbanked (without its bank)
        banks: the banks a block move names, else empty
    """

    kind:str
    target:int|None
    banks:tuple[int, ...]


def access_of(
    definition:Definition,
    address:Address,
    operand:bytes,
    state:Any,
) -> Access|None:
    """
    Say what one instruction reaches.

    Args:
        definition: what it is
        address: where it is
        operand: its operand's bytes
        state: what is known there: db and dp, or None for each

    Returns:
        what it reaches, or None when it names no memory
    """
    ret:Access|None = None
    number:int = int.from_bytes(operand, "little")
    kind:str = definition.kind or ""

    match definition.takes:
        case Takes.LONG:
            ret = Access(DIRECT, number, ())
        case Takes.PROGRAM:
            ret = Access(
                DIRECT,
                (address.offset & 0xFF0000) | (number & 0xFFFF),
                (),
            )
        case Takes.BANK_ZERO:
            ret = Access(DIRECT, number & 0xFFFF, ())
        case Takes.ABSOLUTE:
            ret = _in_bank(getattr(state, "db", None), number, BANK_BYTES)
        case Takes.DIRECT:
            if ("indirect" in kind):
                ret = Access(INDIRECT, None, ())
            else:
                ret = _in_page(getattr(state, "dp", None), number)
        case Takes.STACK:
            if ("indirect" in kind):
                ret = Access(INDIRECT, None, ())
        case Takes.BANKS:
            ret = Access(MOVE, None, (operand[0], operand[1]))
        case _:
            # Values, branches and nothing name no memory.
            ret = None

    return ret

def _in_bank(bank:int|None, number:int, size:int) -> Access:
    """
    Place a 16 bit address in the data bank, if that is known.

    Args:
        bank: the data bank, or None
        number: the address
        size: how many addresses a bank has

    Returns:
        what it reaches
    """
    ret:Access = Access(UNBANKED, number & (size - 1), ())

    if (bank is not None):
        ret = Access(DIRECT, (bank << 16) | (number & (size - 1)), ())

    return ret

def _in_page(page:int|None, number:int) -> Access:
    """
    Place a direct page address, if the page is known.

    Args:
        page: where the direct page is, or None
        number: the operand

    Returns:
        what it reaches
    """
    ret:Access = Access(UNBANKED, number & 0xFF, ())

    if (page is not None):
        ret = Access(DIRECT, (page + (number & 0xFF)) & 0xFFFF, ())

    return ret
