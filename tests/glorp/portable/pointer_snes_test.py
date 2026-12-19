"""
Tests of pointers lowered to the 65816, on its trace: made with the long
form of the constructor, `Pointer(UInt8, address)`, written through, stepped,
and pointers to pointers.

Every variable and number here is made up.
"""

from typing import Any

import pytest

from . import (
    in_place_test,
    w65816_lowering_test as lowering,
)

LONG:int = 0x7E2FFE
"""
Where the made-up four byte variable is, which holds a pointer.
"""

BEFORE:int = 0x7E1233
"""
The byte before the made-up byte, to step a pointer from.
"""


def run(source:str) -> tuple[int, int, int, int]:
    """
    Lower a body, run it, and read the variables it may touch.

    Args:
        source: the body, as source

    Returns:
        the byte, the word, the four byte variable and the byte before
        the byte, as they are after
    """
    machine:Any = lowering.lowered(source, "jsl")
    memory:dict[int, int] = {
        in_place_test.BYTE: 1,
        in_place_test.WORD: 0x34,
        in_place_test.WORD + 1: 0x12,
        BEFORE: 0,
    }

    for place in range(4):
        memory[LONG + place] = 0

    trace, _ = lowering.ran(
        lowering.built(machine), [0, 0, 0], memory, 0, True, 1,
    )
    ret:tuple[int, int, int, int] = (
        trace.peek(in_place_test.BYTE, 1),
        trace.peek(in_place_test.WORD, 2),
        trace.peek(LONG, 4),
        trace.peek(BEFORE, 1),
    )

    return ret


@pytest.mark.parametrize("source, expected", [
    # Written through, and read, a byte and a word.
    ("p:Pointer[UInt8] = Pointer(UInt8, 0x7E1234)\n    *p = 9\n"
     "    q:Pointer[UInt16] = Pointer(UInt16, 0x7E3FFF)\n    *q = *q + 1\n",
     (9, 0x1235, 0, 0)),
    # Stepped by the size of what it points at.
    ("p:Pointer[UInt8] = Pointer(UInt8, 0x7E1233)\n    *(p + 1) = 5\n",
     (5, 0x1234, 0, 0)),
    ("p:Pointer[UInt16] = Pointer(UInt16, 0x7E3FFD)\n    *(p + 1) = 7\n",
     (1, 7, 0, 0)),
    # A pointer to a pointer: what is at its address is a pointer.
    ("pp:Pointer[Pointer[UInt8]] = Pointer(Pointer[UInt8], 0x7E2FFE)\n"
     "    *pp = Pointer(UInt8, 0x7E1234)\n    q:Pointer[UInt8] = *pp\n"
     "    *q = 7\n",
     (7, 0x1234, 0x7E1234, 0)),
    # ... which does not say what the inner one points at.
    ("pp:Pointer[Pointer] = Pointer(Pointer, 0x7E2FFE)\n"
     "    *pp = Pointer(UInt8, 0x7E1234)\n    q:Pointer[UInt8] = *pp\n"
     "    *q = 6\n",
     (6, 0x1234, 0x7E1234, 0)),
    # A pointer given to a function and kept.
    ("p:Pointer[UInt8] = Pointer(UInt8, 0x7E1234)\n"
     "    q:Pointer[UInt8] = p\n    *q = 3\n",
     (3, 0x1234, 0, 0)),
])
def test_a_pointer_is_lowered_and_does_what_it_means(
    source:str,
    expected:tuple[int, int, int, int],
) -> None:
    """
    Checks on the trace that a pointer made of an address is written and
    read through, stepped, and that a pointer to a pointer is read as the
    address it holds and written as one.
    """
    assert (run("def tried():\n    " + source) == expected), source


def test_the_first_spelling_of_the_constructor_is_the_same() -> None:
    """
    Checks that `to_pointer` is read as `Pointer`.
    """
    assert (run(
        "def tried():\n    p:Pointer[UInt8] = to_pointer(UInt8, 0x7E1234)\n"
        "    *p = 8\n",
    ) == (8, 0x1234, 0, 0))


@pytest.mark.parametrize("source, message", [
    ("p:Pointer[Pointer[UInt8]] = Pointer(UInt8, 0x7E2FFE)\n",
     "pointer to UInt8"),
    ("pp:Pointer[Pointer[UInt8]] = Pointer(Pointer[UInt16], 0x7E2FFE)\n",
     "pointer to"),
    ("pp:Pointer[Pointer[UInt8]] = Pointer(Pointer[UInt8], 0x7E2FFE)\n"
     "    *pp = 5\n", "a number is given"),
])
def test_a_pointer_to_a_pointer_is_checked(source:str, message:str) -> None:
    """
    Checks that a pointer to a pointer is not mixed with a pointer to a
    number, nor with a pointer to another type, nor with a number.
    """
    with pytest.raises(ValueError, match=message):
        run("def tried():\n    " + source)
