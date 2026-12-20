"""
Free space, and how sure it is that it is free.

Free is only what is claimed. See docs/reference/files/index.md, "Regions and
free space".
"""

from enum import IntEnum
from typing import NotRequired, TypedDict

from glorp.address import (
    Address,
    AddressRange,
)


class Grade(IntEnum):
    """
    How sure it is that nothing touches some space, weakest first.
    """

    DOUBTFUL = 0
    UNOBSERVED = 1
    UNREACHED = 2
    CERTAIN = 3


CODE_NEEDS:Grade = Grade.UNREACHED
"""
What code asks of space, unless its patch accepts less.
"""


class Free(TypedDict):
    """
    One stretch that is claimed free.

    Keys:
        span: where it is
        grade: how sure that is
        where: where the claim was written
        ram: true for memory variables go in, which code is not put in; left
             out otherwise
    """

    span:AddressRange
    grade:Grade
    where:str
    ram:NotRequired[bool]


def grade_named(word:str, where:str) -> Grade:
    """
    Find a grade by the word data uses.

    Args:
        word: the word
        where: where it was written

    Returns:
        the grade

    Raises:
        ValueError: when there is no such grade
    """
    words:dict[str, Grade] = {}

    for grade in Grade:
        words[grade.name.lower()] = grade

    if (word not in words):
        raise ValueError(
            f"{where}: {word!r} is no grade. They are {', '.join(words)}"
        )

    ret:Grade = words[word]

    return ret

def room_after(
    stretches:list[Free],
    start:Address,
    needs:Grade,
) -> int:
    """
    Count the bytes directly after a place that may be written.

    Args:
        stretches: what is claimed free
        start: the first byte wanted
        needs: the weakest grade that will do

    Returns:
        how many there are in a row
    """
    here:Address = start
    grew:bool = True

    # Stretches that meet are one room, so it walks until one does not.
    while (grew):
        grew = False

        for stretch in stretches:
            if (
                (stretch["grade"] >= needs) and
                (stretch["span"].contains(here))
            ):
                here = here.plus(stretch["span"].end - here.offset)
                grew = True

    ret:int = here.offset - start.offset

    return ret

def weakest_used(
    stretches:list[Free],
    used:AddressRange,
    needs:Grade,
) -> Grade|None:
    """
    Find the weakest grade some written bytes rest on.

    Args:
        stretches: what is claimed free
        used: what was written
        needs: the weakest grade that was allowed

    Returns:
        the grade, or None when nothing was used
    """
    ret:Grade|None = None
    here:int = used.start.offset

    # A byte claimed twice is as sure as its surer claim.
    while (here < used.end):
        best:Grade = needs
        next_edge:int = used.end

        for stretch in stretches:
            span:AddressRange = stretch["span"]

            if (span.start.offset > here):
                next_edge = min(next_edge, span.start.offset)

            if (span.contains(Address(
                used.start.space,
                used.start.bank,
                here,
            ))):
                best = max(best, stretch["grade"])
                next_edge = min(next_edge, span.end)

        if (ret is None):
            ret = best
        else:
            ret = min(ret, best)

        here = next_edge

    return ret
