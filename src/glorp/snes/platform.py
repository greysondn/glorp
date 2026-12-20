"""
The SNES as the middle of the program sees it (see glorp.contract).

LoROM and HiROM. An address is the number a disassembler shows, with
mirrors as one spelling: work RAM in 0x7E and 0x7F, the chips' registers in
bank 0, and ROM in banks 0x80 and up on LoROM and 0xC0 and up on HiROM.
That is never done to a number in code.

Each image a project names is a bank of its own (see project.py), and the
layout is the image's: the platform is told it when the image is loaded.
"""

from typing import (
    Any,
    Optional,
)

from glorp import fields
from glorp.address import (
    Address,
    AddressRange,
)
from glorp.isa.w65816.instruction_set import InstructionSet
from glorp.snes import (
    header,
    memory,
    registers,
)

NAME:str = "snes"
"""
The platform's name, which is also its main bus's.
"""

SPACE_WORDS:frozenset[str] = frozenset((NAME, "wram", "rom"))
"""
What data may call the main bus, in lowercase.
"""

MADE_EXTENSION:str = ".sfc"
"""
What a made image's file ends with: a cartridge image.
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

CARTRIDGE_LOW_START:int = 0x6000
"""
Where the registers end in a system bank, and what is there is the
cartridge's own, such as HiROM's saved RAM at 0x20 to 0x3F, not a mirror.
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
The most ROM that LoROM or HiROM shows.
"""

HIROM_BANKS:int = 0xC0
"""
The bits of a HiROM bank's one spelling: the fast half, and full banks.
"""

ENTRY_CLASS:str = "SnesEntry"
"""
The class that ships with glorp for a program's `Main` to inherit from.
"""

RAM_KINDS:tuple[tuple[int, int, tuple[str, ...]], ...] = (
    (0x000000, 0x000100, ("zero_page", "low_ram", "wram")),
    (0x000100, 0x000200, ("stack_page", "low_ram", "wram")),
    (0x000200, 0x002000, ("low_ram", "wram")),
    (0x7E2000, 0x800000, ("wram",)),
)
"""
Each stretch of work RAM that is of a kind: its first address, one past its
last, and the words of every kind it is in. The first 8 KB shows in every
system bank, so a variable there is reached by a 16 bit address whatever the
data bank is, and the first 256 bytes of it are what the direct page, at
zero, reaches by an 8 bit one. The stack page is where emulation mode keeps
the stack.
"""

SRAM_BANKS:dict[header.MapLayout, range] = {
    header.MapLayout.LOROM: range(0x70, 0x7E),
    header.MapLayout.HIROM: range(0x20, 0x40),
}
"""
The banks that show battery RAM, under the fast bit, of each layout.
"""

SRAM_WINDOWS:dict[header.MapLayout, tuple[int, int]] = {
    header.MapLayout.LOROM: (0x0000, 0x8000),
    header.MapLayout.HIROM: (0x6000, 0x2000),
}
"""
Where battery RAM shows in each of those banks, and how much: 32 KB in a
LoROM bank, and 8 KB in a HiROM bank, so that a bigger RAM is several banks.
"""

STACK_SIZE:int = 0x200
"""
How many bytes a program of its own keeps for the stack, unless the build's
stack_size says.
"""

START_UP:tuple[str, str, str] = (
    "emulation_reset",
    "snes.entry.start_up",
    "snes.entry.reset_game",
)
"""
The vector the processor starts by, the body of the library that starts the
machine (native mode, the stack, the direct page and the data bank), and the
body it then runs, over which a `Main`'s reset is copied.
"""

REQUIRED_VECTORS:tuple[str, ...] = ("emulation_reset",)
"""
The vectors a `Main` has to name: the processor always starts by this one.
"""

LAYOUT_WORDS:dict[str, header.MapLayout] = {
    "lorom": header.MapLayout.LOROM,
    "hirom": header.MapLayout.HIROM,
}
"""
The layouts a made image may say, in lowercase.
"""


HEADER_KEYS:tuple[str, ...] = (
    "fast",
    "region",
    "sram",
    "title",
    "version",
)
"""
What a made image's header may say.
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
        self.made_extension:str = MADE_EXTENSION
        self.layouts:dict[str|None, header.MapLayout] = {}
        self.entry_class:str = ENTRY_CLASS
        self.vectors:tuple[str, ...] = tuple(header.VECTOR_OFFSETS)
        self.required_vectors:tuple[str, ...] = REQUIRED_VECTORS
        self.start_up:tuple[str, str, str] = START_UP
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

        ret:Address = Address(NAME, bank, self.place(number, bank))

        return ret

    def place(self, number:int, bank:Optional[str]=None) -> int:
        """
        Write a number as the place it is, mirrors as one spelling.

        Args:
            number: an address on the main bus
            bank: the image it is in, whose layout says where ROM is, or
                  None for what is loaded with no name

        Returns:
            the one number for that place
        """
        layout:header.MapLayout = self.layouts.get(
            bank,
            header.MapLayout.LOROM,
        )
        number_bank:int = number >> 16
        inside:int = number & 0xFFFF
        low_bank:int = number_bank & ~memory.FAST_BANK_BIT
        is_work_ram:bool = (
            number_bank in (WORK_RAM_BANK, WORK_RAM_BANK + 1)
        )
        is_system:bool = (low_bank < 0x40)
        is_hirom:bool = (layout == header.MapLayout.HIROM)
        ret:int = number

        if (is_work_ram):
            ret = number
        elif ((is_hirom) and ((not is_system) or (inside >= ROM_START))):
            # HiROM shows each bank whole at 0xC0 and up, and mirrors it.
            ret = ((low_bank | HIROM_BANKS) << 16) | inside
        elif (inside >= ROM_START):
            ret = number | (memory.FAST_BANK_BIT << 16)
        elif ((is_system) and (inside < REGISTERS_START)):
            ret = (WORK_RAM_BANK << 16) | inside
        elif ((is_system) and (inside < CARTRIDGE_LOW_START)):
            ret = inside
        elif (is_system):
            # Each bank's own, but the fast bit names the same bank.
            ret = (low_bank << 16) | inside
        elif ((low_bank >= SAVED_BANKS[0]) and (low_bank < SAVED_BANKS[1])):
            ret = (low_bank << 16) | inside
        else:
            # What else is there is the cartridge's own affair.
            ret = number

        return ret

    def ram_ranges(self) -> list[tuple[AddressRange, tuple[str, ...]]]:
        """
        List where the SNES's work RAM is of a kind, by what a variable that
        asks for the kind needs. They are facts of the machine: whether any
        of it is free is for the map to say.

        Each range gives every word of the kinds it is inside: the zero page
        is in the low RAM that every bank shows, and that is in work RAM.

        Returns:
            each range, in canonical addresses, and what it provides
        """
        ret:list[tuple[AddressRange, tuple[str, ...]]] = []

        for first, end, provides in RAM_KINDS:
            start:Address = self.address(first)

            ret.append((AddressRange(start, start.offset + end - first),
                        provides))

        # Battery RAM is the cartridge's, so its place is the layout's.
        for layout in sorted(set(self.layouts.values()), key=str):
            for bank in SRAM_BANKS.get(layout, ()):
                first:int = (bank << 16) | SRAM_WINDOWS[layout][0]
                start = self.address(first)

                ret.append((
                    AddressRange(start, start.offset + SRAM_WINDOWS[layout][1]),
                    ("sram",),
                ))

        return ret

    def reserved_ram(self, settings:dict[str, int]) -> list[AddressRange]:
        """
        List the work RAM that a program of its own does not give to
        variables: the stack, which is the top of the first 8 KB and grows
        down.

        Args:
            settings: the build's settings, of which stack_size is the bytes
                      the stack may use

        Returns:
            each range, in canonical addresses

        Raises:
            ValueError: when the stack is no size, or is more than the 8 KB
        """
        size:int = settings.get("stack_size", STACK_SIZE)

        if ((size <= 0) or (size > RAM_KINDS[2][1])):
            raise ValueError(
                f"stack_size is {size:#x}: the stack is at most the first " +
                f"{RAM_KINDS[2][1]:#x} bytes of RAM"
            )

        start:Address = self.address(RAM_KINDS[2][1] - size)
        ret:list[AddressRange] = [AddressRange(start, start.offset + size)]

        return ret

    def hardware(self) -> list[dict[str, int|str]]:
        """
        List the registers as variables of a map, which every program for
        the SNES may name without a map saying where they are.

        Returns:
            each as a map writes a variable: its name, address and length
        """
        ret:list[dict[str, int|str]] = []

        for name, address, length in registers.variables():
            ret.append({"name": name, "address": address, "length": length})

        return ret

    def vector_at(self, name:str, bank:Optional[str]=None) -> Address:
        """
        Find the two bytes of one of the interrupt vectors.

        Args:
            name: the vector, as header.VECTOR_OFFSETS names it
            bank: the image it is in, whose layout says where its header is

        Returns:
            where the vector is held

        Raises:
            ValueError: when there is no such vector, or the image has no
                        layout yet
        """
        if (name not in header.VECTOR_OFFSETS):
            raise ValueError(
                f"{name!r} is no vector. They are " +
                ", ".join(header.VECTOR_OFFSETS)
            )

        if (bank not in self.layouts):
            raise ValueError(f"the image {bank!r} has no layout yet")

        layout:header.MapLayout = self.layouts[bank]
        position:int = (
            header.HEADER_OFFSETS[layout] + header.VECTOR_OFFSETS[name]
        )
        number:int = memory.address_of(position, layout, is_fast=True)
        ret:Address = self.address(number, bank=bank)

        return ret

    def vector_holds(self, target:Address) -> int:
        """
        Say what a vector holds to enter a place.

        A vector is two bytes, so the processor enters the first bank, where
        the cartridge shows ROM from 0x8000.

        Args:
            target: the place

        Returns:
            the two bytes' number

        Raises:
            ValueError: when a vector cannot reach it
        """
        inside:int = target.offset & 0xFFFF
        number_bank:int = (target.offset >> 16) & ~memory.FAST_BANK_BIT

        if (((number_bank & 0x3F) != 0) or (inside < ROM_START)):
            raise ValueError(
                f"{target} is not in the first bank's ROM, which is all a " +
                "vector's two bytes reach"
            )

        ret:int = inside

        return ret

    def entries(
        self,
        data:bytes,
        bank:Optional[str]=None,
    ) -> list[tuple[Address, str]]:
        """
        Find where a cartridge's vectors say the processor enters it.

        Every vector is one, as the header gives them, the reset vector
        among them. They are all in bank 0.

        Args:
            data: all of the file, with or without a copier header
            bank: the image's name, or None when it has none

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
                ret.append((
                    self.address(number, bank=bank),
                    f"the {name} vector",
                ))

        return ret

    def made_header(
        self,
        value:Any,
        size:int,
        layout:str,
        where:str,
    ) -> tuple[int, bytes]:
        """
        Make the cartridge header a made image asks for.

        Args:
            value: the header's block, as written
            size: bytes in the image
            layout: the image's layout word
            where: where it was written

        Returns:
            where in the image it goes, and its bytes

        Raises:
            ValueError: when it is misshapen or the image cannot hold it
        """
        block:dict[Any, Any] = fields.mapping(value, where)
        fields.known_keys(block, HEADER_KEYS, where)

        if (layout.lower() not in LAYOUT_WORDS):
            raise ValueError(
                f"{where}: {layout!r} is no layout: say " +
                " or ".join(LAYOUT_WORDS)
            )

        found:header.MapLayout = LAYOUT_WORDS[layout.lower()]
        offset:int = header.HEADER_OFFSETS[found]

        if (size < (offset + header.HEADER_LENGTH)):
            raise ValueError(
                f"{where}: a {layout} image with a header is at least " +
                f"{offset + header.HEADER_LENGTH:#x} bytes"
            )

        try:
            data:bytes = header.build_header(
                found,
                fields.text(fields.needed(block, "title", where), where),
                size,
                sram_size=fields.number(block.get("sram", 0), where),
                region=fields.number(block.get("region", 1), where),
                version=fields.number(block.get("version", 0), where),
                is_fast=fields.flag(block.get("fast", False), where),
            )
        except ValueError as error:
            raise ValueError(f"{where}: {error}") from error

        ret:tuple[int, bytes] = (offset, data)

        return ret

    def loaded(
        self,
        data:bytes,
        bank:Optional[str]=None,
        layout:Optional[str]=None,
    ) -> list[tuple[int, AddressRange]]:
        """
        Find where a cartridge's banks show, and keep its layout.

        Args:
            data: all of the file, with or without a copier header
            bank: the image's name, put in every address, or None
            layout: LoROM or HiROM for an image that is made and has no
                    header, or None to read the header

        Returns:
            each bank's position in the file and its range, or none when
            the file has no header that holds together and no layout is
            given

        Raises:
            NotImplementedError: for a layout that is not built
            ValueError: for a layout that is no layout
        """
        ret:list[tuple[int, AddressRange]] = []
        found:header.MapLayout|None = None
        skipped:int = 0

        if (layout is not None):
            if (layout.lower() not in LAYOUT_WORDS):
                raise ValueError(
                    f"{layout!r} is no layout: say " +
                    " or ".join(LAYOUT_WORDS)
                )

            found = LAYOUT_WORDS[layout.lower()]
        else:
            found = _layout_in(data)
            skipped = header.copier_header_size(data)

        if (found is not None):
            size:int = len(data) - skipped

            if (found not in LAYOUT_WORDS.values()):
                raise NotImplementedError(
                    f"{found.value} is not built: only LoROM and HiROM are"
                )

            if (size > LARGEST_IMAGE):
                raise NotImplementedError(
                    f"{found.value} past 4 MB is not built"
                )

            self.layouts[bank] = found
            each:int = memory.BANK_SIZE_LOROM

            if (found == header.MapLayout.HIROM):
                each = memory.BANK_SIZE_HIROM

            for position in range(0, size, each):
                length:int = min(each, size - position)
                first:int = memory.address_of(position, found, is_fast=True)
                start:Address = Address(NAME, bank, first)

                ret.append((
                    skipped + position,
                    AddressRange(start, first + length),
                ))

        return ret


def _layout_in(data:bytes) -> header.MapLayout|None:
    """
    Read a cartridge's layout from its header.

    Args:
        data: all of the file, with or without a copier header

    Returns:
        the layout, or None when there is no header that holds together
    """
    ret:header.MapLayout|None = None

    # A file that is no cartridge just does not say.
    try:
        ret = header.find_header(data)["layout"]
    except ValueError:
        ret = None

    return ret
