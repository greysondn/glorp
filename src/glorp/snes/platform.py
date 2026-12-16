"""
The SNES as the middle of the program sees it (see glorp.contract).

LoROM only. An address is the number a disassembler shows, with mirrors as
one spelling: ROM in banks 0x80 and up, work RAM in 0x7E and 0x7F, and the
chips' registers in bank 0. That is never done to a number in code.
"""

from typing import Optional

from glorp.address import (
    Address,
    AddressRange,
)
from glorp.isa.w65816.instruction_set import InstructionSet
from glorp.snes import (
    header,
    memory,
)

NAME:str = "snes"
"""
The platform's name, which is also its main bus's.
"""

SPACE_WORDS:frozenset[str] = frozenset((NAME, "wram", "rom"))
"""
What data may call the main bus, in lowercase.
"""

POINTER_BYTES:int = 3
"""
How long an address is, with its bank.
"""

BUS_END:int = 1 << 24
"""
One past the last address.
"""

ROM_START:int = 0x8000
"""
Where ROM starts in each LoROM bank.
"""

REGISTERS_START:int = 0x2000
"""
Where work RAM's mirror ends and registers start, in a system bank.
"""

SAVED_BANKS:tuple[int, int] = (0x70, 0x7E)
"""
The first bank of cartridge RAM and one past the last, under the fast bit.
"""

WORK_RAM_BANK:int = 0x7E
"""
The first of work RAM's two banks.
"""

LARGEST_IMAGE:int = 0x400000
"""
The most ROM that LoROM shows.
"""


class Platform:
    """
    The SNES: its processor, its addresses and its cartridges.
    """

    def __init__(self) -> None:
        """
        Make one, with a processor of its own.
        """
        self.name:str = NAME
        self.pointer_bytes:int = POINTER_BYTES
        self.instruction_set:InstructionSet = InstructionSet(place=self.place)

    def address(
        self,
        number:int,
        space:Optional[str]=None,
        bank:Optional[str]=None,
    ) -> Address:
        """
        Read an address as a data file writes it.

        Args:
            number: the number, as pasted, with its bank in it
            space: what it says it is in, or None for the main bus
            bank: what is loaded there, or None

        Returns:
            the address

        Raises:
            NotImplementedError: for a space that is not built
            ValueError: when it is no address
        """
        if (space is not None):
            if (space.lower() not in SPACE_WORDS):
                raise NotImplementedError(
                    f"The SNES's space {space!r} is not built yet"
                )

        if ((number < 0) or (number >= BUS_END)):
            raise ValueError(f"{number:#x} is not on a 24 bit bus")

        ret:Address = Address(NAME, bank, self.place(number))

        return ret

    @staticmethod
    def place(number:int) -> int:
        """
        Write a number as the place it is, mirrors as one spelling.

        Args:
            number: an address on the main bus

        Returns:
            the one number for that place
        """
        bank:int = number >> 16
        inside:int = number & 0xFFFF
        low_bank:int = bank & ~memory.FAST_BANK_BIT
        is_work_ram:bool = (bank in (WORK_RAM_BANK, WORK_RAM_BANK + 1))
        is_system:bool = (low_bank < 0x40)
        ret:int = number

        if (is_work_ram):
            ret = number
        elif (inside >= ROM_START):
            ret = number | (memory.FAST_BANK_BIT << 16)
        elif ((is_system) and (inside < REGISTERS_START)):
            ret = (WORK_RAM_BANK << 16) | inside
        elif (is_system):
            ret = inside
        elif ((low_bank >= SAVED_BANKS[0]) and (low_bank < SAVED_BANKS[1])):
            ret = (low_bank << 16) | inside
        else:
            # What else is there is the cartridge's own affair.
            ret = number

        return ret

    def entries(self, data:bytes) -> list[tuple[Address, str]]:
        """
        Find where a cartridge's vectors say the processor enters it.

        Every vector is one, as the header gives them, the reset vector
        among them. They are all in bank 0.

        Args:
            data: all of the file, with or without a copier header

        Returns:
            each vector's address and its name, or none when the file has
            no header that holds together
        """
        ret:list[tuple[Address, str]] = []
        found:header.SnesHeader|None = None

        # A file that is no cartridge just does not say.
        try:
            found = header.find_header(data)
        except ValueError:
            found = None

        if (found is not None):
            skipped:int = header.copier_header_size(data)
            vectors:dict[str, int] = header.read_vectors(
                data[skipped:],
                found["layout"],
            )

            for name, number in vectors.items():
                ret.append((self.address(number), f"the {name} vector"))

        return ret

    def loaded(self, data:bytes) -> list[tuple[int, AddressRange]]:
        """
        Find where a cartridge's banks show.

        Args:
            data: all of the file, with or without a copier header

        Returns:
            each bank's position in the file and its range, or none when
            the file has no header that holds together

        Raises:
            NotImplementedError: for a layout that is not LoROM
        """
        ret:list[tuple[int, AddressRange]] = []
        found:header.SnesHeader|None = None

        # A file that is no cartridge just does not say.
        try:
            found = header.find_header(data)
        except ValueError:
            found = None

        if (found is not None):
            skipped:int = header.copier_header_size(data)
            size:int = len(data) - skipped

            if (found["layout"] != header.MapLayout.LOROM):
                raise NotImplementedError(
                    f"{found['layout'].value} is not built: only LoROM is"
                )

            if (size > LARGEST_IMAGE):
                raise NotImplementedError("LoROM past 4 MB is not built")

            for position in range(0, size, memory.BANK_SIZE_LOROM):
                length:int = min(memory.BANK_SIZE_LOROM, size - position)
                first:int = memory.address_of(
                    position,
                    header.MapLayout.LOROM,
                    is_fast=True,
                )
                start:Address = Address(NAME, None, first)

                ret.append((
                    skipped + position,
                    AddressRange(start, first + length),
                ))

        return ret
