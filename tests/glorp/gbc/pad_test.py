"""
Tests of the Game Boy's pad on the SNES (M7c, step 12): the routines for
reads and writes of P1, run on the 65816 trace against a model of what the
register reads, from every state of the SNES's pad.

Every address and byte is invented.
"""

from typing import Any

import pytest

from ... import context
from .. import w65816_trace as trace

glorp = context.glorp
Address = glorp.address.Address
pad = glorp.gbc.pad

START:int = 0xC0F000
"""
Where the routines are laid out.
"""

WORK:int = 0x7E0000
"""
Where bank 0x7E is on the bus.
"""

HEIGHT:int = 0x1FFF
"""
The stack.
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


def machine(code:bytes, a:int, chosen:int, low:int, high:int) -> Any:
    """
    Make a processor at a routine, with the SNES's pad and the halves chosen.

    Args:
        code: the routine's bytes
        a: A
        chosen: what was written to P1 before
        low: JOY1L
        high: JOY1H

    Returns:
        the trace, not yet run
    """
    ret:Any = trace.Trace(START, HEIGHT, trace.hirom_spot)
    ret.poke(START, code)
    ret.poke(WORK + pad.SELECT, bytes((chosen, 0, 0, 0)))
    ret.poke(pad.STATUS, bytes((0,)))
    ret.poke(pad.PAD_LOW, bytes((low,)))
    ret.poke(pad.PAD_HIGH, bytes((high,)))
    ret.db = 0x7E
    ret.a = a
    ret.y = 0x5A
    ret.set_status(trace.M | trace.X)
    ret.push(START + len(code) - 1, 2)

    return ret


def read(code:bytes, chosen:int, low:int, high:int) -> int:
    """
    Run a read of P1.

    Args:
        code: the read routine's bytes
        chosen: what the program wrote
        low: JOY1L
        high: JOY1H

    Returns:
        the byte it returned

    Raises:
        AssertionError: if Y was spoiled
    """
    running:Any = machine(code, 0, chosen, low, high)
    running.run(START + len(code))

    assert (running.y == 0x5A)

    return running.a


def model(chosen:int, buttons:set[str]) -> int:
    """
    Say what P1 reads, from the hardware's own description.

    Args:
        chosen: what was written
        buttons: the buttons that are down

    Returns:
        the byte
    """
    directions:list[str] = ["right", "left", "up", "down"]
    faces:list[str] = ["a", "b", "select", "start"]
    ret:int = 0xC0 | (chosen & 0x30)

    for bit in range(4):
        down:bool = False

        if (((chosen & 0x10) == 0) and (directions[bit] in buttons)):
            down = True

        if (((chosen & 0x20) == 0) and (faces[bit] in buttons)):
            down = True

        if (not down):
            ret |= 1 << bit

    return ret


def snes_pad(buttons:set[str]) -> tuple[int, int]:
    """
    Say what the SNES's pad registers hold for these buttons.

    Args:
        buttons: the ones that are down

    Returns:
        JOY1L and JOY1H
    """
    low:int = 0
    high:int = 0
    high_bits:dict[str, int] = {
        "b": 0x80, "select": 0x20, "start": 0x10,
        "up": 0x08, "down": 0x04, "left": 0x02, "right": 0x01,
    }

    if ("a" in buttons):
        low |= 0x80

    for name, bit in high_bits.items():
        if (name in buttons):
            high |= bit

    return (low, high)


NAMES:tuple[str, ...] = (
    "right", "left", "up", "down", "a", "b", "select", "start",
)
"""
The buttons the Game Boy has.
"""


@pytest.mark.parametrize("chosen", [0x00, 0x10, 0x20, 0x30, 0x3F, 0xFF])
@pytest.mark.parametrize("combination", range(256))
def test_a_read_is_what_the_register_reads(
    chosen:int,
    combination:int,
) -> None:
    """
    Every combination of the eight buttons, with every choice of half, reads
    as the register does.
    """
    buttons:set[str] = {
        name for number, name in enumerate(NAMES)
        if ((combination >> number) & 1)
    }
    low, high = snes_pad(buttons)
    code:bytes = laid_out(pad.read_function())

    assert (read(code, chosen & 0x30, low, high) == model(chosen, buttons))


def test_the_snes_buttons_the_game_boy_lacks_are_ignored() -> None:
    """
    X, Y, L, R and the low nibble of JOY1L change nothing.
    """
    code:bytes = laid_out(pad.read_function())

    assert (read(code, 0x00, 0x7F, 0x40) == 0xCF)


def test_a_write_keeps_the_halves_and_a() -> None:
    """
    A write keeps only bits 4 and 5, and gives back A and Y.
    """
    code:bytes = laid_out(pad.write_function())
    running:Any = machine(code, 0xEB, 0, 0, 0)
    running.run(START + len(code))

    assert (running.peek(WORK + pad.SELECT, 1) == 0x20)
    assert (running.a == 0xEB)
    assert (running.y == 0x5A)


def test_a_read_waits_for_the_snes_to_finish() -> None:
    """
    While the SNES reads its pads the read does not return.
    """
    code:bytes = laid_out(pad.read_function())
    running:Any = machine(code, 0, 0x10, 0, 0)
    running.poke(pad.STATUS, bytes((1,)))

    with pytest.raises(AssertionError, match="did not end"):
        running.run(START + len(code), 500)
