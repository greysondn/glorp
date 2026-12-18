"""
Tests of the Game Boy's sound registers on the SNES (M7c, step 12): a write
is queued in the ring with its register and value and kept where a read
finds it, a read has the bits the hardware reads as 1, a full ring drops the
write, and the IRQ is turned on.

Every address and byte is invented.
"""

import random
from typing import Any

import pytest

from ... import context
from .. import w65816_trace as trace

glorp = context.glorp
Address = glorp.address.Address
access = glorp.gbc.access
sound = glorp.gbc.sound

START:int = 0xC01000
"""
Where the routines are laid out, each 0x80 on.
"""

WORK:int = 0x7E0000
"""
Where bank 0x7E is on the bus.
"""


class Chip:
    """
    The routines on a trace, to call by name.
    """

    def __init__(self) -> None:
        """
        Lay every routine out and make the trace.
        """
        target:Any = glorp.snes.platform.Platform().instruction_set
        layout:Any = glorp.layout.Layout([target])
        functions:list[Any] = sound.all_functions()
        self.start:dict[str, int] = {}
        self.length:dict[str, int] = {}
        self.running:Any = trace.Trace(START, 0x1FFF, trace.hirom_spot)

        for number, function in enumerate(functions):
            self.start[function.name] = START + (number * 0x80)
            layout.add(
                function,
                Address("snes", None, self.start[function.name]),
                entry={"m": 1, "x": 1},
            )

        for function, built in zip(functions, layout.build()):
            self.length[function.name] = len(built["code"])
            self.running.poke(self.start[function.name], built["code"])

        self.running.poke(WORK + 0x0800, bytes(0x800))
        self.running.poke(WORK + sound.REGISTERS, bytes(0x200))
        self.running.poke(WORK + 0xFF00, bytes(0x100))
        self.running.db = 0x7E
        self.running.set_status(trace.M | trace.X)

    def call(self, name:str, a:int=0) -> int:
        """
        Call a routine, keeping Y.

        Args:
            name: which
            a: A

        Returns:
            A after it
        """
        running:Any = self.running
        running.a = a
        running.y = 0x5A
        running.pc = self.start[name]
        end:int = self.start[name] + self.length[name]
        running.push(end - 1, 2)
        running.run(end)

        assert (running.y == 0x5A)

        return running.a & 0xFF

    def ring(self) -> list[tuple[int, int]]:
        """
        Read what is queued.

        Returns:
            the register and value of each entry from the read index to the
            write index
        """
        ret:list[tuple[int, int]] = []
        index:int = self.running.peek(WORK + sound.READ, 1)
        end:int = self.running.peek(WORK + sound.WRITE, 1)

        while (index != end):
            ret.append((
                self.running.peek(WORK + sound.REGISTERS + index, 1),
                self.running.peek(WORK + sound.VALUES + index, 1),
            ))
            index = (index + 1) & 0xFF

        return ret


USED:list[int] = [
    address for address in sound.addresses()
    if ((address & 0xFF) not in sound.UNUSED)
]
"""
The registers that have a channel behind them.
"""


@pytest.mark.parametrize("seed", range(8))
def test_a_write_is_queued_kept_and_turns_the_irq_on(seed:int) -> None:
    """
    Each write in turn adds its register's low byte and its value to the
    ring, keeps the value at the register's address, keeps A and Y, and
    writes NMITIMEN with the IRQ on.
    """
    random_:random.Random = random.Random(seed)
    chip:Chip = Chip()
    expected:list[tuple[int, int]] = []

    for _ in range(40):
        address:int = random_.choice(USED)
        value:int = random_.randrange(256)
        name:str = f"gb_write_{access.register_name(address)}"

        assert (chip.call(name, value) == value)
        expected.append((address & 0xFF, value))
        assert (chip.running.peek(WORK + address, 1) == value)

    assert (chip.ring() == expected)
    assert (chip.running.peek(WORK + sound.INTERRUPTS, 1) == sound.WITH_IRQ)
    last:int = [
        value for kind, place, _, value in chip.running.seen
        if ((kind == "write") and (place == sound.NMITIMEN))
    ][-1]

    assert (last == sound.WITH_IRQ)


@pytest.mark.parametrize("address", range(0xFF10, 0xFF40))
def test_a_read_has_the_bits_the_hardware_reads_as_one(address:int) -> None:
    """
    What was written, with the register's bits that read 1 set, or 0xFF for
    an address no register has.
    """
    chip:Chip = Chip()
    register:str = access.register_name(address)
    ones:int = sound.ones_of(address)

    for value in (0x00, 0x5A, 0xFF):
        chip.running.poke(WORK + address, bytes((value,)))

        assert (chip.call(f"gb_read_{register}") == (value | ones))


