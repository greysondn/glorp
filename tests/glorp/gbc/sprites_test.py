"""
Tests of the Game Boy's sprites on the SNES (M7c, step 12): the table made
from OAM, the table sent, and every sprite hidden at the start, against a
model written from what the Game Boy's bytes mean.

Every address and byte is invented.
"""

import random
from typing import Any

import pytest

from ... import context
from .. import w65816_trace as trace

glorp = context.glorp
Address = glorp.address.Address
picture = glorp.gbc.picture
sprites = glorp.gbc.sprites

START:int = 0xC0F000
"""
Where the routine is laid out.
"""

WORK:int = 0x7E0000
"""
Where bank 0x7E is on the bus.
"""

FILL:int = 0xAA
"""
What the table holds before, so that what a routine leaves alone shows.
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


def run(function:Any, oam:bytes, lcdc:int) -> Any:
    """
    Run a routine with OAM and LCDC as given, and the table filled.

    Args:
        function: the routine
        oam: the 160 bytes of the Game Boy's table
        lcdc: LCDC

    Returns:
        the trace after it returned
    """
    code:bytes = laid_out(function)
    ret:Any = trace.Trace(START, 0x1FFF, trace.hirom_spot)
    ret.poke(START, code)
    ret.poke(WORK + sprites.OAM, oam)
    ret.poke(WORK + sprites.BUFFER, bytes((FILL,)) * sprites.SIZE)
    ret.poke(WORK + sprites.WORK, bytes(4))
    ret.poke(WORK + picture.where("lcdc"), bytes((lcdc,)))
    ret.db = 0x7E
    ret.set_status(trace.M | trace.X)
    ret.push(START + len(code) - 1, 2)
    ret.run(START + len(code))

    return ret


def table(running:Any) -> bytes:
    """
    Read the table that was made.

    Args:
        running: the trace

    Returns:
        its bytes
    """
    ret:bytes = bytes(
        running.peek(WORK + sprites.BUFFER + number, 1)
        for number in range(sprites.SIZE)
    )

    return ret


def model(oam:bytes, lcdc:int) -> bytes:
    """
    Say the table from what the Game Boy's bytes mean.

    Args:
        oam: the Game Boy's table
        lcdc: LCDC

    Returns:
        the table
    """
    ret:bytearray = bytearray((FILL,)) * sprites.SIZE
    tall:bool = bool(lcdc & 4)

    for number in range(sprites.COUNT):
        y, x, tile, attr = oam[number * 4:(number * 4) + 4]
        spot:int = number * 4
        second:int = spot + sprites.SECOND
        moved:int = x + 40
        flags:int = ((attr & 0x60) << 1) | ((attr >> 4 & 1) << 1)
        flags |= 0x30

        if (attr & 0x80):
            flags &= 0xEF
        top, bottom = tile, tile

        if (tall):
            top, bottom = tile & 0xFE, tile | 1

            if (attr & 0x40):
                top, bottom = bottom, top

        ret[spot:spot + 4] = bytes((
            moved & 0xFF,
            (y + 24) & 0xFF,
            top,
            flags,
        ))
        ret[second] = moved & 0xFF
        ret[second + 3] = flags

        if (tall):
            ret[second + 1] = (y + 32) & 0xFF
            ret[second + 2] = bottom
        else:
            ret[second + 1] = 0xF0

        group:int = 512 + (number // 4)
        bits:int = (moved >> 8) << ((number % 4) * 2)

        if (number % 4 == 0):
            ret[group] = 0

        ret[group] |= bits
        ret[group + 10] = ret[group]

    return bytes(ret)


def oam_of(seed:int) -> bytes:
    """
    Make a table of 40 sprites, with edges among them.

    Args:
        seed: which

    Returns:
        the 160 bytes
    """
    random_:random.Random = random.Random(seed)
    edges:list[int] = [0, 1, 8, 16, 0x7F, 0x80, 160, 167, 168, 215, 216, 255]
    ret:bytearray = bytearray()

    for _ in range(sprites.COUNT):
        ret += bytes((
            random_.choice(edges + [random_.randrange(256)]),
            random_.choice(edges + [random_.randrange(256)]),
            random_.randrange(256),
            random_.randrange(256),
        ))

    return bytes(ret)


@pytest.mark.parametrize("lcdc", [0x00, 0x04, 0x91, 0x95, 0xFF])
@pytest.mark.parametrize("seed", range(10))
def test_the_table_is_made_from_oam(seed:int, lcdc:int) -> None:
    """
    Every byte of the SNES's table is what the model says, in both sizes,
    and what the routine has no business with is as it was.
    """
    oam:bytes = oam_of(seed)

    held:bytes = table(run(sprites.build_function(), oam, lcdc))

    assert (held == model(oam, lcdc))


def test_every_sprite_is_hidden_at_the_start() -> None:
    """
    After the clear every entry is below the screen and the two bits are
    clear.
    """
    held:bytes = table(run(sprites.clear_function(), bytes(160), 0))
    expected:bytes = bytes((0, 0xF0, 0, 0)) * 128 + bytes(32)

    assert (held == expected)


def test_the_table_is_sent_whole_to_oam() -> None:
    """
    One DMA of 544 bytes from the table to the OAM's data register, with
    the OAM's address at 0.
    """
    running:Any = run(sprites.flush_function(), bytes(160), 0)
    seen:dict[int, int] = {
        place: value for kind, place, _, value in running.seen
        if ((kind == "write") and (place < WORK))
    }

    assert (seen[sprites.OAMADD] == 0)
    assert (seen[sprites.OAMADD + 1] == 0)
    assert (seen[0x004300] == 0)
    assert (seen[0x004301] == 0x04)
    source:int = (
        seen[0x004302] | (seen[0x004303] << 8) | (seen[0x004304] << 16)
    )

    assert (source == (0x7E0000 | sprites.BUFFER))
    assert ((seen[0x004305] | (seen[0x004306] << 8)) == 544)
    assert (seen[0x00420B] == 1)
