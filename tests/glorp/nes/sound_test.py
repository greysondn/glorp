"""
Tests of the transport of a translated NES program's sound (M7b, step 7a): the
sound register shims that queue a write, the IRQ that sends them on to the
sound chip, and the boot's upload of the chip's driver over its boot ROM's
protocol, which a model of that protocol answers.
"""

import pathlib
import shutil
from typing import Any

import pytest

from ... import context
from .. import w65816_trace
from .shims_test import (
    built,
    call,
    machine,
    registers,
    state,
)

glorp = context.glorp

Trace = w65816_trace.Trace

RING_REGISTERS:int = 0x0A00
RING_VALUES:int = 0x0B00
"""
Where the ring of waiting writes is.
"""

PORTS:int = 0x2140
"""
The sound chip's ports, 4 bytes.
"""

REGISTERS:dict[str, int] = {
    "sq1_vol": 0x00,
    "sq2_hi": 0x07,
    "tri_lo": 0x0A,
    "noise_hi": 0x0F,
    "dmc_raw": 0x11,
    "snd_chn": 0x15,
    "joy2": 0x17,
}
"""
Some of the sound registers, by the number the chip is sent.
"""

@pytest.mark.parametrize(("register", "number"), REGISTERS.items())
@pytest.mark.parametrize(("form", "source"), [
    ("sta", "a"),
    ("stx", "x"),
    ("sty", "y"),
])
def test_a_sound_write_waits_in_the_ring(
    register:str,
    number:int,
    form:str,
    source:str,
) -> None:
    """
    A store to a sound register queues its register and the value, moves
    the ring on, turns the IRQ on, and keeps what the caller has.
    """
    trace:Trace = machine()
    trace.a, trace.x, trace.y = 0x11, 0x22, 0x33
    setattr(trace, source, 0x5C)
    trace.p |= w65816_trace.C
    trace.poke(0x0830, b"\x05")
    before:tuple[int, ...] = registers(trace)
    written:list[tuple[int, int]] = call(trace, f"nes_{register}_{form}")

    assert (registers(trace) == before)
    assert (trace.peek(RING_REGISTERS + 5, 1) == number)
    assert (trace.peek(RING_VALUES + 5, 1) == 0x5C)
    assert (state(trace, "nes_apu_write") == 6)
    assert (written == [(0x4200, 0x11)])

def test_an_indexed_sound_write_adds_x_to_the_register() -> None:
    """
    sta $4000,x queues the register 0 + X.
    """
    trace:Trace = machine()
    trace.a, trace.x = 0x44, 0x02
    before:tuple[int, ...] = registers(trace)
    call(trace, "nes_sq1_vol_sta_x")

    assert (registers(trace) == before)
    assert (trace.peek(RING_REGISTERS, 1) == 0x02)
    assert (trace.peek(RING_VALUES, 1) == 0x44)

def test_the_wake_keeps_ppuctrls_nmi() -> None:
    """
    The IRQ's bit is added to the pad's and PPUCTRL's NMI bit.
    """
    trace:Trace = machine()
    trace.poke(0x0800, b"\x80")
    trace.a = 0x01
    written:list[tuple[int, int]] = call(trace, "nes_sq1_vol_sta")

    assert (written == [(0x4200, 0x91)])

def irq(trace:Trace, timer:bool) -> list[tuple[int, int]]:
    """
    Take an IRQ, as the SNES does in emulation mode, and run to the return.

    Args:
        trace: the processor
        timer: whether the timer's flag is set, as it is for the shims' IRQ

    Returns:
        the registers it wrote, in order
    """
    _, addresses = built()
    trace.poke(0x4211, bytes((0x80 if timer else 0x00,)))
    trace.push(0x1234, 2)
    trace.push(trace.p, 1)
    trace.pc = addresses["nes_irq"] & 0xFFFF
    trace.seen = []
    trace.run(0x1234)
    ret:list[tuple[int, int]] = []

    for kind, address, _, value in trace.seen:
        if ((kind == "write") and (0x2100 <= address < 0x4400)):
            ret.append((address, value))

    return ret

def test_the_irq_sends_one_write_when_the_chip_has_taken_the_last() -> None:
    """
    It sends the next write and its counter, once, and not another until the
    chip answers with the counter. It waits for nothing.
    """
    trace:Trace = machine()
    trace.a, trace.x, trace.y = 0x11, 0x22, 0x33
    trace.poke(RING_REGISTERS, bytes((0x03, 0x04)))
    trace.poke(RING_VALUES, bytes((0xAA, 0xBB)))
    trace.poke(0x0830, b"\x02\x00\x40\x10")
    trace.poke(PORTS, b"\x40")
    before:tuple[int, ...] = registers(trace)

    assert (irq(trace, True) == [
        (0x2140, 0x03),
        (0x2141, 0xAA),
        (0x2142, 0x41),
    ])
    assert (registers(trace) == before)
    assert (state(trace, "nes_apu_read") == 1)

    # The chip has not answered.
    assert (irq(trace, True) == [])
    trace.poke(PORTS, b"\x41")

    assert (irq(trace, True) == [
        (0x2140, 0x04),
        (0x2141, 0xBB),
        (0x2142, 0x42),
    ])
    assert (state(trace, "nes_apu_read") == 2)

