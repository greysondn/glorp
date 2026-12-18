"""
Tests of the sound driver's upload (M7c, step 12): the routine is run on the
65816 trace against a model of the sound chip's boot ROM, which takes blocks
over the four ports as its documentation says, and what the chip's memory
holds, where it is told to run, and the pump's counter are looked at.

Every address and byte is invented.
"""

import random
from typing import Any

import pytest

from ... import context
from .. import w65816_trace as trace

glorp = context.glorp
Address = glorp.address.Address
sound = glorp.gbc.sound
upload = glorp.gbc.upload

START:int = 0xC01000
"""
Where the routine is laid out.
"""

TABLE:int = 0xC10000
"""
Where the table of blocks is.
"""

DATA:int = 0xC20000
"""
Where the blocks' bytes are.
"""

WORK:int = 0x7E0000
"""
Where bank 0x7E is on the bus.
"""

PORTS:tuple[int, ...] = (
    sound.APUIO0, sound.APUIO1, sound.APUIO2, upload.APUIO3,
)
"""
The four ports.
"""


class Ipl:
    """
    The chip's boot ROM, as far as the main CPU can tell: it says 0xAA and
    0xBB, takes a kick, then bytes in order each echoed, and a new kick or a
    run in place of a byte.
    """

    def __init__(self) -> None:
        """
        Make one that is ready.
        """
        self.memory:dict[int, int] = {}
        self.entry:int|None = None
        self.kicks:list[int] = []
        self.out:dict[int, int] = {0: 0xAA, 1: 0xBB}
        self.expected:int|None = None
        self.address:int = 0
        self.last:int = 0

    def write(self, port:int, value:int, ports:dict[int, int]) -> None:
        """
        Take a write to a port the chip reads.

        Args:
            port: 0 to 3
            value: the byte
            ports: what the CPU has written to each, including this
        """
        if (port != 0):
            pass
        elif (self.expected is not None and value == self.expected):
            self.memory[self.address] = ports[1]
            self.address = (self.address + 1) & 0xFFFF
            self.expected = (self.expected + 1) & 0xFF
            self.out[0] = value
        elif ((self.expected is None) and (value != 0xCC)):
            pass
        elif (ports[1] != 0):
            assert (value != 0)
            self.kicks.append(value)
            self.address = ports[2] | (ports[3] << 8)
            self.expected = 0
            self.out[0] = value
        else:
            self.entry = ports[2] | (ports[3] << 8)
            self.out[0] = ports[2]
            self.expected = None


def run(
    blocks:list[tuple[int, bytes]],
    entry:int,
    hold:bool=True,
) -> tuple[Any, Ipl]:
    """
    Run the upload of blocks, then the chip as a driver.

    Args:
        blocks: where each goes in the chip's memory, and its bytes
        entry: the driver's start
        hold: whether to write a table at all, else the first row is the end

    Returns:
        the trace and the chip
    """
    target:Any = glorp.snes.platform.Platform().instruction_set
    layout:Any = glorp.layout.Layout([target])
    layout.add(
        upload.function(TABLE),
        Address("snes", None, START),
        entry={"m": 1, "x": 1},
    )
    code:bytes = layout.build()[0]["code"]
    running:Any = trace.Trace(START, 0x1FFF, lambda a: a & 0xFFFFFF)
    running.poke(START, code)
    running.db = 0x7E
    running.set_status(trace.M | trace.X)
    running.poke(WORK, bytes(0x1000))
    running.poke(WORK + 0xF0, bytes(16))

    table:bytearray = bytearray()
    where:int = DATA

    for address, held in blocks:
        running.poke(where, held)
        table += where.to_bytes(3, "little")
        table += address.to_bytes(2, "little")
        table += len(held).to_bytes(2, "little")
        where += len(held)

    table += bytes(7)

    if (hold):
        table += entry.to_bytes(2, "little")

    running.poke(TABLE, bytes(table))
    chip:Ipl = Ipl()
    ports:dict[int, int] = {0: 0, 1: 0, 2: 0, 3: 0}

    for number, place in enumerate(PORTS):
        running.poke(place, bytes((chip.out.get(number, 0),)))

    end:int = START + len(code)
    running.push(end - 1, 2)

    for _ in range(2000000):
        if (running.pc == end):
            break

        before:int = len(running.seen)
        running.step()

        for kind, place, _, value in running.seen[before:]:
            if ((kind == "write") and (place in PORTS)):
                port:int = PORTS.index(place)
                ports[port] = value
                chip.write(port, value, ports)
                running.poke(PORTS[0], bytes((chip.out[0],)))
                running.poke(PORTS[1], bytes((chip.out.get(1, 0),)))

        del running.seen[:]

    assert (running.pc == end)

    return (running, chip)


def test_blocks_arrive_where_they_are_told_and_the_driver_is_run() -> None:
    """
    Three blocks, one of them over 256 bytes so the index wraps, land at
    their addresses in the chip's memory; the chip is told to run at the
    entry; and the pump's counter is the entry's low byte.
    """
    random_:random.Random = random.Random(5)
    blocks:list[tuple[int, bytes]] = [
        (0x0200, bytes(random_.randrange(256) for _ in range(5))),
        (0x1000, bytes(random_.randrange(256) for _ in range(700))),
        (0x8000, bytes(random_.randrange(256) for _ in range(1))),
    ]
    running, chip = run(blocks, 0x1234)

    for address, held in blocks:
        assert (
            bytes(chip.memory[address + number] for number in range(len(held)))
            == held
        )

    assert (len(chip.memory) == sum(len(held) for _, held in blocks))
    assert (chip.entry == 0x1234)
    assert (running.peek(WORK + sound.COUNTER, 1) == 0x34)
    assert (chip.kicks[0] == 0xCC)
    assert (len(chip.kicks) == 3)


@pytest.mark.parametrize("size", [1, 2, 253, 254, 255, 256, 257, 510])
def test_a_kick_is_never_the_next_index_and_never_zero(size:int) -> None:
    """
    Whatever a block's size, after it the next kick is two past the last
    index and not 0, so the chip takes it as a block and not as a byte.
    """
    blocks:list[tuple[int, bytes]] = [
        (0x0300, bytes(range(256)) * 2),
        (0x0900, b"\x11" * size),
        (0x0A00, b"\x22\x33"),
    ]
    blocks[0] = (0x0300, blocks[0][1][:size])
    _, chip = run(blocks, 0x0400)

    assert (chip.memory[0x0900] == 0x11)
    assert (chip.memory[0x0A00] == 0x22)
    assert (chip.memory[0x0A01] == 0x33)
    assert (all(kick != 0 for kick in chip.kicks))
    assert (chip.kicks[1] == (((size & 0xFF) + 2) & 0xFF or 1))


def test_a_table_with_no_blocks_leaves_the_chip_alone() -> None:
    """
    Nothing is written to the ports, no counter is set, and the routine's
    bytes in the direct page are clear.
    """
    running, chip = run([], 0x1234, False)

    assert (chip.memory == {})
    assert (chip.entry is None)
    assert (running.peek(WORK + sound.COUNTER, 1) == 0)
    assert (running.peek(WORK + 0xF0, 12) == 0)


def test_the_routines_scratch_is_clear_afterwards() -> None:
    """
    The direct page's top bytes are as the program expects them, zero.
    """
    running, _ = run([(0x0200, b"\x01\x02")], 0x1234)

    assert (running.peek(WORK + 0xF0, 12) == 0)
