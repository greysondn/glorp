"""
The NES as a machine code is read from: its addresses, its iNES files and
the vectors in them. It is a source for translation (M7b), never what a
build is for, so its processor is the 6502's Reader and nothing is
written in it. A project names it on an image (`platform: nes`).

Only NROM (mapper 0) is placed: one or two 16 KB program banks at 0x8000,
one bank showing twice. A board that switches banks is refused by name
until its banks are given in the map.
"""

from typing import Optional

from glorp.address import (
    Address,
    AddressRange,
)
from glorp.isa.mos6502 import (
    IRQ_VECTOR,
    NMI_VECTOR,
    RESET_VECTOR,
    Reader,
)
from glorp.nes import (
    header,
    memory,
)

NAME:str = "nes"
"""
What a map's platform, or an image's, calls it.
"""

SPACE_WORDS:frozenset[str] = frozenset((NAME, "cpu"))
"""
What data may call the processor's bus, in lowercase.
"""

MADE_EXTENSION:str = ".nes"
"""
What a made image's file would end with; none is made yet.
"""

POINTER_BYTES:int = 2
"""
How long an address in a jump table is.
"""

BUS_SIZE:int = 0x10000
"""
How far the processor's bus goes.
"""

RAM_END:int = 0x2000
"""
Where the work RAM and its mirrors end; it is 0x800 bytes, four times.
"""

RAM_SIZE:int = 0x800
"""
How much work RAM there is.
"""

REGISTERS_END:int = 0x4000
"""
Where the picture processor's registers and their mirrors end; there are
eight, shown again every eight bytes.
"""

REGISTER_COUNT:int = 8
"""
How many picture processor registers there are.
"""

PROGRAM_START:int = 0x8000
"""
Where program ROM shows.
"""

NROM:int = 0
"""
The mapper number of the board with no switching.
"""

RAM_KINDS:tuple[tuple[int, int, tuple[str, ...]], ...] = (
    (0x0000, 0x0100, ("zero_page", "cpu_ram")),
    (0x0100, 0x0200, ("stack_page", "cpu_ram")),
    (0x0200, 0x0800, ("cpu_ram",)),
    (0x6000, 0x8000, ("prg_ram",)),
)
"""
Each stretch of RAM that is of a kind: its first address, one past its last,
and the words of every kind it is in. The 2 KB of work RAM shows again every
2 KB to 0x2000; the zero page is what an 8 bit address reaches and the stack
page is where the stack is, fixed by the processor. Program RAM, which a
board may have and may keep by a battery, is at 0x6000 to 0x7FFF.
"""

def listed_registers() -> list[tuple[str, int, int]]:
    """
    List the registers: each of the picture processor's and the sound and
    input registers, by the manual's name in lowercase.

    Returns:
        each name, its address and its length
    """
    ret:list[tuple[str, int, int]] = []

    for table in (memory.PPU_REGISTERS, memory.APU_REGISTERS):
        for name, address in table.items():
            ret.append((name.lower(), address, 1))

    ret.sort(key=lambda each: each[1])

    return ret

VECTORS:tuple[tuple[str, int], ...] = (
    ("nmi", NMI_VECTOR),
    ("reset", RESET_VECTOR),
    ("irq", IRQ_VECTOR),
)
"""
Each vector, by its name, and where it is read from.
"""


