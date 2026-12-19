"""
The portable level's integers: what a type is, and which type data means.

They are the same on every processor, and they wrap. See
docs/intermediate-language.md, "The portable level, first version".
"""

from glorp import (
    primitives,
    values,
)
from glorp.lexparse.ast import (
    BOOL_TYPE,
    CHAR_TYPE,
    INTEGER_TYPES,
    fixed_parts,
)

SIGNED:str = "Int"
"""
How the name of a signed type starts.
"""

UNSIGNED:str = "UInt"
"""
How the name of an unsigned type starts.
"""

BYTE_BITS:int = 8
"""
How many bits a byte has.
"""


def is_signed(type_:str) -> bool:
    """
    Say whether a type has a sign.

    Args:
        type_: the type's name

    Returns:
        True when it has
    """
    ret:bool = primitives.is_signed(type_)

    return ret

def bits(type_:str) -> int:
    """
    Say how wide a type is.

    Args:
        type_: the type's name

    Returns:
        its bits
    """
    ret:int = primitives.byte_count(type_) * BYTE_BITS

    return ret

def byte_count(type_:str) -> int:
    """
    Say how many bytes a type takes in memory.

    Args:
        type_: the type's name

    Returns:
        the bytes
    """
    ret:int = primitives.byte_count(type_)

    return ret

def fits(value:int, type_:str) -> bool:
    """
    Say whether a number is one a type can hold.

    Args:
        value: the number
        type_: the type's name

    Returns:
        True when it can
    """
    lowest:int = 0
    end:int = 1 << bits(type_)

    if (is_signed(type_)):
        end = end >> 1
        lowest = -end

    ret:bool = ((value >= lowest) and (value < end))

    return ret

def holds_all(wider:str, narrower:str) -> bool:
    """
    Say whether one type can hold every value of another.

    Args:
        wider: the type that would hold them
        narrower: the type they are

    Returns:
        True when it can
    """
    ret:bool = False

    if (is_signed(wider) == is_signed(narrower)):
        ret = (bits(wider) >= bits(narrower))
    elif (is_signed(wider)):
        ret = (bits(wider) > bits(narrower))
    else:
        # No unsigned type holds what is below zero.
        ret = False

    return ret

def type_of(format_:str, length:int, where:str) -> str:
    """
    Find the type that a format and length in data mean.

    Args:
        format_: the format, in the words of docs/data-formats.md
        length: how many bytes
        where: where it was written

    Returns:
        the type's name

    Raises:
        NotImplementedError: when no type is that format and length
    """
    sign:str = ""

    if (format_ in values.UNSIGNED_FORMATS):
        sign = UNSIGNED
    elif (format_ in values.SIGNED_FORMATS):
        sign = SIGNED
    else:
        raise NotImplementedError(
            f"{where}: the portable level has no type for the format " +
            f"{format_!r}. Use asm, or load and store it at address_of() " +
            "with a width"
        )

    ret:str = f"{sign}{length * BYTE_BITS}"

    if (ret not in INTEGER_TYPES):
        raise NotImplementedError(
            f"{where}: the portable level has no integer of {length} " +
            f"bytes. Its types are {', '.join(INTEGER_TYPES)}"
        )

    return ret


def integer_holding(type_:str) -> str:
    """
    Say which integer type holds a type's bytes: a bool and a char are one
    byte, and a fixed point number is its integer. They are loaded and
    stored as those integers, which is all portable code has.

    Args:
        type_: the type

    Returns:
        the integer type, or the type itself when it is none of those
    """
    ret:str = type_
    parts:tuple[str, int]|None = fixed_parts(type_)

    if (parts is not None):
        ret = parts[0]
    elif (type_ in (BOOL_TYPE, CHAR_TYPE)):
        ret = "UInt8"

    return ret
