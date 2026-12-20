"""
Names: what a map calls a thing, as source can write it.

A map's names are a person's words. See docs/reference/files/variables.md,
"Names in source", for the one rule that makes them names.
"""

import unicodedata

from glorp.lexparse import lexer
from glorp.lexparse.ast import (
    ASM_ROOT,
    REGISTER_ROOT,
)

GAP:str = "_"
"""
What stands for a run of what cannot be in a name.
"""

NAMESPACE_MARK:str = "::"
"""
What joins namespaces in data, where source has a dot.
"""

SOURCE_MARK:str = "."
"""
What joins namespaces in source.
"""


def symbol_for(name:str) -> str:
    """
    Work out what a map's name is in source.

    Args:
        name: the name, as a person wrote it

    Returns:
        one identifier

    Raises:
        ValueError: when nothing in it can be in a name
    """
    ret:str = name

    # What is a name already stays exactly as it is.
    if (not lexer.is_name(name)):
        ret = _rewritten(name)

    if (ret in (ASM_ROOT, REGISTER_ROOT)):
        ret = f"{ret}{GAP}"

    return ret

def _rewritten(name:str) -> str:
    """
    Make a name from what is not one.

    Args:
        name: what a person wrote

    Returns:
        the identifier

    Raises:
        ValueError: when nothing in it can be in a name
    """
    pieces:list[str] = []
    was_gap:bool = False

    for symbol in unicodedata.normalize(lexer.NAME_FORM, name):
        # It is asked as what follows, as a digit cannot start a name.
        if ((f"a{symbol}".isidentifier()) and (symbol != GAP)):
            pieces.append(symbol)
            was_gap = False
        else:
            if (not was_gap):
                pieces.append(GAP)

            was_gap = True

    ret:str = "".join(pieces).strip(GAP)

    if (ret == ""):
        raise ValueError(
            f"{name!r} has nothing that can be in a name. Give it a symbol"
        )

    if (not ret[0].isalpha()):
        ret = f"{GAP}{ret}"

    if (not lexer.is_name(ret)):
        ret = f"{ret}{GAP}"

    return ret

def qualified(namespace:str, name:str) -> str:
    """
    Write a full name as source does.

    Args:
        namespace: the namespace, as data or source writes it
        name: the name in it

    Returns:
        the two with dots, or just the name if there is no namespace
    """
    ret:str = name

    if (namespace != ""):
        ret = f"{as_source(namespace)}{SOURCE_MARK}{name}"

    return ret

def as_source(name:str) -> str:
    """
    Write a name from data with source's dots.

    Args:
        name: the name, with either mark

    Returns:
        it with dots
    """
    ret:str = name.replace(NAMESPACE_MARK, SOURCE_MARK)

    return ret
