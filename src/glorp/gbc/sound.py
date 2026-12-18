"""
The Game Boy's sound registers on the SNES (M7c, step 12): where a write
goes, and what a read gives. The sound itself is made by snesai's driver on
the SNES's sound chip (`examples/snesai/gb_sound`), which is sent each write
as it is made, by the transport that snesai's notes describe for the NES
and the Game Boy (docs/nes-sound-notes.md, "How a write travels"):

    translated code --gb_write_nr12--> ring (work RAM)
    ring --the IRQ, never waiting--> ports 0, 1, 2 --> the driver

A write to a register from 0xFF10 to 0xFF3F, the four channels' registers,
the master controls and the wave RAM, takes its register number (the low
byte) and its value and puts them at the end of a ring of 256 entries, in two
pages of work RAM, and turns the IRQ on: the IRQ that sends one entry a time,
and only when the chip has answered the one before (the next unit). The value
is also kept at the register's own address in bank 0x7E, as the rest of the
memory model has it, so that a read gives it back, with the bits the hardware
reads as 1 set.

The ring is the only thing the main code and the IRQ share, and each changes
one end: the main code the write index and the IRQ the read index. A write
to a full ring is dropped and counted (`LOST`), where the alternative is the
ring's two ends meeting, which sends 256 writes at once as if they were new.

Nothing reads the channels' status back: neither driver does that, so NR52's
channel bits read 0 and a program that waits for a channel to stop waits for
ever, and so does one that waits for a length to run out.

The registers between 0xFF10 and 0xFF3F that no channel has (0xFF15, 0xFF1F,
0xFF27 to 0xFF2F) take no write and read 0xFF.
"""

from glorp.gbc import (
    access,
    emit,
)
from glorp.lexparse.ast import ASTFunctionDef

FIRST:int = 0xFF10
"""
The first register the sound chip is told of.
"""

END:int = 0xFF40
"""
The address after the last, which is the end of the wave RAM.
"""

QUEUE_NAME:str = "gb_sound_queue"
"""
The routine each register's write calls, with the register in X.
"""

REGISTERS:int = 0x1000
"""
Where, in bank 0x7E, the ring's page of register numbers is.
"""

VALUES:int = 0x1100
"""
Where the page of values is.
"""

STATE:int = 0x08E0
"""
Where the ring's bytes are, in the memory the boot clears: the write index,
the read index, the number of the last command sent to the chip, what the
SNES's NMITIMEN holds (it cannot be read), the register being queued, and the
number of writes dropped.
"""

WRITE:int = STATE
"""
The write index.
"""

READ:int = STATE + 1
"""
The read index.
"""

COUNTER:int = STATE + 2
"""
The counter of the last command sent.
"""

INTERRUPTS:int = STATE + 3
"""
What NMITIMEN holds.
"""

PENDING:int = STATE + 4
"""
The register being put in the ring.
"""

LOST:int = STATE + 5
"""
How many writes were dropped for a full ring.
"""

NMITIMEN:int = 0x004200
"""
Bit 7 turns on the vertical blank's interrupt, bit 4 the IRQ at a point of
every line, and bit 0 the reading of the pads.
"""

NMI_AND_PAD:int = 0x81
"""
NMITIMEN with the vertical blank and the pads.
"""

WITH_IRQ:int = 0x91
"""
NMITIMEN with the IRQ as well.
"""

ONES:dict[int, int] = {
    0x10: 0x80, 0x11: 0x3F, 0x12: 0x00, 0x13: 0xFF, 0x14: 0xBF,
    0x15: 0xFF,
    0x16: 0x3F, 0x17: 0x00, 0x18: 0xFF, 0x19: 0xBF,
    0x1A: 0x7F, 0x1B: 0xFF, 0x1C: 0x9F, 0x1D: 0xFF, 0x1E: 0xBF,
    0x1F: 0xFF,
    0x20: 0xFF, 0x21: 0x00, 0x22: 0x00, 0x23: 0xBF,
    0x24: 0x00, 0x25: 0x00, 0x26: 0x70,
}
"""
The bits each register reads as 1 whatever was written, by the low byte of
its address, from the hardware's documentation. The registers from 0xFF27 to
0xFF2F are all 0xFF and the wave RAM has none.
"""

