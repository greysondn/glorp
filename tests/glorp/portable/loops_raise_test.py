"""
Tests of raising the loops a hand writes to multiply and to divide on the
65816: the shift-and-add and the shift-and-take-away, over named variables,
are `*`, `/` and `%`, with what they leave behind said, and what is raised
does as the instructions did on the trace.

Every variable and number here is made up.
"""

import functools
from typing import Any

import pytest

from ... import context
from .. import goto_test
from . import (
    formula_test,
    raise_test as raising,
    w65816_lowering_test as lowering,
)

glorp = context.glorp
Address = glorp.address.Address
AddressRange = glorp.address.AddressRange

FIRST:int = 0x7E5000
"""
Where the made-up words are, each two bytes on from the last.
"""

SPOTS:dict[str, int] = {
    "seen_a16": FIRST,
    "seen_b16": FIRST + 2,
    "seen_c16": FIRST + 4,
}
"""
The made-up words, and where each is.
"""

A:str = "00507e"
B:str = "02507e"
C:str = "04507e"
"""
The long addresses of the words, low first.
"""


@pytest.fixture(autouse=True)
def words(monkeypatch:pytest.MonkeyPatch) -> None:
    """
    Make the words known to the decoder and to lowering.
    """
    for name, address in SPOTS.items():
        monkeypatch.setitem(
            raising.NAMES, Address("snes", None, address), f"main.{name}",
        )
        monkeypatch.setitem(raising.WIDTHS, f"main.{name}", 16)
        monkeypatch.setitem(
            lowering.WORLD.variables, name, ("UInt16", address),
        )


def raised(code:str, unsigned:bool=True) -> tuple[Any, bool]:
    """
    Decode a made-up function, lift its jumps, and try to raise it.

    Args:
        code: its bytes, in hex
        unsigned: whether the words are known to have no sign

    Returns:
        the function, and whether it was raised
    """
    isa:Any = goto_test.snes_isa()
    start:Any = goto_test.SNES_START
    held:bytes = bytes.fromhex(code)
    function:Any = glorp.decoder.Decoder(
        isa,
        functools.partial(goto_test.copy_read, {start: held}),
        raising.NAMES,
    ).decode("tried", AddressRange(start, start.offset + len(held)), "main")

    glorp.decoder.lift_jumps(function, isa)

    known:frozenset[str] = frozenset(
        f"main.{name}" for name in SPOTS
    ) if (unsigned) else frozenset()
    ret:tuple[Any, bool] = (
        function,
        glorp.decoder.raise_function(
            function, isa, raising.WIDTHS, None, None, known,
        ),
    )

    return ret


def after(code:bytes, held:tuple[int, int, int]) -> tuple[int, int, int]:
    """
    Run a body with the three words set, and read them.

    Args:
        code: the body
        held: what the words hold before

    Returns:
        what they hold after
    """
    memory:dict[int, int] = {}

    for address, value in zip(SPOTS.values(), held):
        memory[address] = value & 0xFF
        memory[address + 1] = value >> 8

    trace, _ = lowering.ran(code, [0, 0, 0], memory, 0, True, 1)
    ret:tuple[int, int, int] = tuple(
        trace.peek(address, 2) for address in SPOTS.values()
    )

    return ret


def check(
    code:str,
    text:str,
    starts:list[tuple[int, int, int]],
    unsigned:bool=True,
) -> str:
    """
    Raise a function, check its text, and check that what is raised, lowered
    again, leaves the words as the instructions did from each start.

    Args:
        code: the function's bytes in hex
        text: what the raised text has to hold
        starts: what the words hold before each run
        unsigned: whether the words are known to have no sign

    Returns:
        the raised text
    """
    function, was_raised = raised(code, unsigned)
    written:str = raising.text_of(function)

    assert was_raised, written
    assert text in written, written
    assert "asm." not in written, written

    machine:Any = lowering.lowered(written, "jsl")
    built:bytes = lowering.built(machine)

    for start in starts:
        wanted:tuple[int, int, int] = after(bytes.fromhex(code), start)

        assert after(built, start) == wanted, (written, start)

    return written


