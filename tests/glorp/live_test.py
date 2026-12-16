"""
Tests for writing to a running PlayStation, on a trace of a MIPS.
"""

import pathlib
import random
import struct

import pytest

from .. import context
from . import (
    made_up,
    mips_trace,
)

from glorp import cli

glorp = context.glorp
live = glorp.psx.live
Address = glorp.address.Address
AddressRange = glorp.address.AddressRange

LOOP:int = 0x80100000
"""
The game's main loop.
"""

WORKER:int = 0x80110300
"""
A function it calls each time, which counts in s2 by one.
"""

FRAME_END:int = 0x80120500
"""
What it called where it now calls the stub.
"""

STUB:int = 0x80130600
"""
The parking stub, on lines of the cache that are nobody else's.
"""

MAILBOX:int = 0x80140000
"""
The mailbox.
"""

STACK_TOP:int = 0x801FFF00
"""
The top of the stack.
"""

GAME:str = f"""
def main_loop():
    label("again")
    asm.jal({WORKER:#x})
    asm.sll(reg.zero, reg.zero, 0)
    asm.jal({STUB:#x})
    asm.sll(reg.zero, reg.zero, 0)
    asm.j("again")
    asm.sll(reg.zero, reg.zero, 0)
"""
"""
The main loop, hooked.
"""

BY_ONE:str = """
def worker():
    asm.addiu(reg.s2, reg.s2, 1)
    asm.jr(reg.ra)
    asm.sll(reg.zero, reg.zero, 0)
"""
"""
The worker as it was.
"""

BY_HUNDRED:str = BY_ONE.replace(", 1)", ", 100)")
"""
The worker as it is to be.
"""

NOTHING:str = """
def frame_end():
    asm.jr(reg.ra)
    asm.sll(reg.zero, reg.zero, 0)
"""
"""
The end of a frame.
"""


class Host:
    """
    A transport to the trace, which runs on between each of its accesses.
    """

    def __init__(
        self,
        traced:mips_trace.Trace,
        seed:int=0,
        failing:frozenset[int]=frozenset(),
    ) -> None:
        """
        Make one.

        Args:
            traced: the trace
            seed: for how far it runs between accesses
            failing: which writes fail, counted from zero
        """
        self.is_atomic:bool = False
        self.traced:mips_trace.Trace = traced
        self._chance:random.Random = random.Random(seed)
        self._failing:frozenset[int] = failing
        self._writes:int = 0
        self.seen:list[tuple[int, bool]] = []

    def read(self, span:glorp.address.AddressRange) -> bytes:
        """
        Read after the game has run on a little.

        Args:
            span: what

        Returns:
            the bytes
        """
        self.traced.run(self._chance.randrange(0, 120))
        ret:bytes = self.traced.peek(span.start.offset, span.length)

        return ret

    def write(self, address:glorp.address.Address, data:bytes) -> None:
        """
        Write a word at a time, as the game runs on between them.

        Args:
            address: where
            data: what

        Raises:
            OSError: when this write is one that fails
        """
        number:int = self._writes
        self._writes += 1

        for at in range(0, len(data), 4):
            self.traced.run(self._chance.randrange(0, 60))

            if ((number in self._failing) and (at > 0)):
                raise OSError("a made-up failure")

            self.seen.append((address.offset + at, self.traced.interrupts))
            self.traced.poke(address.offset + at, data[at:at + 4])

        if ((number in self._failing) and (len(data) <= 4)):
            raise OSError("a made-up failure")

    def pause(self, seconds:float) -> None:
        """
        Wait by letting the game run.

        Args:
            seconds: how long, which the trace has no use for
        """
        self.traced.run(40)

def game() -> mips_trace.Trace:
    """
    Make the game, hooked and running.

    Returns:
        the trace
    """
    ret:mips_trace.Trace = mips_trace.Trace(LOOP, STACK_TOP - 0x20)
    source:str = live.park_source(
        Address("psx", None, MAILBOX),
        Address("psx", None, FRAME_END),
    )

    for start, text in (
        (LOOP, GAME),
        (WORKER, BY_ONE),
        (FRAME_END, NOTHING),
        (STUB, source),
    ):
        ret.poke(start, made_up.assembled(text, start))

    ret.run(500)

    return ret

def parking() -> dict:
    """
    Say where the stub is.

    Returns:
        the parking
    """
    ret:dict = live.Parking(
        mailbox=Address("psx", None, MAILBOX),
        stub=AddressRange(Address("psx", None, STUB), STUB + 0x180),
        stack_top=STACK_TOP,
    )

    return ret

def change(start:int, expected:bytes, code:bytes) -> dict:
    """
    Make one change of code.

    Args:
        start: where
        expected: what is there
        code: what is to be

    Returns:
        the change
    """
    ret:dict = live.Change(
        span=AddressRange(Address("psx", None, start), start + len(code)),
        expected=expected,
        code=code,
        is_code=True,
    )

    return ret

def worker_change() -> dict:
    """
    Make the change to the worker.

    Returns:
        it
    """
    ret:dict = change(
        WORKER,
        made_up.assembled(BY_ONE, WORKER),
        made_up.assembled(BY_HUNDRED, WORKER),
    )

    return ret

def gained(traced:mips_trace.Trace) -> int:
    """
    Find what one turn of the loop adds.

    Args:
        traced: the trace

    Returns:
        how much s2 gained
    """
    while (traced.pc != LOOP):
        traced.step()

    before:int = traced.registers[18]
    traced.step()

    while (traced.pc != LOOP):
        traced.step()

    ret:int = traced.registers[18] - before

    return ret

