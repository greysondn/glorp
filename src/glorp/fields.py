"""
Fields: taking a value out of a data file, or saying what is wrong with it.

Every message says where in which file, as these files are written by
hand. They raise ValueError for a wrong type too, as it is the file that is
wrong and not the program.
"""

from collections.abc import Collection
from typing import Any

HEX_START:str = "0x"
"""
How a number in quotes has to start, as pasted from a disassembler.
"""

HEX_BASE:int = 16
"""
The base of one.
"""

BYTE_END:int = 0x100
"""
One past the largest byte.
"""

NULL:str = "null"
"""
How an empty value is shown in a message.
"""


def mapping(value:Any, where:str) -> dict[Any, Any]:
    """
    Take a block of keys and values.

    Args:
        value: what was written
        where: where it was written

    Returns:
        it

    Raises:
        ValueError: when it is not one
    """
    if (not isinstance(value, dict)):
        raise ValueError(
            f"{where}: expected keys and values, found {shown(value)}. " +
            "A key needs a space after its colon"
        )

    ret:dict[Any, Any] = value

    return ret

def listing(value:Any, where:str) -> list[Any]:
    """
    Take a list. An empty value is an empty one.

    Args:
        value: what was written
        where: where it was written

    Returns:
        it

    Raises:
        ValueError: when it is not one
    """
    ret:list[Any] = []

    if (value is not None):
        if (not isinstance(value, list)):
            raise ValueError(
                f"{where}: expected a list, found {shown(value)}"
            )

        ret = value

    return ret

def text(value:Any, where:str) -> str:
    """
    Take text that is not empty.

    Args:
        value: what was written
        where: where it was written

    Returns:
        it

    Raises:
        ValueError: when it is not that
    """
    if ((not isinstance(value, str)) or (value == "")):
        raise ValueError(f"{where}: expected text, found {shown(value)}")

    ret:str = value

    return ret

def number(value:Any, where:str) -> int:
    """
    Take a whole number, or hex in quotes.

    Args:
        value: what was written
        where: where it was written

    Returns:
        it

    Raises:
        ValueError: when it is not one
    """
    ret:int = 0
    is_good:bool = False

    # True is an int to Python and is never meant as one here.
    if ((isinstance(value, int)) and (not isinstance(value, bool))):
        ret = value
        is_good = True
    elif (isinstance(value, str)):
        if (value.lower().startswith(HEX_START)):
            # int says nothing of where, so it is said again.
            try:
                ret = int(value, HEX_BASE)
            except ValueError as error:
                raise ValueError(f"{where}: {value!r} is not hex") from error

            is_good = True
    else:
        is_good = False

    if (not is_good):
        raise ValueError(
            f"{where}: expected a whole number, found {shown(value)}"
        )

    return ret

def flag(value:Any, where:str) -> bool:
    """
    Take true or false.

    Args:
        value: what was written
        where: where it was written

    Returns:
        it

    Raises:
        ValueError: when it is neither
    """
    if (not isinstance(value, bool)):
        raise ValueError(
            f"{where}: expected true or false, found {shown(value)}"
        )

    ret:bool = value

    return ret

def byte_values(value:Any, where:str) -> bytes:
    """
    Take a list of bytes.

    Args:
        value: what was written
        where: where it was written

    Returns:
        them

    Raises:
        ValueError: when they are not bytes
    """
    parts:list[int] = []

    for item in listing(value, where):
        part:int = number(item, where)

        if ((part < 0) or (part >= BYTE_END)):
            raise ValueError(f"{where}: {part:#x} is not a byte")

        parts.append(part)

    ret:bytes = bytes(parts)

    return ret

def needed(block:dict[Any, Any], key:str, where:str) -> Any:
    """
    Take a key that has to be there.

    Args:
        block: the keys and values
        key: the key
        where: where they were written

    Returns:
        its value

    Raises:
        ValueError: when it is missing
    """
    if (key not in block):
        raise ValueError(f"{where}: there is no {key!r}, and it needs one")

    ret:Any = block[key]

    return ret

def known_keys(
    block:dict[Any, Any],
    known:Collection[str],
    where:str,
) -> None:
    """
    Refuse a key that means nothing here.

    Args:
        block: the keys and values
        known: the keys there are
        where: where they were written

    Raises:
        ValueError: when there is another
    """
    for key in block:
        if (key not in known):
            raise ValueError(
                f"{where}: {shown(key)} is not a key here. The keys are " +
                ", ".join(sorted(known))
            )

def shown(value:Any) -> str:
    """
    Show a value in a message, briefly.

    Args:
        value: the value

    Returns:
        how to show it
    """
    ret:str = NULL

    match value:
        case None:
            ret = NULL
        case dict():
            ret = "keys and values"
        case list():
            ret = "a list"
        case _:
            ret = repr(value)

    return ret
