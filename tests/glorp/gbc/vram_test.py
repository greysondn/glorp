"""
Tests of the Game Boy's video RAM on the SNES (M7c, step 12): a write goes
to the copy in work RAM and marks its page, a read gives it back.

Every address and byte is invented.
"""

from typing import Any

import pytest

from ... import context
from .. import w65816_trace as trace

glorp = context.glorp
Address = glorp.address.Address
vram = glorp.gbc.vram

START:int = 0xC0F000
"""
Where the routine is laid out.
"""

WORK:int = 0x7E0000
"""
Where bank 0x7E is on the bus.
"""


def laid_out(function:Any) -> bytes:
    """
    Make the bytes of a routine.

    Args:
        function: the routine

    Returns:
        its bytes
    """
    target:Any = glorp.snes.platform.Platform().instruction_set
    layout:Any = glorp.layout.Layout([target])
    layout.add(
        function,
        Address("snes", None, START),
        entry={"m": 1, "x": 1},
    )
    ret:bytes = layout.build()[0]["code"]

    return ret


def run(code:bytes, address:int, a:int, held:int=0) -> Any:
    """
    Run a routine at an address, with a byte of video RAM held there.

    Args:
        code: the routine's bytes
        address: the Game Boy address in video RAM
        a: A
        held: the byte that is at the address

    Returns:
        the trace after the routine returned
    """
    ret:Any = trace.Trace(START, 0x1FFF, trace.hirom_spot)
    ret.poke(START, code)
    ret.poke(vram.ADDRESS, bytes((address & 0xFF, address >> 8)))
    ret.poke(WORK + 0x8000, bytes(0x2000))
    ret.poke(WORK + address, bytes((held,)))
    ret.poke(WORK + vram.DIRTY, bytes(vram.PAGES))
    ret.db = 0x7E
    ret.a = a
    ret.y = 0x5A
    ret.set_status(trace.M | trace.X)
    ret.push(START + len(code) - 1, 2)
    ret.run(START + len(code))

    return ret


ADDRESSES:tuple[int, ...] = (
    0x8000, 0x8001, 0x80FF, 0x8100, 0x8800, 0x97FF, 0x9800, 0x9BFF,
    0x9C00, 0x9FFE, 0x9FFF,
)
"""
Places across the pages, and each end of each region.
"""


@pytest.mark.parametrize("address", ADDRESSES)
@pytest.mark.parametrize("value", [0x00, 0x01, 0x7F, 0x80, 0xFF])
def test_a_write_stores_marks_its_page_and_keeps_a(
    address:int,
    value:int,
) -> None:
    """
    Only the byte written changes, only its page is marked, and A and Y
    are as they were.
    """
    running:Any = run(
        laid_out(vram.write_function()),
        address,
        value,
        value ^ 0xFF,
    )
    page:int = (address >> 8) - vram.FIRST_PAGE

    assert (running.peek(WORK + address, 1) == value)
    assert (running.a == value)
    assert (running.y == 0x5A)

    for number in range(vram.PAGES):
        assert (
            running.peek(WORK + vram.DIRTY + number, 1) ==
            int(number == page)
        )

    for neighbour in (address - 1, address + 1):
        if (0x8000 <= neighbour < 0xA000):
            assert (running.peek(WORK + neighbour, 1) == 0)


@pytest.mark.parametrize("address", ADDRESSES)
@pytest.mark.parametrize("value", [0x00, 0x80, 0xFF])
def test_a_read_gives_the_byte_and_marks_nothing(
    address:int,
    value:int,
) -> None:
    """
    A read returns what is held, and changes nothing else.
    """
    running:Any = run(
        laid_out(vram.read_function()),
        address,
        0,
        value,
    )

    assert (running.a == value)
    assert (running.y == 0x5A)
    assert (running.peek(WORK + vram.DIRTY, 1) == 0)
    assert (running.has(trace.Z) == (value == 0))
