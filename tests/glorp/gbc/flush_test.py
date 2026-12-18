"""
Tests of sending the Game Boy's tiles to the SNES (M7c, step 12): each
marked page goes by DMA to where its tiles are, and no other does.

The DMA is replayed from the writes the routine makes, by a model of the
registers written here, not by the routine.

Every address and byte is invented.
"""

import random
from typing import Any

import pytest

from ... import context
from .. import w65816_trace as trace

glorp = context.glorp
Address = glorp.address.Address
flush = glorp.gbc.flush
vram = glorp.gbc.vram

START:int = 0xC0F000
"""
Where the routine is laid out.
"""

WORK:int = 0x7E0000
"""
Where bank 0x7E is on the bus.
"""


def laid_out() -> bytes:
    """
    Make the routine's bytes.

    Returns:
        them
    """
    target:Any = glorp.snes.platform.Platform().instruction_set
    layout:Any = glorp.layout.Layout([target])
    layout.add(
        flush.tiles_function(),
        Address("snes", None, START),
        entry={"m": 1, "x": 1},
    )
    ret:bytes = layout.build()[0]["code"]

    return ret


def run(marked:set[int]) -> tuple[Any, list[dict[str, int]]]:
    """
    Run the routine with some pages marked.

    Args:
        marked: the numbers of the pages that changed, from 0

    Returns:
        the trace, and each DMA that was run, as the registers said it
    """
    code:bytes = laid_out()
    ret:Any = trace.Trace(START, 0x1FFF, trace.hirom_spot)
    ret.poke(START, code)
    ret.poke(
        WORK + vram.DIRTY,
        bytes(int(number in marked) for number in range(vram.PAGES)),
    )
    ret.db = 0x7E
    ret.set_status(trace.M | trace.X)
    ret.push(START + len(code) - 1, 2)
    ret.run(START + len(code))

    registers:dict[int, int] = {}
    transfers:list[dict[str, int]] = []

    for kind, place, _, value in ret.seen:
        if (kind != "write"):
            continue

        registers[place] = value

        if ((place == flush.MDMAEN) and (value == 1)):
            transfers.append({
                "step": registers[flush.VMAIN],
                "to": registers[flush.VMADDL] | (registers[flush.VMADDH] << 8),
                "mode": registers[flush.DMAP0],
                "register": registers[flush.BBAD0],
                "from": (
                    registers[flush.A1T0L] |
                    (registers[flush.A1T0L + 1] << 8) |
                    (registers[flush.A1B0] << 16)
                ),
                "count": (
                    registers[flush.DAS0L] |
                    (registers[flush.DAS0L + 1] << 8)
                ),
            })

    return (ret, transfers)


@pytest.mark.parametrize("seed", range(20))
def test_each_marked_page_is_sent_to_its_tiles(seed:int) -> None:
    """
    A marked page of 16 tiles is sent whole, from the copy, to the 128
    words its tiles are at, as words; the marks are cleared; and a page
    not marked is not sent.
    """
    random_:random.Random = random.Random(seed)
    marked:set[int] = {
        number for number in range(flush.TILE_PAGES)
        if (random_.random() < 0.4)
    }
    running, transfers = run(marked)

    assert (
        [(each["from"] >> 8) & 0xFF for each in transfers] ==
        [vram.FIRST_PAGE + number for number in sorted(marked)]
    )

    for each, number in zip(transfers, sorted(marked)):
        assert (each["from"] >> 16 == 0x7E)
        assert (each["from"] & 0xFF == 0)
        assert (each["to"] == number * 128)
        assert (each["count"] == 256)
        assert (each["step"] == 0x80)
        assert (each["mode"] == 1)
        assert (each["register"] == flush.VRAM_DATA)

    for number in range(vram.PAGES):
        assert (running.peek(WORK + vram.DIRTY + number, 1) == 0)


def test_the_pages_that_are_not_tiles_are_left_marked() -> None:
    """
    The maps' pages are for the unit that sends them, so this routine
    neither sends nor clears them.
    """
    running, transfers = run({0x18, 0x1F, 0x03})

    assert (len(transfers) == 1)
    assert (running.peek(WORK + vram.DIRTY + 0x18, 1) == 1)
    assert (running.peek(WORK + vram.DIRTY + 0x1F, 1) == 1)


def test_nothing_marked_sends_nothing() -> None:
    """
    No page, no transfer.
    """
    assert (run(set())[1] == [])
