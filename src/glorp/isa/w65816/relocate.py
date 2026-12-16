"""
Moving a 65816 instruction: its operand, written again for a new place.

An instruction keeps its opcode and its length, so a body moved whole has
every instruction and every byte of data the same distance on. What its
operand names is asked of a map from old places to new: a place that moved
is named where it went, and one that did not is named where it was. What
the new place cannot reach is refused, and an operand that only may be an
address in what moved (an immediate, or an address in a data bank nobody
said) is a candidate, for the caller to refuse or accept.
"""

from collections.abc import Callable
from typing import (
    Any,
    NamedTuple,
)

from glorp.isa.w65816.definitions import (
    Definition,
    Takes,
)

Moved = Callable[[int], int|None]
"""
Answers where a place went, or None where it did not move.
"""

Place = Callable[[int], int]
"""
Answers the one spelling of a number on the bus, in the image moved in.
"""

BANK_BITS:int = 16
"""
How far up the bank is in an address.
"""

IN_BANK:int = 0xFFFF
"""
The bits of an address inside its bank.
"""

BYTE_BITS:int = 8
"""
How many bits a byte has.
"""


class Relocated(NamedTuple):
    """
    An instruction's operand at its new place.

    Fields:
        operand: the operand's bytes, as long as before
        candidates: places in what moved that an operand only may name
    """

    operand:bytes
    candidates:list[int]


def relocated(
    definition:Definition,
    operand:bytes,
    old:int,
    new:int,
    state:Any,
    moved:Moved,
    place:Place,
) -> Relocated:
    """
    Write an instruction's operand again, for a new place.

    Args:
        definition: the instruction
        operand: its operand's bytes where it was
        old: where it was, on the bus
        new: where it goes
        state: what is known where it was, for the data bank
        moved: where each place that moved went
        place: gives a number's one spelling

    Returns:
        the operand, and what it only may name

    Raises:
        ValueError: when from the new place it cannot reach what it names
    """
    width:int = len(operand)
    number:int = int.from_bytes(operand, "little")
    ret:Relocated = Relocated(operand, [])

    match definition.takes:
        case Takes.RELATIVE:
            ret = Relocated(
                _relative(definition, number, width, old, new, moved, place),
                [],
            )
        case Takes.PROGRAM:
            target:int = place(_bank_of(old) | number)
            goes:int = _went(target, moved)

            if (place(_bank_of(new) | (goes & IN_BANK)) != goes):
                raise ValueError(
                    f"{definition.mnemonic} at {old:#x} goes to {goes:#x}, " +
                    f"which is not in the bank of {new:#x}"
                )

            ret = Relocated(_bytes(goes & IN_BANK, width), [])
        case Takes.LONG:
            ret = Relocated(_bytes(_went(place(number), moved), width), [])
        case Takes.ABSOLUTE:
            ret = _absolute(
                definition,
                number,
                width,
                old,
                state,
                moved,
                place,
            )
        case Takes.BANK_ZERO:
            if (moved(place(number)) is not None):
                raise ValueError(
                    f"{definition.mnemonic} at {old:#x} reads {number:#x} " +
                    "in bank zero, a mirror of what moves"
                )
        case Takes.VALUE:
            ret = Relocated(operand, _maybe(number, width, old, moved, place))
        case _:
            # Direct page, stack, banks and nothing name no code.
            pass

    return ret

def _relative(
    definition:Definition,
    number:int,
    width:int,
    old:int,
    new:int,
    moved:Moved,
    place:Place,
) -> bytes:
    """
    Write a branch, brl or per again.

    Args:
        definition: the instruction
        number: its operand, unsigned
        width: how many bytes the operand is
        old: where it was
        new: where it goes
        moved: where each place that moved went
        place: gives a number's one spelling

    Returns:
        the operand

    Raises:
        ValueError: when the target is in another bank or too far
    """
    bits:int = width * BYTE_BITS
    distance:int = number

    if (distance >= (1 << (bits - 1))):
        distance -= (1 << bits)

    after:int = old + 1 + width
    target:int = place(_bank_of(old) | ((after + distance) & IN_BANK))
    goes:int = _went(target, moved)
    reached:int = goes - (new + 1 + width)

    if (_bank_of(goes) != _bank_of(place(new))):
        raise ValueError(
            f"{definition.mnemonic} at {old:#x} goes to {goes:#x}, which is " +
            f"not in the bank of {new:#x}"
        )

    if ((reached < -(1 << (bits - 1))) or (reached >= (1 << (bits - 1)))):
        raise ValueError(
            f"{definition.mnemonic} at {old:#x} cannot reach {goes:#x} from " +
            f"{new:#x}: it is {reached} bytes away"
        )

    ret:bytes = _bytes(reached & ((1 << bits) - 1), width)

    return ret

def _absolute(
    definition:Definition,
    number:int,
    width:int,
    old:int,
    state:Any,
    moved:Moved,
    place:Place,
) -> Relocated:
    """
    Write an address in the data bank again, where the bank is known.

    Args:
        definition: the instruction
        number: its operand
        width: how many bytes it is
        old: where it was
        state: what is known there
        moved: where each place that moved went
        place: gives a number's one spelling

    Returns:
        the operand, and the place it only may name where the data bank is
        not known

    Raises:
        ValueError: when what it names moved out of the data bank
    """
    bank:int|None = getattr(state, "db", None)
    ret:Relocated = Relocated(_bytes(number, width), [])

    if (bank is None):
        ret = Relocated(ret.operand, _maybe(number, width, old, moved, place))
    else:
        target:int = place((bank << BANK_BITS) | number)
        goes:int|None = moved(target)

        if (goes is not None):
            if (place((bank << BANK_BITS) | (goes & IN_BANK)) != goes):
                raise ValueError(
                    f"{definition.mnemonic} at {old:#x} reads {target:#x}, " +
                    f"which moves to {goes:#x}, out of data bank {bank:#04x}"
                )

            ret = Relocated(_bytes(goes & IN_BANK, width), [])

    return ret

def _maybe(
    number:int,
    width:int,
    old:int,
    moved:Moved,
    place:Place,
) -> list[int]:
    """
    Say whether a number of two bytes may be an address in what moved.

    Args:
        number: the number
        width: how many bytes it is
        old: where the instruction was, whose bank it is read in
        moved: where each place that moved went
        place: gives a number's one spelling

    Returns:
        the place it may name, or nothing
    """
    ret:list[int] = []

    if (width == 2):
        guess:int = place(_bank_of(old) | number)

        if (moved(guess) is not None):
            ret.append(guess)

    return ret

def _went(target:int, moved:Moved) -> int:
    """
    Say where a place is now.

    Args:
        target: where it was
        moved: where each place that moved went

    Returns:
        where it went, or where it was if it did not move
    """
    goes:int|None = moved(target)
    ret:int = target

    if (goes is not None):
        ret = goes

    return ret

def _bank_of(number:int) -> int:
    """
    Keep only an address's bank.

    Args:
        number: the address

    Returns:
        its bank, in place
    """
    ret:int = number & ~IN_BANK

    return ret

def _bytes(number:int, width:int) -> bytes:
    """
    Write a number as an operand.

    Args:
        number: it
        width: how many bytes

    Returns:
        its bytes, low first
    """
    ret:bytes = number.to_bytes(width, "little")

    return ret
