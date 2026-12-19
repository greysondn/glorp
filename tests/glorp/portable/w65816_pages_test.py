"""
Tests that 65816 code lowered reaches the variables of low RAM by the direct
page where it is entered with the page known, and runs as it means.
"""

import pytest

from ... import context
from .. import w65816_trace
from . import w65816_lowering_test as lowering

glorp = context.glorp
Address = glorp.address.Address

BODY:str = (
    "def tried():\n"
    "    seen_u8 = 0\n"
    "    seen_u8 = seen_u8 + 3\n"
    "    seen_u8 = seen_u8 - 1\n"
)
"""
A body that stores a number and steps a byte of low RAM, which is at 0x1234.
"""


def _entry(page:int|None, bank:int|None=0x7E) -> dict[str, int]:
    """
    Say how a body is entered.

    Args:
        page: where the direct page is, or None where it is not known
        bank: the data bank, or None where it is not known

    Returns:
        the facts
    """
    ret:dict[str, int] = {"m": 0, "x": 0}

    if (page is not None):
        ret["dp"] = page

    if (bank is not None):
        ret["db"] = bank

    return ret


def _ran(page:int, entered:dict[str, int]) -> tuple[bytes, str, int]:
    """
    Lower, lay out and run BODY.

    Args:
        page: where the direct page is when it runs
        entered: what the body is told of how it is entered

    Returns:
        its bytes, its text, and what is at 0x7E1234 once it is done
    """
    function:object = lowering.lowered(BODY, entered=entered)
    layout:object = glorp.layout.Layout(
        [lowering.make_isa()], lowering.scope().symbols,
    )

    layout.add(function, Address("snes", None, lowering.START), entry=entered)

    code:bytes = layout.build()[0]["code"]
    trace:w65816_trace.Trace = w65816_trace.Trace(
        lowering.START, lowering.STACK,
    )

    trace.set_status(0)
    trace.db = entered.get("db", 0)
    trace.d = page
    trace.poke(lowering.START, code)
    trace.push((lowering.END - 1) & 0xFFFF, 2)
    trace.poke(0x7E1234, b"\x77")
    trace.run(lowering.END)

    ret:tuple[bytes, str, int] = (
        code, lowering.printed(function), trace.peek(0x7E1234, 1),
    )

    return ret


def test_low_ram_is_reached_by_the_direct_page_when_it_is_known() -> None:
    """
    Checks that a variable in the page the direct page is at is reached by a
    one byte address, and the body does what it means.
    """
    near, shown, result = _ran(0x1200, _entry(0x1200))
    far, _, again = _ran(0, _entry(None, None))

    assert "direct(seen_u8)" in shown
    assert result == 2
    assert again == 2
    assert len(near) < len(far)


@pytest.mark.parametrize("page", [0x1234, 0x1300, 0x1100, 0x0000])
def test_a_page_that_does_not_hold_it_is_not_used(page:int) -> None:
    """
    Checks that a page that is off a whole page, or that the variable is not
    in, is not used for it.
    """
    _, shown, result = _ran(page, _entry(page))

    assert "direct(" not in shown
    assert result == 2


def test_the_page_is_still_known_after_a_call_that_changes_it() -> None:
    """
    Checks that a call which wants another page leaves the body's own page
    known, as it is put back, so that what follows can still use it.
    """
    entered:dict[str, int] = _entry(0x1200)
    function:object = lowering.lowered(
        "def tried():\n    one_given(3)\n    seen_u8 = 5\n",
        entered=entered,
    )
    shown:str = lowering.printed(function)

    assert "assume(dp(0x1200))" in shown
    assert "direct(seen_u8)" in shown

    layout:object = glorp.layout.Layout(
        [lowering.make_isa()], lowering.scope().symbols,
    )
    layout.add(
        function, Address("snes", None, lowering.START), entry=entered,
    )
    layout.build()
