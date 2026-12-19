"""
The Game Boy and Game Boy Color as a machine code is read from: their
addresses, their cartridge files and the places they are entered. It is a
source for translation (M7c), never what a build is for, so its processor
is the SM83's Reader and nothing is written in it. A project names it on an
image (`platform: gb`).

A cartridge's file is a run of 16 KB ROM banks. Bank 0 shows at 0x0000 to
0x3FFF always, and any other bank at 0x4000 to 0x7FFF when the board has
switched it in, which a program does by writing a number where the board's
register is. So an address in ROM is a bank and the number the processor
puts on its bus, as every other machine's here is, and the bank is named
"image:number" (`glorp.isa.sm83.reader.bank_name`): bank 3 of the image
`game` is `game:3`, and the fixed bank is `game:0`. Nothing else about the
board changes where a bank is in the file, so no board is refused.
"""

from typing import Optional

from glorp.address import (
    Address,
    AddressRange,
)
from glorp.gbc import (
    header,
    mappers,
    memory,
)
from glorp.isa.sm83 import (
    ENTRY_POINT,
    VECTOR_JOYPAD,
    VECTOR_SERIAL,
    VECTOR_STAT,
    VECTOR_TIMER,
    VECTOR_VBLANK,
)
from glorp.isa.sm83.reader import (
    FIXED_END,
    SWITCHED_END,
    Reader,
    bank_name,
    split_bank,
)
from glorp.isa.sm83.tracking import Board

NAME:str = "gb"
"""
What a map's platform, or an image's, calls it.
"""

SPACE_WORDS:frozenset[str] = frozenset((NAME, "cpu"))
"""
What data may call the processor's bus, in lowercase.
"""

MADE_EXTENSION:str = ".gb"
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

ECHO_START:int = 0xE000
"""
Where echo RAM starts: a second view of work RAM.
"""

ECHO_END:int = 0xFE00
"""
Where echo RAM ends.
"""

ECHO_SIZE:int = 0x2000
"""
How far below echo RAM the work RAM it shows is.
"""

ERASED:int = 0xFF
"""
What an unused interrupt vector reads as in a padded ROM: not an entry.
"""

RAM_KINDS:tuple[tuple[int, int, tuple[str, ...]], ...] = (
    (0xA000, 0xC000, ("sram",)),
    (0xC000, 0xE000, ("wram",)),
    (0xFF80, 0xFFFF, ("high_ram",)),
)
"""
Each stretch of RAM that is of a kind: its first address, one past its last,
and the words of every kind it is in. Cartridge RAM (which a board may have
and may keep by a battery) is at 0xA000, work RAM at 0xC000, and high RAM, the
only RAM that is not shut off while DMA runs, at 0xFF80 to 0xFFFE.
"""

RENAMED:dict[str, str] = {"IF": "interrupt_flags"}
"""
The registers whose names are words of the language, and what they are called
instead.
"""

def listed_registers() -> list[tuple[str, int, int]]:
    """
    List the registers: those every Game Boy has, those only a Color has and
    the wave RAM, by the manual's name in lowercase.

    Returns:
        each name, its address and its length
    """
    ret:list[tuple[str, int, int]] = []

    for table in (memory.REGISTERS, memory.COLOR_REGISTERS):
        for name, address in table.items():
            ret.append((RENAMED.get(name, name.lower()), address, 1))

    ret.append(("wave_ram", memory.WAVE_RAM_START, 16))
    ret.sort(key=lambda each: each[1])

    return ret

ENTRIES:tuple[tuple[str, int], ...] = (
    ("the entry point", ENTRY_POINT),
    ("the vertical blank vector", VECTOR_VBLANK),
    ("the LCD status vector", VECTOR_STAT),
    ("the timer vector", VECTOR_TIMER),
    ("the serial vector", VECTOR_SERIAL),
    ("the joypad vector", VECTOR_JOYPAD),
)
"""
Each place the processor enters a cartridge, by its name.
"""


