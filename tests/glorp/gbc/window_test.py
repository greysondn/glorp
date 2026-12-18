"""
Tests of the Game Boy's window layer on the SNES (M7c, step 12): after the
border's setup and the window's tables, a model of the SNES's two windows
and HDMA says which of the two background layers is shown at each pixel,
and it is the Game Boy's: the window layer inside its corner and the
background elsewhere, and neither outside the picture.

Every address and byte is invented.
"""

from typing import Any

import pytest

from ... import context
from .. import w65816_trace as trace
from . import border_test

glorp = context.glorp
Address = glorp.address.Address
border = glorp.gbc.border
picture = glorp.gbc.picture

START:int = 0xC0F000
"""
Where the setup is laid out; the build is 0x800 on.
"""

WORK:int = 0x7E0000
"""
Where bank 0x7E is on the bus.
"""


def run(lcdc:int, wx:int, wy:int) -> tuple[Any, dict[int, int]]:
    """
    Run the setup, then the build, with the window's registers as given.

    Args:
        lcdc: LCDC
        wx: WX
        wy: WY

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
    layout.add(
        border.build_function(),
        Address("snes", None, START + 0x800),
        entry={"m": 1, "x": 1},
    )
    first, second = layout.build()
    ret:Any = trace.Trace(START, 0x1FFF, trace.hirom_spot)
    ret.poke(START, first["code"])
    ret.poke(START + 0x800, second["code"])
    ret.poke(WORK + picture.STATE, bytes(len(picture.REGISTERS)))
    ret.poke(WORK + picture.where("lcdc"), bytes((lcdc,)))
    ret.poke(WORK + picture.where("wx"), bytes((wx,)))
    ret.poke(WORK + picture.where("wy"), bytes((wy,)))
    ret.db = 0x7E
    ret.set_status(trace.M | trace.X)

    for start, length in ((START, len(first["code"])),
                          (START + 0x800, len(second["code"]))):
        ret.pc = start
        ret.push(start + length - 1, 2)
        ret.run(start + length)

    registers:dict[int, int] = {}

    for kind, place, _, value in ret.seen:
        if ((kind == "write") and (place < WORK)):
            registers[place] = value

    return (ret, registers)


def hdma(running:Any, registers:dict[int, int], channel:int) -> list[int]:
    """
    Play a channel's HDMA over the frame, one byte a register.

    Args:
        running: the trace, whose memory has the table
        registers: what the registers hold
        channel: the channel's number

    Returns:
        the byte of each of the 224 lines
    """
    base:int = 0x004300 + (channel * 16)
    assert (registers[base] == 0)
    assert (registers[border.HDMAEN] & (1 << channel))
    at:int = (
        registers[base + 2] |
        (registers[base + 3] << 8) |
        (registers[base + 4] << 16)
    )
    ret:list[int] = []

    while (True):
        count:int = running.peek(at, 1)
        at += 1

        if (count == 0):
            break

        assert (count & 0x80)

        for _ in range(count & 0x7F):
            ret.append(running.peek(at, 1))
            at += 1

    return ret


def masked(
    window:int,
    one:tuple[int, int],
    two:tuple[int, int],
    x:int,
) -> bool:
    """
    Say whether a layer is masked at a pixel, from the window registers'
    meanings with the combining logic at OR: each window that is on covers
    from its left to its right, or, inverted, everywhere else, and the layer
    is masked where any window that is on covers.

    Args:
        window: the layer's four bits: window 1's invert and on, then
                window 2's
        one: window 1's edges on the line
        two: window 2's
        x: the pixel

    Returns:
        whether it is masked
    """
    ret:bool = False

    for number, (left, right) in enumerate((one, two)):
        covers:bool = left <= x <= right

        if ((window >> (number * 2)) & 1):
            covers = not covers

        if ((window >> (number * 2)) & 2):
            ret = ret or covers

    return ret


CASES:list[tuple[int, int, int]] = [
    (0xB1, 7, 0), (0xB1, 87, 72), (0xB1, 166, 143), (0xF1, 167, 144),
    (0xB1, 0, 0), (0x91, 87, 72), (0xB1, 100, 200), (0xB1, 255, 255),
    (0xB1, 200, 100), (0xB1, 7, 143), (0xB1, 6, 50), (0xD1, 90, 30),
]
"""
LCDC (with the window on at bit 5 unless not), WX and WY: the corners,
beyond the picture, and the window off.
"""


@pytest.mark.parametrize("lcdc, wx, wy", CASES)
def test_the_window_layer_is_where_the_game_boys_is(
    lcdc:int,
    wx:int,
    wy:int,
) -> None:
    """
    At each pixel of the picture exactly one of the two layers is shown:
    the window's from its corner if the window is on, the background's
    otherwise; outside the picture neither.
    """
    running, registers = run(lcdc, wx, wy)
    ones:list[tuple[int, int]] = border_test.edges(running, registers)
    left:list[int] = hdma(running, registers, 2)
    right:list[int] = hdma(running, registers, 3)
    first:int = registers[border.W12SEL] & 0x0F
    second:int = registers[border.W12SEL] >> 4

    for line in range(border.LINES):
        edge_one:tuple[int, int] = ones[line]
        edge_two:tuple[int, int] = (left[line], right[line])

        for x in range(256):
            inside:bool = (
                (border.ABOVE <= line < border.ABOVE + border.HEIGHT) and
                (border.LEFT <= x <= border.RIGHT)
            )
            in_window:bool = bool(
                (lcdc & 0x20) and
                (line - border.ABOVE >= wy) and
                (x - border.LEFT >= wx - 7)
            )
            background:bool = not masked(first, edge_one, edge_two, x)
            layer:bool = not masked(second, edge_one, edge_two, x)

            assert (background == (inside and not in_window))
            assert (layer == (inside and in_window))