def test_the_ones_are_the_documented_ones() -> None:
    """
    A few of the registers that read with bits set, from the hardware's
    documentation, and the wave RAM and unused places.
    """
    assert (sound.ones_of(0xFF10) == 0x80)
    assert (sound.ones_of(0xFF11) == 0x3F)
    assert (sound.ones_of(0xFF13) == 0xFF)
    assert (sound.ones_of(0xFF14) == 0xBF)
    assert (sound.ones_of(0xFF26) == 0x70)
    assert (sound.ones_of(0xFF15) == 0xFF)
    assert (sound.ones_of(0xFF2A) == 0xFF)
    assert (sound.ones_of(0xFF30) == 0x00)
    assert (sound.ones_of(0xFF3F) == 0x00)


@pytest.mark.parametrize("address", [0xFF15, 0xFF1F, 0xFF27, 0xFF2F])
def test_a_register_that_is_not_there_takes_no_write(address:int) -> None:
    """
    Nothing is queued, nothing is kept, and A is as it was.
    """
    chip:Chip = Chip()
    name:str = f"gb_write_{access.register_name(address)}"

    assert (chip.call(name, 0x77) == 0x77)
    assert (chip.ring() == [])
    assert (chip.running.peek(WORK + address, 1) == 0)


def test_a_full_ring_drops_the_write_and_counts_it() -> None:
    """
    With 255 entries waiting the ring is full, a 256th is not queued and
    does not move the write index, and the loss is counted; once the read
    index moves a write is taken again.
    """
    chip:Chip = Chip()

    for number in range(255):
        chip.call("gb_write_nr12", number)

    assert (len(chip.ring()) == 255)
    assert (chip.running.peek(WORK + sound.LOST, 1) == 0)

    chip.call("gb_write_nr12", 0xEE)

    assert (len(chip.ring()) == 255)
    assert (chip.running.peek(WORK + sound.LOST, 1) == 1)
    assert (chip.ring()[-1] == (0x12, 254))
    assert (chip.running.peek(WORK + 0xFF12, 1) == 0xEE)

    chip.running.poke(WORK + sound.READ, bytes((1,)))
    chip.call("gb_write_nr12", 0xAB)

    assert (chip.ring()[-1] == (0x12, 0xAB))
    assert (len(chip.ring()) == 255)


def test_the_ring_wraps() -> None:
    """
    The indices go round the page, in order.
    """
    chip:Chip = Chip()
    expected:list[tuple[int, int]] = []

    for number in range(300):
        chip.call("gb_write_nr13", number & 0xFF)
        expected.append((0x13, number & 0xFF))

        if (number % 2):
            chip.running.poke(
                WORK + sound.READ,
                bytes(((chip.running.peek(WORK + sound.READ, 1) + 2) & 0xFF,)),
            )
            expected = expected[2:] if len(expected) >= 2 else []

    assert (chip.ring() == expected[-len(chip.ring()):])
    assert (chip.running.peek(WORK + sound.LOST, 1) == 0)


class Interrupt:
    """
    The IRQ's routine run as the chip would deliver it, with a model of the
    sound chip's four ports.
    """

    def __init__(self) -> None:
        """
        Make one with an empty ring and a chip that has answered.
        """
        self.chip:Chip = Chip()
        self.received:list[tuple[int, int, int]] = []
        self.written:list[tuple[int, int]] = []
        running:Any = self.chip.running
        running.poke(sound.APUIO0, bytes((0,)))
        running.poke(sound.APUIO1, bytes((0,)))
        running.poke(sound.APUIO2, bytes((0,)))
        running.poke(sound.TIMEUP, bytes((0x80,)))
        running.poke(sound.NMITIMEN, bytes((sound.NMI_AND_PAD,)))

    def queue(self, register:int, value:int) -> None:
        """
        Queue a write as the program would.

        Args:
            register: the register's low byte
            value: the byte
        """
        self.chip.call(f"gb_write_{access.register_name(0xFF00 | register)}",
                       value)

    def deliver(self, registers:dict[str, int]|None=None) -> Any:
        """
        Run one IRQ, from a frame pushed as the interrupt would.

        Args:
            registers: the interrupted code's a, x, y, d and db

        Returns:
            the trace afterwards
        """
        held:dict[str, int] = registers or {
            "a": 0x12, "x": 0x34, "y": 0x56, "d": 0x0000, "db": 0x7E,
        }
        running:Any = self.chip.running
        running.emulation = False
        running.set_status(trace.M | trace.X | trace.C)
        running.a = held["a"]
        running.x = held["x"]
        running.y = held["y"]
        running.d = held["d"]
        running.db = held["db"]
        self.s_before:int = running.s
        running.push(0xC1, 1)
        running.push(0x1234, 2)
        running.push(running.p, 1)
        running.pc = self.chip.start["gb_irq"]
        before:int = len(running.seen)
        running.run(0xC11234)
        self.written = [
            (place, value)
            for kind, place, _, value in running.seen[before:]
            if (kind == "write")
        ]
        self.reads:list[int] = [
            place for kind, place, _, _ in running.seen[before:]
            if (kind == "read")
        ]

        return running

    def sent(self) -> bool:
        """
        Say whether the last IRQ sent a command, and note it.

        Returns:
            whether it did
        """
        ports:dict[int, int] = dict(self.written)
        ret:bool = (sound.APUIO2 in ports)

        if (ret):
            self.received.append((
                ports[sound.APUIO0],
                ports[sound.APUIO1],
                ports[sound.APUIO2],
            ))

        return ret

    def answer(self) -> None:
        """
        Be the chip: take the command and answer with the counter.
        """
        running:Any = self.chip.running
        running.poke(
            sound.APUIO0,
            bytes((running.peek(sound.APUIO2, 1),)),
        )