class Platform:
    """
    The Game Boy: its processor's bus and its cartridges, as code is read.
    """

    def __init__(self) -> None:
        """
        Make one, with a reader of its own that names ROM banks.
        """
        self.name:str = NAME
        self.pointer_bytes:int = POINTER_BYTES
        self.made_extension:str = MADE_EXTENSION
        self.instruction_set:Reader = Reader(banked=True)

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
            bank: the image, or the image's ROM bank as "image:number", or
                  None

        Returns:
            the address. In ROM it is in the bank that shows it: the fixed
            bank 0 below 0x4000, and above, the bank said. Above 0x8000
            nothing is switched, so it has no bank.

        Raises:
            ValueError: when it is past the bus, in a space it has not, in
                        the switched area with no bank said, or in a bank
                        that is not shown there
        """
        if ((space is not None) and (space.lower() not in SPACE_WORDS)):
            raise ValueError(
                f"{space!r} is no space of the Game Boy: say " +
                " or ".join(sorted(SPACE_WORDS))
            )

        if ((number < 0) or (number >= BUS_SIZE)):
            raise ValueError(f"{number:#x} is past the Game Boy's 16 bit bus")

        ret:Address = Address(NAME, _bank_of(number, bank), place(number))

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
        Find where the processor enters a cartridge file: the entry point
        and the interrupt vectors that are not erased.

        Args:
            data: all of the file
            bank: the image's name, or None

        Returns:
            each entry and its name, or none when the file is no cartridge
        """
        ret:list[tuple[Address, str]] = []

        if (_is_cartridge(data)):
            for name, number in ENTRIES:
                if ((number == ENTRY_POINT) or (data[number] != ERASED)):
                    ret.append((self._fixed(number, bank), name))

        return ret

    def loaded(
        self,
        data:bytes,
        bank:Optional[str]=None,
        layout:Optional[str]=None,
    ) -> list[tuple[int, AddressRange]]:
        """
        Find where a cartridge file's ROM banks show: bank 0 at 0x0000, and
        every other at 0x4000, each in a bank of its own.

        Args:
            data: all of the file
            bank: the image's name, or None
            layout: what a made image would say, which the Game Boy has not

        Returns:
            each bank's position in the file and its range, or none when
            the file is no cartridge

        Raises:
            ValueError: for a layout
        """
        if (layout is not None):
            raise ValueError("The Game Boy has no made images yet")

        ret:list[tuple[int, AddressRange]] = []

        if ((_is_cartridge(data)) and (bank is not None)):
            count:int = -(-len(data) // header.ROM_BANK_SIZE)
            self._learn_board(data)

            for number in range(count):
                start:int = 0
                size:int = len(data) - (number * header.ROM_BANK_SIZE)

                if (number > 0):
                    start = FIXED_END

                size = min(size, header.ROM_BANK_SIZE)
                ret.append((
                    number * header.ROM_BANK_SIZE,
                    AddressRange(
                        Address(NAME, bank_name(bank, number), start),
                        start + size,
                    ),
                ))

        return ret

    def _learn_board(self, data:bytes) -> None:
        """
        Tell the reader which board the cartridge has, from its header, so
        that it tells a write to the ROM bank register from any other.

        Args:
            data: all of the file, which is a cartridge
        """
        found:header.GbHeader = header.parse_header(data)
        self.instruction_set.set_board(Board(
            mappers.MAPPERS.get(found["cartridge_type"]),
            found["rom_banks"],
        ))

    def _fixed(self, number:int, bank:Optional[str]) -> Address:
        """
        Name an address of the fixed bank.

        Args:
            number: the address, below 0x4000
            bank: the image's name, or None

        Returns:
            the address
        """
        named:Optional[str] = None

        if (bank is not None):
            named = bank_name(bank, 0)

        ret:Address = Address(NAME, named, number)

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

    if ((number >= ECHO_START) and (number < ECHO_END)):
        ret = number - ECHO_SIZE

    return ret


def _is_cartridge(data:bytes) -> bool:
    """
    Say whether a file is a Game Boy cartridge: one long enough to hold a
    header whose checksum is right, as the boot code demands.

    Args:
        data: the file

    Returns:
        True when it is
    """
    ret:bool = False

    if (len(data) >= header.HEADER_END):
        ret = header.parse_header(data)["is_header_checksum_valid"]

    return ret


def _bank_of(number:int, bank:Optional[str]) -> Optional[str]:
    """
    Say which bank an address is in, from what a person said.

    Args:
        number: the address
        bank: the image, or its ROM bank as "image:number", or None

    Returns:
        the bank's name, or None for an address no bank shows or none was
        given for

    Raises:
        ValueError: for the switched area with no bank, or a bank not
                    shown where the address is
    """
    ret:Optional[str] = None
    image, own = split_bank(bank)

    if ((bank is not None) and (number < SWITCHED_END)):
        if (image is None):
            raise ValueError(f"{number:#x} is in ROM, which needs an image")

        if (number < FIXED_END):
            # Whatever bank is said, the fixed bank is what shows here.
            ret = bank_name(image, 0)
        elif (own is None):
            raise ValueError(
                f"{number:#x} is where a ROM bank is switched in, so it " +
                f"has to say which: bank: {image}:NUMBER"
            )
        elif (own == 0):
            raise ValueError(
                f"{number:#x} is not shown from bank 0, which is fixed at " +
                "0x0 to 0x3fff"
            )
        else:
            ret = bank_name(image, own)

    return ret

