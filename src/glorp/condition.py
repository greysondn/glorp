"""
Conditions: the shapes guards and a patch's "when" are written in.

A guard is a fact about memory and a condition is part of one action. The
shapes are one grammar. See docs/reference/files/variables.md, "Guards and
conditions".
"""

from collections.abc import Callable
from typing import Any

from glorp import fields

ALWAYS:str = "always"
"""
The shape that holds whatever is so.
"""

NEVER:str = "never"
"""
The shape that never holds.
"""

MEMORY_EQUALS:str = "memory_equals"
"""
The shape that looks at a variable.
"""

ALL:str = "and"
"""
The shape that needs all of those under it.
"""

ANY:str = "or"
"""
The shape that needs one of those under it.
"""

Ask = Callable[[str, Any], bool|None]
"""
Answers whether the named variable holds a value, or None when that cannot
be known.
"""


def check(shape:Any, where:str) -> list[tuple[str, Any]]:
    """
    Refuse a shape that is not one, and list what it looks at.

    Args:
        shape: what was written
        where: where it was written

    Returns:
        each variable's name and the value asked of it

    Raises:
        ValueError: when it, or one under it, is not a shape
    """
    ret:list[tuple[str, Any]] = []
    block:dict[Any, Any] = fields.mapping(shape, where)
    fields.known_keys(block, ("type", "params"), where)

    kind:Any = fields.needed(block, "type", where)

    if (kind in (ALWAYS, NEVER)):
        if (block.get("params")):
            raise ValueError(f"{where}: that shape takes no params")
    elif (kind == MEMORY_EQUALS):
        params:dict[Any, Any] = fields.mapping(
            fields.needed(block, "params", where),
            where,
        )
        fields.known_keys(params, ("name", "value"), where)
        ret.append((
            fields.text(fields.needed(params, "name", where), where),
            fields.needed(params, "value", where),
        ))
    elif (kind in (ALL, ANY)):
        for number, inner in enumerate(_inner(block, where), start=1):
            ret.extend(check(inner, f"{where}, {number}"))
    else:
        raise ValueError(f"{where}: there is no shape {fields.shown(kind)}")

    return ret

def holds(shape:dict[Any, Any], ask:Ask) -> bool|None:
    """
    Say whether a checked shape holds.

    Args:
        shape: the shape, which check has passed
        ask: answers for a variable

    Returns:
        True or False, or None when it cannot be known
    """
    ret:bool|None = None
    kind:str = shape["type"]

    if (kind == ALWAYS):
        ret = True
    elif (kind == NEVER):
        ret = False
    elif (kind == MEMORY_EQUALS):
        ret = ask(shape["params"]["name"], shape["params"]["value"])
    else:
        answers:list[bool|None] = []

        for inner in shape["params"]["next"]:
            answers.append(holds(inner, ask))

        ret = _joined(kind, answers)

    return ret

def unknown(name:str, value:Any) -> bool|None:
    """
    Answer for memory that cannot be seen, as when a file is being built.

    Args:
        name: the variable
        value: what is asked of it

    Returns:
        None, always
    """
    ret:bool|None = None

    return ret

def _inner(block:dict[Any, Any], where:str) -> list[Any]:
    """
    Take the shapes under an "and" or an "or".

    Args:
        block: the shape
        where: where it was written

    Returns:
        them

    Raises:
        ValueError: when there are none
    """
    params:dict[Any, Any] = fields.mapping(
        fields.needed(block, "params", where),
        where,
    )
    fields.known_keys(params, ("next",), where)
    ret:list[Any] = fields.listing(
        fields.needed(params, "next", where),
        where,
    )

    # An empty "and" would hold, which is never what was meant.
    if (len(ret) == 0):
        raise ValueError(f"{where}: {block['type']!r} has nothing under it")

    return ret

def _joined(kind:str, answers:list[bool|None]) -> bool|None:
    """
    Join the answers under an "and" or an "or".

    Args:
        kind: which of the two
        answers: what was under it

    Returns:
        the answer, or None when what is unknown could change it
    """
    ret:bool|None = None
    decides:bool = (kind == ANY)

    if (decides in answers):
        ret = decides
    elif (None in answers):
        # What is unknown could be the one that decides.
        ret = None
    else:
        ret = (not decides)

    return ret
