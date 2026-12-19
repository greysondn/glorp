"""
The PlayStation as the middle of the program sees it (see glorp.contract).

The memory map and the executable's header are psx-spx's, "Memory Map" and
"CDROM File Formats".
"""

import struct
from typing import Optional

from glorp.address import (
    Address,
    AddressRange,
)
from glorp.isa.mips_i.asm.operand import WORD_BYTES
from glorp.isa.mips_i.instruction_set import InstructionSet
from glorp.psx import registers

NAME:str = "psx"
"""
The platform's name, which is also its main bus's.
"""

SPACE_WORDS:frozenset[str] = frozenset((NAME, "mainram", "scratchpad"))
"""
What data may call the main bus, in lowercase.
"""

MADE_EXTENSION:str = ".bin"
"""
What a made image's file ends with: a file of bytes.
"""

RAM_BYTES:int = 0x200000
"""
How much main RAM there is.
"""

RAM_SEGMENTS:tuple[int, ...] = (0x00000000, 0x80000000, 0xA0000000)
"""
Where main RAM shows: KUSEG, KSEG0 and KSEG1.
"""

CACHED_RAM:int = 0x80000000
"""
The segment a data file's RAM address becomes.
"""

SCRATCHPAD_SEGMENTS:tuple[int, ...] = (0x1F800000, 0x9F800000)
"""
Where the scratchpad shows.
"""

SCRATCHPAD_BYTES:int = 0x400
"""
How big the scratchpad is.
"""

RAM_KINDS:tuple[tuple[int, int, tuple[str, ...]], ...] = (
    (0x80000000, 0x80010000, ("kernel_ram", "main_ram")),
    (0x80010000, 0x80200000, ("user_ram", "main_ram")),
    (0x1F800000, 0x1F800400, ("scratchpad",)),
)
"""
Each stretch of RAM that is of a kind: its first address, one past its last,
and the words of every kind it is in. The first 64 KB of main RAM is the
BIOS's, which a program leaves alone; the rest is the program's. The
scratchpad is 1 KB of RAM that is read and written without the bus, so it is
faster, and is where the stack is often put.
"""

BUS_END:int = 1 << 32
"""
One past the last address.
"""

MAGIC:bytes = b"PS-X EXE"
"""
How an executable starts.
"""

HEADER_BYTES:int = 0x800
"""
How long an executable's header is.
"""

PC_FIELD:int = 0x10
"""
Where a PS-X EXE's header holds the address it starts at.
"""

LOAD_FIELD:int = 0x18
"""
Where the header has the load address, which the size follows.
"""


class Platform:
    """
    The PlayStation: its processor, its addresses and its files.
    """

    def __init__(self) -> None:
        """
        Make one, with a processor of its own.
        """
        self.name:str = NAME
        self.pointer_bytes:int = WORD_BYTES
        self.made_extension:str = MADE_EXTENSION
        self.instruction_set:InstructionSet = InstructionSet()

    def address(
        self,
        number:int,
        space:Optional[str]=None,
        bank:Optional[str]=None,
    ) -> Address:
        """
        Read an address as a data file writes it.

        Mirrors become one spelling, so that overlap is about the place.
        This is never done to a number in code.

        Args:
            number: the number, as pasted
            space: what it says it is in, or None for the main bus
            bank: the overlay it is in, or None

        Returns:
            the address

        Raises:
            NotImplementedError: for a space that is not built
            ValueError: when it is no address
        """
        if (space is not None):
            if (space.lower() not in SPACE_WORDS):
                raise NotImplementedError(
                    f"The PlayStation's space {space!r} is not built yet"
                )

        if ((number < 0) or (number >= BUS_END)):
            raise ValueError(f"{number:#x} is not on a 32 bit bus")

        ret:Address = Address(NAME, bank, self.place(number).offset)

        return ret

    @staticmethod
    def place(number:int) -> Address:
        """
        Write a number as the place it is, mirrors as one spelling.

        Args:
            number: an address on the main bus

        Returns:
            the place, in no bank
        """
        offset:int = number

        # The end of RAM is an exclusive end, so it has to be one too.
        for segment in RAM_SEGMENTS:
            if ((number >= segment) and (number <= segment + RAM_BYTES)):
                offset = CACHED_RAM + (number - segment)

        for segment in SCRATCHPAD_SEGMENTS:
            if (
                (number >= segment) and
                (number <= segment + SCRATCHPAD_BYTES)
            ):
                offset = SCRATCHPAD_SEGMENTS[0] + (number - segment)

        ret:Address = Address(NAME, None, offset)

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

        for name, address, length in registers.variables():
            ret.append({"name": name, "address": address, "length": length})

        return ret

    def entries(
        self,
        data:bytes,
        bank:Optional[str]=None,
    ) -> list[tuple[Address, str]]:
        """
        Find where an executable's header says it starts.

        Args:
            data: all of the file
            bank: the image's name, or None

        Returns:
            its initial program counter, or none when it is no executable
        """
        ret:list[tuple[Address, str]] = []

        if ((data.startswith(MAGIC)) and (len(data) >= HEADER_BYTES)):
            number:int = struct.unpack_from("<I", data, PC_FIELD)[0]
            ret.append((
                self.address(number, bank=bank),
                "the PS-X EXE's initial program counter",
            ))

        return ret

    def loaded(
        self,
        data:bytes,
        bank:Optional[str]=None,
        layout:Optional[str]=None,
    ) -> list[tuple[int, AddressRange]]:
        """
        Find what a file says about where it loads.

        Args:
            data: all of the file
            bank: the image's name, or None
            layout: must be None, as the PlayStation has one layout

        Returns:
            each run's position in the file and its range, or none when
            the file does not say

        Raises:
            NotImplementedError: when a layout is given
            ValueError: when it is an executable that does not hold up
        """
        ret:list[tuple[int, AddressRange]] = []

        if (layout is not None):
            raise NotImplementedError(
                "A made image on the PlayStation is not built"
            )

        if (data.startswith(MAGIC)):
            if (len(data) < HEADER_BYTES):
                raise ValueError("The PS-X EXE ends inside its header")

            load, size = struct.unpack_from("<II", data, LOAD_FIELD)
            start:Address = self.address(load, bank=bank)
            end:int = start.offset + size

            if (HEADER_BYTES + size > len(data)):
                raise ValueError(
                    f"The PS-X EXE says it has {size:#x} bytes and is " +
                    "shorter than that"
                )

            if (
                (start.offset < CACHED_RAM) or
                (end > CACHED_RAM + RAM_BYTES)
            ):
                raise ValueError("The PS-X EXE does not load into main RAM")

            ret.append((HEADER_BYTES, AddressRange(start, end)))

        return ret