UNUSED:frozenset[int] = frozenset(
    (0x15, 0x1F, *range(0x27, 0x30))
)
"""
The low bytes of the addresses in the range that no register has.
"""


def addresses() -> list[int]:
    """
    List every address the sound chip is told of or that reads 0xFF here.

    Returns:
        the addresses from 0xFF10 to 0xFF3F
    """
    return list(range(FIRST, END))


def ones_of(address:int) -> int:
    """
    Say which bits a register reads as 1.

    Args:
        address: its address

    Returns:
        the bits
    """
    ret:int = ONES.get(address & 0xFF, 0x00)

    if ((address & 0xFF) in UNUSED):
        ret = 0xFF

    return ret


def queue_function() -> ASTFunctionDef:
    """
    Make the routine that queues a write, with the register's low byte in X
    and the value in A. It keeps the value at the register's address, puts
    the register and value at the end of the ring, and turns the IRQ on. A
    full ring drops the write. It keeps A and spoils X and the flags.

    Returns:
        the function
    """
    ret:ASTFunctionDef = emit.routine(QUEUE_NAME, [
        ("sta", "abs_x", 0xFF00),
        ("stx", "abs", PENDING),
        ("pha",),
        ("ldx", "abs", WRITE),
        ("inx",),
        ("cpx", "abs", READ),
        ("beq", "br", "full"),
        ("dex",),
        ("sta", "abs_x", VALUES),
        ("lda", "abs", PENDING),
        ("sta", "abs_x", REGISTERS),
        ("inx",),
        ("stx", "abs", WRITE),
        ("lda", "imm", WITH_IRQ),
        ("sta", "abs", INTERRUPTS),
        ("sta", "long", NMITIMEN),
        ("bra", "br", "done"),
        ("label", "full"),
        ("inc", "abs", LOST),
        ("label", "done"),
        ("pla",),
        ("rts",),
    ])

    return ret


def write_function(address:int) -> ASTFunctionDef:
    """
    Make the routine for a write of one of the sound registers.

    Args:
        address: the register's, from 0xFF10 to 0xFF3F

    Returns:
        the function

    Raises:
        ValueError: for an address outside the range
    """
    if (not (FIRST <= address < END)):
        raise ValueError(f"{address:#x} is not a sound register")

    name:str = f"gb_write_{access.register_name(address)}"
    lines:list[emit.Step] = [
        ("ldx", "imm", address & 0xFF),
        ("jmp", "ref", QUEUE_NAME),
    ]

    if ((address & 0xFF) in UNUSED):
        lines = [("rts",)]

    ret:ASTFunctionDef = emit.routine(name, lines)

    return ret


def read_function(address:int) -> ASTFunctionDef:
    """
    Make the routine for a read of one of the sound registers.

    Args:
        address: the register's, from 0xFF10 to 0xFF3F

    Returns:
        the function

    Raises:
        ValueError: for an address outside the range
    """
    if (not (FIRST <= address < END)):
        raise ValueError(f"{address:#x} is not a sound register")

    name:str = f"gb_read_{access.register_name(address)}"
    ones:int = ones_of(address)
    lines:list[emit.Step] = [("lda", "abs", address)]

    if (ones != 0):
        lines.append(("ora", "imm", ones))

    ret:ASTFunctionDef = emit.routine(name, [*lines, ("rts",)])

    return ret


def all_functions() -> list[ASTFunctionDef]:
    """
    Make every routine: the queue, and a read and a write for each address.

    Returns:
        the functions
    """
    ret:list[ASTFunctionDef] = [queue_function()]

    for address in addresses():
        ret += [read_function(address), write_function(address)]

    return ret
