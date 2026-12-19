"""
Values: the bytes a variable is set to, from what a person wrote.
"""

from typing import (
    Any,
    NotRequired,
    TypedDict,
)

from glorp import fields
from glorp.address import AddressRange

ORIGINAL:str = "original"
"""
The value that is whatever the user's own copy has there.
"""

UNSIGNED_FORMATS:frozenset[str] = frozenset(("uint", "hex"))
"""
The formats of whole numbers with no sign. "hex" is one shown in hex.
"""

SIGNED_FORMATS:frozenset[str] = frozenset(("int",))
"""
The formats of whole numbers with a sign.
"""

BYTE_BITS:int = 8
"""
How many bits a byte has.
"""


class Variable(TypedDict):
    """
    A variable, for one release.

    Keys:
        name: what the map calls it
        symbol: its full name in source
        span: where it is
        format: how to read it
        byte_order: which end of a number is first
        values: its named values, as written
        guards: when it may be touched, all of which have to hold
        where: where it was written
        type: the struct it is an instance of, as the map wrote it
              (`driver::Channel`), or None; left out where there is none
        provides: the annotations of a range that variables of source may be
                  put in; left out where it is none
    """

    name:str
    symbol:str
    span:AddressRange
    format:str
    byte_order:str
    values:dict[str, Any]
    guards:list[dict[Any, Any]]
    where:str
    type:NotRequired[str|None]
    provides:NotRequired[tuple[str, ...]]


def named_values(value:Any, where:str) -> dict[str, Any]:
    """
    Take a table of named values, which is written name first.

    Args:
        value: what was written
        where: where it was written

    Returns:
        the table

    Raises:
        ValueError: when a name is not text
    """
    ret:dict[str, Any] = {}

    if (value is not None):
        for name, held in fields.mapping(value, where).items():
            if (not isinstance(name, str)):
                raise ValueError(
                    f"{where}: values are written name first, as " +
                    f"\"<name>\": {name}. Found {fields.shown(name)} first"
                )

            ret[name] = held

    return ret

def wanted(variable:Variable, value:Any, where:str) -> bytes|None:
    """
    Work out the bytes of what a variable is to be.

    Args:
        variable: the variable
        value: a named value, "original", a number or a list of bytes
        where: where it was asked

    Returns:
        the bytes, or None for the user's own copy's

    Raises:
        NotImplementedError: for a number in a format that is not built
        ValueError: when there is no such value or it does not fit
    """
    held:Any = value
    ret:bytes|None = None

    # A named value is looked up once, and may itself be "original".
    if (isinstance(held, str)):
        if (held in variable["values"]):
            held = variable["values"][held]
        elif ((held != ORIGINAL) and (not _is_hex(held))):
            raise ValueError(
                f"{where}: {variable['name']} has no value {held!r}. It " +
                f"has {', '.join(variable['values']) or 'none with names'}"
            )
        else:
            held = value

    if (held == ORIGINAL):
        ret = None
    elif (isinstance(held, list)):
        ret = _listed(variable, held, where)
    else:
        ret = _numbered(variable, fields.number(held, where), where)

    return ret

def _is_hex(text:str) -> bool:
    """
    Say whether text is meant as a number in quotes.

    Args:
        text: the text

    Returns:
        True if it starts as one
    """
    ret:bool = text.lower().startswith(fields.HEX_START)

    return ret

def _listed(variable:Variable, value:list[Any], where:str) -> bytes:
    """
    Take a list of bytes as a variable's.

    Args:
        variable: the variable
        value: the list
        where: where it was written

    Returns:
        the bytes

    Raises:
        ValueError: when they are not its length
    """
    ret:bytes = fields.byte_values(value, where)
    length:int = variable["span"].length

    if (len(ret) != length):
        raise ValueError(
            f"{where}: {variable['name']} is {length} bytes and this is " +
            f"{len(ret)}"
        )

    return ret

def _numbered(variable:Variable, number:int, where:str) -> bytes:
    """
    Write a number as a variable's.

    Args:
        variable: the variable
        number: the number
        where: where it was written

    Returns:
        the bytes

    Raises:
        NotImplementedError: for a format that is not built
        ValueError: when it does not fit
    """
    length:int = variable["span"].length
    lowest:int = 0
    end:int = 1 << (length * BYTE_BITS)
    is_signed:bool = (variable["format"] in SIGNED_FORMATS)

    if ((not is_signed) and (variable["format"] not in UNSIGNED_FORMATS)):
        raise NotImplementedError(
            f"{where}: a number cannot be written as " +
            f"{variable['format']!r} yet. A list of bytes can"
        )

    if (is_signed):
        end = end >> 1
        lowest = -end

    if ((number < lowest) or (number >= end)):
        raise ValueError(
            f"{where}: {number:#x} does not fit in {variable['name']}'s " +
            f"{length} bytes"
        )

    ret:bytes = number.to_bytes(
        length,
        variable["byte_order"],
        signed=is_signed,
    )

    return ret
