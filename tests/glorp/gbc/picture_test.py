"""
Tests of the Game Boy's picture registers on the SNES (M7c, step 12): the
routines that keep them, and the one that tells the SNES, from every
interesting state, against a model written from the registers' meanings.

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
picture = glorp.gbc.picture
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


def run(function:Any, held:dict[str, int], a:int=0, mode:int=0) -> Any:
    """
    Run a routine with the registers held as given.

    Args:
        function: the routine
        held: the registers' values, by name
        a: A
        mode: the byte that says how tiles are numbered

    Returns:
        the trace after it returned
    """
    code:bytes = laid_out(function)
    ret:Any = trace.Trace(START, 0x1FFF, trace.hirom_spot)
    ret.poke(START, code)
    ret.poke(WORK + picture.STATE, bytes(len(picture.REGISTERS) + 3))

    for name, value in held.items():
        ret.poke(WORK + picture.where(name), bytes((value,)))

    ret.poke(WORK + flush.TILE_MODE, bytes((mode,)))
    ret.poke(WORK + vram.DIRTY, bytes(vram.PAGES))
    ret.db = 0x7E
    ret.a = a
    ret.y = 0x5A
    ret.set_status(trace.M | trace.X)
    ret.push(START + len(code) - 1, 2)
    ret.run(START + len(code))

    return ret


def writes(running:Any) -> dict[int, list[int]]:
    """
    Gather what was written to each of the SNES's registers, in order.

    Args:
        running: the trace

    Returns:
        the bytes, by the place's address
    """
    ret:dict[int, list[int]] = {}

    for kind, place, _, value in running.seen:
        if ((kind == "write") and (place < WORK)):
            ret.setdefault(place, []).append(value)

    return ret


@pytest.mark.parametrize("name", picture.REGISTERS)
@pytest.mark.parametrize("value", [0x00, 0x5A, 0xFF])
def test_a_register_gives_back_what_was_written(
    name:str,
    value:int,
) -> None:
    """
    A write is kept, with A and Y as they were, and a read returns it.
    """
    written:Any = run(picture.write_function(name), {}, value)
    read:Any = run(picture.read_function(name), {name: value})

    assert (written.peek(WORK + picture.where(name), 1) == value)
    assert (written.a == value)
    assert (written.y == 0x5A)
    assert (read.a == value)


@pytest.mark.parametrize("lcdc", range(0, 256, 5))
@pytest.mark.parametrize("mode", [0, 1])
def test_lcdc_sets_the_tile_numbering_and_resends_the_maps(
    lcdc:int,
    mode:int,
) -> None:
    """
    The numbering follows bit 4, the maps are marked only when it changed,
    and the tile data never.
    """
    running:Any = run(picture.write_function("lcdc"), {}, lcdc, mode)
    wanted:int = int((lcdc & 0x10) == 0)
    marks:list[int] = [
        running.peek(WORK + vram.DIRTY + number, 1)
        for number in range(vram.PAGES)
    ]
    expected:list[int] = [0] * flush.TILE_PAGES + (
        [int(wanted != mode)] * flush.MAP_PAGES
    )

    assert (running.peek(WORK + flush.TILE_MODE, 1) == wanted)
    assert (marks == expected)
    assert (running.a == lcdc)


def grey(shade:int) -> int:
    """
    Say a shade's colour, from the shades' own description: white, and
    then a third, two thirds and all the way down to black, in 15 bits.

    Args:
        shade: 0 for white to 3 for black

    Returns:
        the colour
    """
    level:int = (3 - shade) * 10

    return level | (level << 5) | (level << 10)


def model(held:dict[str, int]) -> dict[int, list[int]]:
    """
    Say what the SNES should be written, by register.

    Args:
        held: the Game Boy's registers

    Returns:
        the bytes each should get, in order
    """
    lcdc:int = held["lcdc"]
    hofs:int = (held["scx"] - 48) & 0x3FF
    vofs:int = (held["scy"] - 40) & 0x3FF
    layers:int = 0

    if (lcdc & 1):
        layers |= 0x01

    if (lcdc & 2):
        layers |= 0x10

    if (lcdc & 0x20):
        layers |= 0x02

    maps:dict[bool, int] = {False: 0x10, True: 0x14}
    lit:dict[bool, int] = {False: 0x80, True: 0x0F}
    across:int = (-(held["wx"] + 41)) & 0x3FF
    down:int = (-(held["wy"] + 40)) & 0x3FF

    ret:dict[int, list[int]] = {
        picture.BG1HOFS: [hofs & 0xFF, hofs >> 8],
        picture.BG1VOFS: [vofs & 0xFF, vofs >> 8],
        picture.BG1SC: [maps[bool(lcdc & 8)]],
        picture.TM: [layers],
        picture.BG2SC: [maps[bool(lcdc & 0x40)]],
        picture.BG2HOFS: [across & 0xFF, across >> 8],
        picture.BG2VOFS: [down & 0xFF, down >> 8],
        picture.INIDISP: [lit[bool(lcdc & 0x80)]],
        picture.CGADD: [],
        picture.CGDATA: [],
        picture.OBSEL: [2],
    }

    for first, name in ((0, "bgp"), (128, "obp0"), (144, "obp1")):
        for number in range(4):
            word:int = grey((held[name] >> (number * 2)) & 3)
            ret[picture.CGADD].append(first + number)
            ret[picture.CGDATA] += [word & 0xFF, word >> 8]

    return ret


def states() -> list[dict[str, int]]:
    """
    Make the registers to try: each interesting edge on its own, and
    random ones.

    Returns:
        them
    """
    random_:random.Random = random.Random(7)
    ret:list[dict[str, int]] = []
    base:dict[str, int] = {
        "lcdc": 0x91, "scy": 0, "scx": 0, "bgp": 0xE4,
        "wy": 0, "wx": 0, "obp0": 0, "obp1": 0,
    }

    for scroll in (0, 1, 47, 48, 49, 0x7F, 0x80, 0xFF):
        ret.append({**base, "scx": scroll, "scy": scroll})
        ret.append({**base, "wx": scroll, "wy": scroll})

    for bit in range(8):
        ret.append({**base, "lcdc": 1 << bit})

    for _ in range(80):
        ret.append({name: random_.randrange(256) for name in base})

    return ret


@pytest.mark.parametrize("held", states())
def test_the_snes_is_told_what_the_registers_say(
    held:dict[str, int],
) -> None:
    """
    Each of the SNES's registers is written what the Game Boy's mean.
    """
    running:Any = run(picture.apply_function(), held)

    assert (writes(running) == model(held))