def multiply(count:int=16, zeroed:bool=True, product:str=C) -> str:
    """
    Write the shift-and-add loop of A times B into C.

    Args:
        count: the turns
        zeroed: whether the product is made 0 first
        product: where the product is

    Returns:
        the function's bytes in hex
    """
    ret:str = formula_test.assemble(
        "c230",
        ("a90000" + "8f" + product) if (zeroed) else "",
        "a2" + f"{count:02x}00",
        ("label", "again"), "af" + B, "4a", "8f" + B, ("bcc", "skip"),
        "af" + product, "18", "6f" + A, "8f" + product,
        ("label", "skip"), "af" + A, "0a", "8f" + A,
        "ca", ("bne", "again"), "6b",
    )

    return ret


def divide(count:int=16, remainder:str=C) -> str:
    """
    Write the shift-and-take-away loop of A over B, the remainder in C.

    Args:
        count: the turns
        remainder: where the remainder is

    Returns:
        the function's bytes in hex
    """
    ret:str = formula_test.assemble(
        "c230", "a90000" + "8f" + remainder, "a2" + f"{count:02x}00",
        ("label", "again"), "af" + A, "0a", "8f" + A,
        "af" + remainder, "2a", "8f" + remainder, ("bcs", "take"),
        "af" + remainder, "cf" + B, ("bcc", "next"),
        ("label", "take"), "af" + remainder, "38", "ef" + B, "8f" + remainder,
        "af" + A, "0901" + "00", "8f" + A,
        ("label", "next"), "ca", ("bne", "again"), "6b",
    )

    return ret


PAIRS:list[tuple[int, int]] = [
    (0, 0), (1, 1), (7, 9), (255, 255), (300, 200), (0x1234, 0x0056),
    (0xFFFF, 0xFFFF), (0x8000, 2), (0xABCD, 0x7FFF), (3, 0),
]
"""
Words to work on, with the ends of the range among them.
"""


def test_a_multiplication_is_a_product_and_what_is_shifted_away() -> None:
    """
    Checks that the loop with its product made 0 first is `r = m * n` and
    leaves the multiplicand and the multiplier 0, from many starts.
    """
    text:str = check(
        multiply(),
        "seen_c16 = seen_a16 * seen_b16",
        [(m, n, 0x1111) for m, n in PAIRS],
    )

    assert "seen_a16 = 0" in text, text
    assert "seen_b16 = 0" in text, text


def test_a_multiplication_added_to_a_product_is_a_sum() -> None:
    """
    Checks that where the product is not made 0 first, it is added to.
    """
    check(
        multiply(zeroed=False),
        "seen_c16 = seen_c16 + seen_a16 * seen_b16",
        [(m, n, 0x1111) for m, n in PAIRS],
    )


def test_a_division_is_a_quotient_and_a_remainder() -> None:
    """
    Checks that the loop is `q = d % v` then `d = d / v`, with a divisor of 0
    and a divisor of more than half the range among the starts.
    """
    text:str = check(
        divide(),
        "seen_c16 = seen_a16 % seen_b16",
        [(d, v, 0x1111) for d, v in PAIRS + [(0xFFFF, 0x9000), (5, 0xFFFF)]],
    )

    assert "seen_a16 = seen_a16 / seen_b16" in text, text


@pytest.mark.parametrize("code", [
    # Not as many turns as the words have bits.
    multiply(count=8),
    multiply(count=15),
    # The product is the multiplicand, which is overwritten.
    multiply(product=A),
    # A division by 8 turns.
    divide(count=8),
])
def test_a_loop_that_is_not_the_whole_of_it_is_left_whole(code:str) -> None:
    """
    Checks that a loop whose turns are not the bits of its variables, or
    that shares a variable between parts, is left as the instructions.
    """
    function, was_raised = raised(code)

    assert not was_raised, raising.text_of(function)


def test_a_division_of_variables_that_may_have_a_sign_is_left_whole() -> None:
    """
    Checks that division is raised only where the map says the variables
    are unsigned, as the loop divides by its bits and a signed `/` rounds
    another way.
    """
    function, was_raised = raised(divide(), unsigned=False)

    assert not was_raised, raising.text_of(function)


def test_a_multiplication_does_not_need_to_be_unsigned() -> None:
    """
    Checks that the low bits of a product are the same of numbers with a sign.
    """
    function, was_raised = raised(multiply(), unsigned=False)

    assert was_raised, raising.text_of(function)