def test_write_without_flush_runs_old_code() -> None:
    """
    This is the problem. If the trace did not show it the rest would prove
    nothing.
    """
    traced:mips_trace.Trace = game()

    traced.poke(WORKER, made_up.assembled(BY_HUNDRED, WORKER))

    assert (gained(traced) == 1)

@pytest.mark.parametrize("seed", range(40))
def test_parked_write_runs_new_code(seed:int) -> None:
    """
    Whatever the interleaving, the code is written while it cannot run.
    """
    traced:mips_trace.Trace = game()
    host:Host = Host(traced, seed)

    live.write(host, parking(), [worker_change()], 7, host.pause)

    assert (gained(traced) == 100)
    assert (traced.flushes == 1)
    assert (traced.unsafe_flushes == 0)
    assert (traced.interrupts)

    for address, interrupts in host.seen:
        if (address < MAILBOX):
            assert (not interrupts)

def test_stub_leaves_every_register() -> None:
    """
    The game cannot tell, though FlushCache leaves junk.
    """
    traced:mips_trace.Trace = game()

    while (traced.pc != STUB):
        traced.step()

    before:list[int] = [0] + [0x01010101 * number for number in range(1, 32)]
    before[29] = STACK_TOP - 0x20
    traced.registers[:] = before
    traced.hi = 0x12345678
    traced.lo = 0x9ABCDEF0
    traced.poke(MAILBOX, struct.pack("<I", 9))
    traced.run(300)

    assert (traced.word(MAILBOX + live.PARKED) == 9)

    traced.poke(MAILBOX, bytes(4))

    while (traced.pc != FRAME_END):
        traced.step()

    assert (traced.registers == before)
    assert ((traced.hi, traced.lo) == (0x12345678, 0x9ABCDEF0))
    assert (traced.flushes == 1)

def test_another_overlay_is_refused() -> None:
    """
    What is expected not being there writes nothing and lets the game go.
    """
    traced:mips_trace.Trace = game()
    host:Host = Host(traced)
    wrong:dict = worker_change()
    wrong["expected"] = bytes(len(wrong["code"]))

    with pytest.raises(ValueError, match="overlay"):
        live.write(host, parking(), [wrong], 3, host.pause)

    traced.run(500)

    assert (gained(traced) == 1)
    assert (traced.interrupts)

def test_code_in_use_is_refused() -> None:
    """
    The main loop is returned into, which the stack shows.
    """
    traced:mips_trace.Trace = game()
    host:Host = Host(traced)
    was:bytes = made_up.assembled(GAME, LOOP)

    with pytest.raises(ValueError, match="in use"):
        live.write(host, parking(), [change(LOOP, was, was)], 3, host.pause)

@pytest.mark.parametrize("start", [MAILBOX, STUB, STUB - 0x80000000])
def test_stub_is_never_written(start:int) -> None:
    """
    Not by a mirror of it either.
    """
    host:Host = Host(game())

    with pytest.raises(ValueError, match="stub"):
        live.write(
            host,
            parking(),
            [change(start, bytes(4), bytes(4))],
            3,
            host.pause,
        )

    assert (host.seen == [])

def test_failed_write_is_put_back() -> None:
    """
    Half written is never let go.
    """
    traced:mips_trace.Trace = game()
    host:Host = Host(traced, failing=frozenset((1,)))

    with pytest.raises(OSError, match="put back"):
        live.write(host, parking(), [worker_change()], 3, host.pause)

    traced.run(500)

    assert (gained(traced) == 1)
    assert (traced.interrupts)

def test_failed_put_back_stays_parked() -> None:
    """
    Stopped is better than half written.
    """
    traced:mips_trace.Trace = game()
    host:Host = Host(traced, failing=frozenset((1, 2)))

    with pytest.raises(RuntimeError, match="left parked"):
        live.write(host, parking(), [worker_change()], 3, host.pause)

    traced.fetched.clear()
    traced.run(1000)

    assert ((WORKER & mips_trace.PHYSICAL) not in traced.fetched)
    assert (not traced.interrupts)

def test_game_that_never_parks_is_left_alone() -> None:
    """
    No stub, no write.
    """
    traced:mips_trace.Trace = game()
    traced.poke(LOOP + 8, made_up.assembled(
        f"def f():\n    asm.jal({FRAME_END:#x})\n" +
        "    asm.sll(reg.zero, reg.zero, 0)\n",
        LOOP + 8,
    ))

    # The hook is cached, so it is started again with the cache empty.
    cold:mips_trace.Trace = mips_trace.Trace(LOOP, STACK_TOP - 0x20)
    cold.ram[:] = traced.ram
    host:Host = Host(cold)

    with pytest.raises(TimeoutError, match="nothing was written"):
        live.write(host, parking(), [worker_change()], 3, host.pause, 30)

    assert (gained(cold) == 1)
    assert (cold.word(MAILBOX) == 0)

def test_patched_file_runs(tmp_path:pathlib.Path) -> None:
    """
    A hand-written body, put in by the command, runs on the trace.
    """
    game_file:pathlib.Path = made_up.written(tmp_path)
    plan:pathlib.Path = made_up.patch_file(
        tmp_path,
        "a.yaml",
        "    - {name: larger, what: 'main::second', to: 'better::larger'}\n",
    )
    out:pathlib.Path = tmp_path / "out"

    cli.main([
        "apply", str(plan), "-g", str(game_file), "-o", str(out),
    ])

    traced:mips_trace.Trace = mips_trace.Trace(
        made_up.LOAD + 0x10,
        STACK_TOP,
    )
    traced.poke(made_up.LOAD, (out / "GAME.EXE").read_bytes()[0x800:])
    traced.registers[31] = LOOP + 0x8000

    while (traced.pc != LOOP + 0x8000):
        traced.step()

    assert (traced.registers[2] == 7 + 3)
