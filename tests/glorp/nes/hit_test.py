"""
Tests of the sprite 0 hit and the mid-frame scroll (M7b, step 8): the hit is
worked out from the SNES's beam, and the horizontal scroll that follows it is
applied at the end of a line. The beam is a model that moves on at each look.
"""

from typing import Any

import pytest

from ... import context
from .. import w65816_trace
from .shims_test import (
    call,
    machine,
    registers,
    state,
)

glorp = context.glorp

Trace = w65816_trace.Trace

OPHCT:int = 0x213C
OPVCT:int = 0x213D
STAT78:int = 0x213F
SLHV:int = 0x2137
BG1HOFS:int = 0x210D
BG1VOFS:int = 0x210E
"""
The SNES's registers of the beam and the scroll.
"""

LOOK:int = 30
"""
How many dots the beam goes on at each latch, in the model.
"""


class Beam(Trace):
    """
    A processor with a beam that its counters tell, latched by a read of
    SLHV, and which goes on by a look's dots with each latch.
    """

    def __init__(self, *arguments, **keywords) -> None:
        """
        Start at the top, with the beam stopped until a test moves it.
        """
        super().__init__(*arguments, **keywords)
        self.line:int = 0
        self.dot:int = 0
        self.moving:bool = False
        self.latched:tuple[int, int] = (0, 0)
        self.flip:dict[int, int] = {OPHCT: 0, OPVCT: 0}
        self.writes:list[tuple[int, int, int, int]] = []

    def peek(self, address:int, size:int) -> int:
        """
        Read memory, with the beam's registers answering.

        Args:
            address: where
            size: how many bytes

        Returns:
            them as one number
        """
        at:int = self.bus(address)
        ret:int = 0

        if (at == SLHV):
            self.latched = (self.line, self.dot)

            if (self.moving):
                self.dot += LOOK

                while (self.dot >= 340):
                    self.dot -= 340
                    self.line += 1
        elif (at == STAT78):
            self.flip = {OPHCT: 0, OPVCT: 0}
        elif (at in (OPHCT, OPVCT)):
            value:int = self.latched[0 if (at == OPVCT) else 1]
            ret = (value >> (8 * self.flip[at])) & 0xFF
            self.flip[at] = 1 - self.flip[at]
        else:
            ret = super().peek(address, size)

        return ret

    def poke(self, address:int, held:bytes) -> None:
        """
        Put bytes in memory, and note the scroll's writes with the beam.

        Args:
            address: where
            held: the bytes
        """
        super().poke(address, held)

        if (self.bus(address) in (BG1HOFS, BG1VOFS)):
            self.writes.append((self.bus(address), held[0], self.line, self.dot))


def made(line:int=0) -> Beam:
    """
    Make the processor with the beam at a line, and the picture shown.

    Args:
        line: where the beam is

    Returns:
        it
    """
    ret:Beam = machine(Beam)
    ret.line = line
    ret.poke(0x0801, b"\x18")

    return ret

def set_sprite_0(trace:Beam, y:int) -> None:
    """
    Do an OAM DMA of a page whose first sprite is at a line.

    Args:
        trace: the processor
        y: the NES's Y byte of sprite 0
    """
    page:bytes = bytes((y, 1, 0, 247)) + bytes(252)
    trace.poke(0x7E0200, page)
    trace.a = 2
    call(trace, "nes_oamdma_sta")

def status(trace:Beam, line:int) -> int:
    """
    Read PPUSTATUS with the beam at a line.

    Args:
        trace: the processor
        line: where

    Returns:
        what it gave in A
    """
    trace.line = line
    trace.dot = 10
    call(trace, "nes_ppustatus_lda")

    return trace.a & 0xFF

def test_the_hit_is_reported_from_before_its_line_to_the_next_picture() -> None:
    """
    Sprite 0 at Y 100 is NES line 101, which is the SNES's line 102: the flag
    is clear to line 98, set from there (the programs' writes after it take
    lines), through the vertical blank, and clear again on the first line.
    """
    trace:Beam = made()
    set_sprite_0(trace, 100)

    assert (status(trace, 50) == 0)
    assert (status(trace, 98) == 0)
    assert (status(trace, 99) == 0x40)
    assert (status(trace, 150) == 0x40)
    assert (status(trace, 245) == 0x40)
    assert (status(trace, 0) == 0)

def test_the_hit_needs_the_sprites_and_the_background_shown() -> None:
    """
    With either hidden, it never comes.
    """
    for mask in (0x00, 0x08, 0x10):
        trace:Beam = made()
        trace.poke(0x0801, bytes((mask,)))
        set_sprite_0(trace, 100)

        assert (status(trace, 150) == 0)