def test_the_irq_turns_itself_off_when_nothing_waits() -> None:
    """
    With the ring empty it writes NMITIMEN without the IRQ's bit, and
    PPUCTRL's NMI bit stays.
    """
    trace:Trace = machine()
    trace.poke(0x0800, b"\x80")
    trace.poke(0x0830, b"\x07\x07\x00\x10")

    assert (irq(trace, True) == [(0x4200, 0x81)])
    assert (state(trace, "nes_irq_bits") == 0)

def test_an_irq_that_is_not_the_timers_goes_to_the_program() -> None:
    """
    A brk is the program's IRQ, entered with A as it was.
    """
    trace:Trace = machine()
    trace.a = 0x77
    trace.poke(0x0816, bytes.fromhex("34c201"))
    _, addresses = built()
    trace.poke(0x4211, b"\x00")
    trace.push(0x1234, 2)
    trace.push(trace.p, 1)
    trace.pc = addresses["nes_irq"] & 0xFFFF
    trace.run(0x01C234)

    assert (trace.a & 0xFF == 0x77)


class Ipl(Trace):
    """
    A processor with the sound chip's boot ROM answering on its ports.
    """

    def __init__(self, *arguments, **keywords) -> None:
        """
        Start with the chip ready.
        """
        super().__init__(*arguments, **keywords)
        self.armed:bool = False
        self.sent:dict[int, int] = {}
        self.chip:list[int] = [0xAA, 0xBB, 0, 0]
        self.address:int|None = None
        self.next:int = 0
        self.ram:dict[int, int] = {}
        self.entry:int|None = None

    def poke(self, address:int, held:bytes) -> None:
        """
        Put bytes in memory, and answer what the CPU writes to the ports.

        Args:
            address: where
            held: the bytes
        """
        for place, byte in enumerate(held):
            port:int = self.bus(address + place) - PORTS

            if ((self.armed) and (0 <= port < 4)):
                self.sent[port] = byte

                if (port == 0):
                    self._answer(byte)
            else:
                super().poke(address + place, bytes((byte,)))

    def _answer(self, value:int) -> None:
        """
        React to a write to port 0, as the boot ROM does.

        Args:
            value: what was written
        """
        data:int = self.sent.get(1, 0)
        target:int = self.sent.get(2, 0) | (self.sent.get(3, 0) << 8)

        if (self.address is not None and value == self.next):
            self.ram[self.address] = data
            self.address += 1
            self.next = (self.next + 1) & 0xFF
            self.chip[0] = value
        elif (data == 0 and self.address is not None):
            self.entry = target
            self.address = None
            self.chip[0] = value
        else:
            self.address = target
            self.next = 0
            self.chip[0] = value

        for number, held in enumerate(self.chip):
            self.memory[self.bus(PORTS + number)] = held

def test_boot_uploads_the_sound_driver_over_the_boot_protocol() -> None:
    """
    Two blocks of a made-up driver, a long one and a short one, reach the
    chip's RAM where they say, the chip is started at the entry, and the
    first command's counter is the entry's low byte.
    """
    image, addresses = built()
    trace:Ipl = Ipl(
        0x01C000,
        0x1FF,
        bus=w65816_trace.hirom_spot,
        emulation=True,
    )
    trace.poke(0xC00000, image)
    trace.poke(0x7E0000, bytes(0x2000))
    trace.poke(0x2100, bytes(0x100))
    trace.poke(0x4200, bytes(0x20))
    first:bytes = bytes((n * 7) & 0xFF for n in range(300))
    second:bytes = bytes((0x10, 0x20, 0x30, 0x40, 0x50))
    trace.poke(0xC03000, first)
    trace.poke(0xC03200, second)
    trace.poke(0xC02000, bytes.fromhex(
        "0030c0" "0002" "2c01"
        "0032c0" "0010" "0500"
        "000000" "0000" "0000"
    ))
    trace.poke(0xC02040, bytes.fromhex("0002"))
    trace.memory[trace.bus(PORTS)] = 0xAA
    trace.memory[trace.bus(PORTS + 1)] = 0xBB
    trace.armed = True
    trace.db = 0
    trace.pc = addresses["nes_spc_upload"] & 0xFFFF
    trace.push(0x1233, 2)
    trace.run(0x1234, most=200000)

    assert (all(trace.ram[0x200 + n] == first[n] for n in range(300)))
    assert (all(trace.ram[0x1000 + n] == second[n] for n in range(5)))
    assert (trace.entry == 0x0200)
    assert (state(trace, "nes_apu_seq") == 0x00)

