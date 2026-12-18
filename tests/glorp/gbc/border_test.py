"""
Tests of hiding the border (M7c, step 12): after the setup, a model of the
SNES's window and HDMA, written from what those registers mean, shows
exactly the 160 by 144 picture and nothing else, for the background and for
the sprites.

Every address and byte is invented.
"""

from typing import Any

import pytest

from ... import context
from .. import w65816_trace as trace

glorp = context.glorp
Address = glorp.address.Address
border = glorp.gbc.border

START:int = 0xC0F000
"""
Where the routine is laid out.
"""

WORK:int = 0x7E0000
"""
Where bank 0x7E is on the bus.
"""


def run() -> tuple[Any, dict[int, int]]:
    """
    Run the setup.

    Returns:
        the trace, and the last byte written to each SNES register
    """
    target:Any = glorp.snes.platform.Platform().instruction_set
    layout:Any = glorp.layout.Layout([target])
    layout.add(
        border.setup_function(),
        Address("snes", None, START),
        entry={"m": 1, "x": 1},
    )
    code:bytes = layout.build()[0]["code"]
    ret:Any = trace.Trace(START, 0x1FFF, trace.hirom_spot)
    ret.poke(START, code)
    ret.db = 0x7E
    ret.set_status(trace.M | trace.X)
    ret.push(START + len(code) - 1, 2)
    ret.run(START + len(code))
    registers:dict[int, int] = {}

    for kind, place, _, value in ret.seen:
        if ((kind == "write") and (place < WORK)):
            registers[place] = value

    return (ret, registers)


def edges(running:Any, registers:dict[int, int]) -> list[tuple[int, int]]:
    """
    Play channel 1's HDMA over the frame, as the SNES does: an entry's count
    is its lines (bit 7 set would repeat the values each line, which this
    table does not), and its two bytes are the window's edges for them.

    Args:
        running: the trace, whose memory is the table
        registers: what the registers hold

    Returns:
        the window's left and right for each of the 224 lines
    """
    assert (registers[border.DMAP1] == 1)
    assert (registers[border.BBAD1] == border.WH0 & 0xFF)
    assert (registers[border.HDMAEN] & 2)
    at:int = (
        registers[border.A1T1L] |
        (registers[border.A1T1L + 1] << 8) |
        (registers[border.A1T1L + 2] << 16)
    )
    ret:list[tuple[int, int]] = []

    while (True):
        count:int = running.peek(at, 1)

        if (count == 0):
            break

        assert ((count & 0x80) == 0)
        pair:tuple[int, int] = (
            running.peek(at + 1, 1),
            running.peek(at + 2, 1),
        )
        ret += [pair] * count
        at += 3

    return ret


def shown(edge:tuple[int, int], x:int, window:int) -> bool:
    """
    Say whether a pixel of a layer is shown, from the window registers'
    meanings: window 1 covers from left to right; a layer with it inverted
    and on is masked where the window does not cover.

    Args:
        edge: window 1's left and right on this line
        x: the pixel
        window: the layer's four bits of window setting

    Returns:
        whether it is shown
    """
    left, right = edge
    covered:bool = left <= x <= right

    if (window & 1):
        covered = not covered

    ret:bool = True

    if (window & 2):
        ret = not covered

    return ret


@pytest.mark.parametrize("layer", ["background", "sprites"])
def test_only_the_picture_is_shown(layer:str) -> None:
    """
    Every pixel of the 256 by 224 is shown if it is in the picture and
    hidden if it is not.
    """
    running, registers = run()
    lines:list[tuple[int, int]] = edges(running, registers)
    window:int = registers[border.W12SEL]
    bit:int = 0x01

    if (layer == "sprites"):
        window = registers[border.WOBJSEL]
        bit = 0x10

    assert (registers[border.TMW] & bit)
    assert (len(lines) == border.LINES)

    for line in range(border.LINES):
        for x in range(256):
            inside:bool = (
                (border.ABOVE <= line < border.ABOVE + border.HEIGHT) and
                (border.LEFT <= x <= border.RIGHT)
            )

            assert (shown(lines[line], x, window & 0x0F) == inside)