def test_a_sprite_below_the_picture_never_hits() -> None:
    """
    A Y byte of 0xEF or more is off the picture.
    """
    trace:Beam = made()
    set_sprite_0(trace, 0xF0)

    assert (status(trace, 150) == 0)

def test_a_new_sprite_takes_over_at_the_first_line() -> None:
    """
    The DMA at the start of the blank is for the next picture: until a line
    of it is looked at, the last picture's hit is what a read in the blank
    gives.
    """
    trace:Beam = made()
    set_sprite_0(trace, 100)

    assert (status(trace, 120) == 0x40)

    # The blank, then the next frame's DMA, for a sprite lower down.
    assert (status(trace, 245) == 0x40)
    set_sprite_0(trace, 180)

    assert (status(trace, 246) == 0x40)
    assert (status(trace, 20) == 0)
    assert (status(trace, 100) == 0)
    assert (status(trace, 179) == 0x40)

def test_the_status_read_keeps_the_callers_registers_and_the_vblank_bit() -> None:
    """
    The vertical blank's bit is still the SNES's, with the hit's beside it.
    """
    trace:Beam = made()
    set_sprite_0(trace, 100)
    trace.poke(0x4210, b"\x80")
    trace.x, trace.y = 0x22, 0x33
    trace.p |= w65816_trace.C
    before:tuple[int, ...] = registers(trace)
    got:int = status(trace, 150)

    assert (got == 0xC0)
    assert (registers(trace)[1:2] == before[1:2])
    assert ((trace.x, trace.y) == (0x22, 0x33))
    assert (trace.has(w65816_trace.C))
    assert (trace.s == before[4])

def test_scroll_writes_in_the_picture_wait_for_the_end_of_a_line() -> None:
    """
    After the hit is seen on line 99, the control and X writes only keep
    their values; the Y write applies X where line 102 ends, which is the
    dots from 256, and does not touch the vertical scroll.
    """
    trace:Beam = made()
    set_sprite_0(trace, 100)
    assert (status(trace, 99) == 0x40)
    trace.line, trace.dot, trace.moving = 99, 100, True
    trace.a = 0x91
    call(trace, "nes_ppuctrl_sta")
    trace.a = 0x33
    call(trace, "nes_ppuscroll_sta")

    assert (trace.writes == [])

    trace.a = 0x10
    call(trace, "nes_ppuscroll_sta")

    assert ([(a, v) for a, v, _, _ in trace.writes] ==
            [(BG1HOFS, 0x33), (BG1HOFS, 0x01)])
    assert (all(line == 102 and dot >= 256 for _, _, line, dot in trace.writes))
    assert (state(trace, "nes_scroll_y") == 0x10)

def test_a_write_after_the_line_has_gone_applies_at_the_end_of_the_current_one() -> None:
    """
    With no hit seen, the scroll is applied where the beam's own line ends.
    """
    trace:Beam = made()
    trace.line, trace.dot, trace.moving = 60, 40, True
    trace.a = 0x44
    call(trace, "nes_ppuscroll_sta")
    trace.a = 0x00
    call(trace, "nes_ppuscroll_sta")

    assert ([(a, v) for a, v, _, _ in trace.writes] ==
            [(BG1HOFS, 0x44), (BG1HOFS, 0x00)])
    assert (all(line == 60 and dot >= 256 for _, _, line, dot in trace.writes))

def test_the_scroll_is_applied_at_once_in_the_blank() -> None:
    """
    Outside the picture, both are written as before, Y one less.
    """
    trace:Beam = made(250)
    trace.a = 0x22
    first:list[tuple[Any, ...]] = call(trace, "nes_ppuscroll_sta")
    trace.a = 0x30
    second:list[tuple[Any, ...]] = call(trace, "nes_ppuscroll_sta")

    assert (first == [(BG1HOFS, 0x22), (BG1HOFS, 0x00)])
    assert (second == [(BG1VOFS, 0x2F), (BG1VOFS, 0x00)])

@pytest.mark.parametrize("line", (0, 240, 250))
def test_the_picture_is_lines_1_to_239(line:int) -> None:
    """
    The first line and the lines from 240 are not in it.
    """
    trace:Beam = made(line)
    trace.a = 0x77
    written:list[tuple[Any, ...]] = call(trace, "nes_ppuscroll_sta")

    assert (written == [(BG1HOFS, 0x77), (BG1HOFS, 0x00)])