def test_boot_uploads_nothing_when_there_is_no_driver() -> None:
    """
    An empty table leaves the chip alone, and does not wait for it.
    """
    _, addresses = built()
    trace:Ipl = Ipl(
        0x01C000,
        0x1FF,
        bus=w65816_trace.hirom_spot,
        emulation=True,
    )
    image, _ = built()
    trace.poke(0xC00000, image)
    trace.poke(0x7E0000, bytes(0x2000))
    trace.armed = True
    trace.db = 0
    trace.pc = addresses["nes_spc_upload"] & 0xFFFF
    trace.push(0x1233, 2)
    trace.run(0x1234, most=1000)

    assert (trace.sent == {})

DRIVER:pathlib.Path = (
    pathlib.Path(__file__).resolve().parents[3] / "examples" / "snesai" /
    "nes_sound"
)
"""
snesai's NES sound driver, written in glorp (M6c), as a project of made
sound RAM.
"""

DRIVER_STARTS:tuple[int, ...] = (0x0200, 0x0E00, 0x1000)
"""
Where the driver's three blocks start in the chip's RAM: the code, the small
tables, and the big tables with the samples.
"""

DRIVER_ENTRY:int = 0x0200 + 24
"""
Where the chip is started: past the 24 bytes of sample directory.
"""

def driver_blocks() -> list[tuple[int, bytes]]:
    """
    Build the driver in made sound RAM and cut it into the blocks that a
    boot uploads, each from its start to the end of what was written before
    the next.

    Returns:
        each block as (address in the chip's RAM, bytes)
    """
    analysis:Any = glorp.analysis.Analysis(DRIVER / "project.yaml", [])

    assert (analysis.project.warnings == [])

    ram:bytearray = bytearray(0x10000)
    ends:list[int] = list(DRIVER_STARTS)

    for run in analysis.build()["ram"]:
        ram[run.offset:run.offset + len(run.data)] = run.data

        for number, start in enumerate(DRIVER_STARTS):
            last:int = (
                DRIVER_STARTS[number + 1]
                if (number + 1 < len(DRIVER_STARTS)) else 0x10000
            )

            if (start <= run.offset < last):
                ends[number] = max(ends[number], run.offset + len(run.data))

    ret:list[tuple[int, bytes]] = [
        (start, bytes(ram[start:ends[number]]))
        for number, start in enumerate(DRIVER_STARTS)
    ]

    return ret

def test_boot_uploads_snesais_real_driver() -> None:
    """
    The NES driver of snesai, built by glorp as made sound RAM and cut into
    its three blocks, is put in a translated program's image, and the boot
    uploads every byte of it to the chip's RAM where it was built, and
    starts the chip at the driver's entry. This is M7b's whole path for the
    sound, from the driver's source to the chip, on the trace.
    """
    image, addresses = built()
    blocks:list[tuple[int, bytes]] = driver_blocks()
    held:bytearray = bytearray()
    table:bytearray = bytearray()

    for chip, data in blocks:
        source:int = 0xC03000 + len(held)

        table += bytes((
            source & 0xFF, (source >> 8) & 0xFF, source >> 16,
            chip & 0xFF, chip >> 8,
            len(data) & 0xFF, len(data) >> 8,
        ))
        held += data

    table += bytes(7)

    assert (len(table) <= 0x40)
    assert (0xC03000 + len(held) < 0xC08000)

    trace:Ipl = Ipl(
        0x01C000,
        0x1FF,
        bus=w65816_trace.hirom_spot,
        emulation=True,
    )
    trace.poke(0xC00000, image)
    trace.poke(0x7E0000, bytes(0x2000))
    trace.poke(0x2100, bytes(0x100))
    trace.poke(0x4200, bytes(0x20))
    trace.poke(0xC03000, bytes(held))
    trace.poke(0xC02000, bytes(table))
    trace.poke(0xC02040, DRIVER_ENTRY.to_bytes(2, "little"))
    trace.memory[trace.bus(PORTS)] = 0xAA
    trace.memory[trace.bus(PORTS + 1)] = 0xBB
    trace.armed = True
    trace.db = 0
    trace.pc = addresses["nes_spc_upload"] & 0xFFFF
    trace.push(0x1233, 2)
    trace.run(0x1234, most=2000000)

    for chip, data in blocks:
        for number, byte in enumerate(data):
            assert (trace.ram[chip + number] == byte), hex(chip + number)

    assert (sum(len(data) for _, data in blocks) == len(trace.ram))
    assert (trace.entry == DRIVER_ENTRY)