def test_the_irq_sends_one_entry_when_the_chip_has_answered() -> None:
    """
    The register, the value and the counter after the last are written to
    the three ports, the read index moves one, and the registers, flags,
    stack, direct page and data bank are as they were.
    """
    interrupt:Interrupt = Interrupt()
    interrupt.queue(0x12, 0xF3)
    interrupt.queue(0x13, 0x44)
    held:dict[str, int] = {
        "a": 0x9A, "x": 0xBC, "y": 0xDE, "d": 0x1234, "db": 0xC0,
    }
    running:Any = interrupt.deliver(held)

    assert (interrupt.sent())
    assert (interrupt.received == [(0x12, 0xF3, 1)])
    assert (running.peek(WORK + sound.READ, 1) == 1)
    assert (running.peek(WORK + sound.COUNTER, 1) == 1)
    assert (running.a & 0xFF == held["a"])
    assert (running.x & 0xFF == held["x"])
    assert (running.y & 0xFF == held["y"])
    assert (running.d == held["d"])
    assert (running.db == held["db"])
    assert (running.s == interrupt.s_before)
    assert (running.has(trace.C))
    assert (sound.TIMEUP in interrupt.reads)


def test_the_irq_waits_for_the_chip_without_waiting() -> None:
    """
    With the last command not yet answered nothing is sent, the entry stays,
    and the IRQ returns at once; after the answer the next goes.
    """
    interrupt:Interrupt = Interrupt()
    interrupt.queue(0x12, 0xF3)
    interrupt.queue(0x13, 0x44)
    interrupt.deliver()
    assert (interrupt.sent())
    running:Any = interrupt.deliver()

    assert (not interrupt.sent())
    assert (running.peek(WORK + sound.READ, 1) == 1)

    interrupt.answer()
    interrupt.deliver()

    assert (interrupt.sent())
    assert (interrupt.received == [(0x12, 0xF3, 1), (0x13, 0x44, 2)])


def test_the_irq_turns_itself_off_when_the_ring_is_empty() -> None:
    """
    Nothing is sent, and NMITIMEN goes back to the vertical blank and the
    pads only.
    """
    interrupt:Interrupt = Interrupt()
    running:Any = interrupt.deliver()

    assert (not interrupt.sent())
    assert (interrupt.written == [
        (WORK + sound.INTERRUPTS, sound.NMI_AND_PAD),
        (sound.NMITIMEN, sound.NMI_AND_PAD),
    ])
    assert (running.peek(WORK + sound.INTERRUPTS, 1) == sound.NMI_AND_PAD)


def test_every_write_arrives_in_order_through_the_ring() -> None:
    """
    300 writes made as the program goes on, with an IRQ between, the chip
    answering at random, all reach the chip in the order made, each with
    the next counter, and the IRQ is off at the end.
    """
    random_:random.Random = random.Random(3)
    interrupt:Interrupt = Interrupt()
    made:list[tuple[int, int]] = []

    while (len(made) < 300):
        if (random_.random() < 0.5):
            register:int = random_.choice(USED) & 0xFF
            value:int = random_.randrange(256)
            interrupt.queue(register, value)
            made.append((register, value))

        interrupt.deliver()
        interrupt.sent()

        if (random_.random() < 0.7):
            interrupt.answer()

    for _ in range(1000):
        interrupt.answer()
        interrupt.deliver()
        interrupt.sent()

    assert ([(r, v) for r, v, _ in interrupt.received] == made)
    assert ([c for _, _, c in interrupt.received] == [
        (number + 1) & 0xFF for number in range(300)
    ])
    assert (
        interrupt.chip.running.peek(sound.NMITIMEN, 1) == sound.NMI_AND_PAD
    )
    assert (interrupt.chip.running.peek(WORK + sound.LOST, 1) == 0)


def test_the_pump_starts_from_what_the_chip_shows() -> None:
    """
    The counter is set to port 0's value, so a chip that shows 0x5C counts as
    having answered.
    """
    chip:Chip = Chip()
    lines:list[Any] = sound.initial()

    assert ([line[0] for line in lines] == ["lda", "sta"])
    assert (lines[0][2] == sound.APUIO0)
    assert (lines[1][2] == sound.COUNTER)