class Platform:
    """
    The NES: its processor's bus and its cartridges, as code is read.
    """

    def __init__(self) -> None:
        """
        Make one, with a reader of its own.
        """
        self.name:str = NAME
        self.pointer_bytes:int = POINTER_BYTES
        self.made_extension:str = MADE_EXTENSION
        self.instruction_set:Reader = Reader()

    def address(
        self,
        number:int,
        space:Optional[str]=None,
        bank:Optional[str]=None,
    ) -> Address:
        """
        Read an address on the bus, mirrors as one spelling.

        Args:
            number: the number, as pasted
            space: what it says it is in, or None for the bus
            bank: the image or switched bank it is in, or None

        Returns:
            the address

        Raises:
            ValueError: when it is past the bus or in a space it has not
        """
        if ((space is not None) and (space.lower() not in SPACE_WORDS)):
            raise ValueError(
                f"{space!r} is no space of the NES: say " +
                " or ".join(sorted(SPACE_WORDS))
            )

        if ((number < 0) or (number >= BUS_SIZE)):
            raise ValueError(f"{number:#x} is past the NES's 16 bit bus")

        ret:Address = Address(NAME, bank, place(number))

        return ret

    def ram_ranges(self) -> list[tuple[AddressRange, tuple[str, ...]]]:
        """
        List where RAM is of a kind, by what a variable that asks for the
        kind needs. They are facts of the machine: whether any of it is free
        is for the map to say.

        Returns:
            each range, in canonical addresses, and what it provides
        """
        ret:list[tuple[AddressRange, tuple[str, ...]]] = []

        for first, end, provides in RAM_KINDS:
            start:Address = self.address(first)

            ret.append((
                AddressRange(start, start.offset + end - first),
                provides,
            ))

        return ret

    def hardware(self) -> list[dict[str, int|str]]:
        """
        List the registers as variables of a map, which every program for
        the machine may name without a map saying where they are.

        Returns:
            each as a map writes a variable: its name, address and length
        """
        ret:list[dict[str, int|str]] = []

        for name, address, length in listed_registers():
            ret.append({"name": name, "address": address, "length": length})

        return ret

    def entries(
        self,
        data:bytes,
        bank:Optional[str]=None,
    ) -> list[tuple[Address, str]]:
        """
        Find where an iNES file's vectors say the processor enters it.

        Args:
            data: all of the file
            bank: the image's name, or None

        Returns:
            each vector's address and its name, or none when the file is
            no iNES file of a board that is placed
        """
        ret:list[tuple[Address, str]] = []
        program:bytes|None = _nrom_program(data)

        if (program is not None):
            for name, vector in VECTORS:
                at:int = (vector - PROGRAM_START) % len(program)
                number:int = int.from_bytes(program[at:at + 2], "little")
                ret.append((
                    self.address(number, bank=bank),
                    f"the {name} vector",
                ))

        return ret

    def loaded(
        self,
        data:bytes,
        bank:Optional[str]=None,
        layout:Optional[str]=None,
    ) -> list[tuple[int, AddressRange]]:
        """
        Find where an iNES file's program banks show.

        Args:
            data: all of the file
            bank: the image's name, or None
            layout: what a made image would say, which the NES has not

        Returns:
            each bank's position in the file and its range, or none when
            the file is no iNES file

        Raises:
            NotImplementedError: for a board that switches banks
            ValueError: for a layout
        """
        if (layout is not None):
            raise ValueError("The NES has no made images yet")

        ret:list[tuple[int, AddressRange]] = []
        found:header.InesHeader|None = None

        # A file that is not iNES just does not say.
        try:
            found = header.parse_header(data)
        except ValueError:
            found = None

        if (found is not None):
            if (found["mapper"] != NROM):
                raise NotImplementedError(
                    f"Mapper {found['mapper']} switches banks, which is " +
                    "not placed yet: only NROM (mapper 0) is"
                )

            start:int = header.HEADER_SIZE

            if (found["has_trainer"]):
                start += header.TRAINER_SIZE

            size:int = found["prg_banks"] * header.PRG_BANK_SIZE

            if (size > BUS_SIZE - PROGRAM_START):
                raise ValueError(
                    f"NROM holds two program banks at most, not " +
                    f"{found['prg_banks']}"
                )

            # One bank shows at 0x8000 and again at 0xC000.
            if (size > 0):
                for shown in range(PROGRAM_START, BUS_SIZE, size):
                    ret.append((
                        start,
                        AddressRange(Address(NAME, bank, shown), shown + size),
                    ))

        return ret


def place(number:int) -> int:
    """
    Write a number on the bus as the place it is, mirrors as one spelling.

    Args:
        number: an address on the bus

    Returns:
        the one number for that place
    """
    ret:int = number

    if (number < RAM_END):
        ret = number % RAM_SIZE
    elif (number < REGISTERS_END):
        ret = RAM_END + (number % REGISTER_COUNT)

    return ret


def _nrom_program(data:bytes) -> bytes|None:
    """
    Take the program ROM of an NROM iNES file.

    Args:
        data: the file

    Returns:
        the program ROM, or None for what is not that
    """
    ret:bytes|None = None

    # What is not one, or switches banks, says no vectors here.
    try:
        found, program, _ = header.split_image(data)

        if ((found["mapper"] == NROM) and (len(program) > 0)):
            ret = program
    except ValueError:
        ret = None

    return ret
