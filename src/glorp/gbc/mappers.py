"""
The Game Boy cartridge mappers, and which writes switch which bank.

The Game Boy's CPU controls a mapper by writing to ROM addresses, as the
NES's does: a store into 0x0000 to 0x7FFF is a bank switch, not a store.
Finding those stores is the first job of translating a game with a mapper.
"""

from typing import TypedDict


class MapperRegister(TypedDict):
    """
    One of a mapper's write windows.

    Keys:
        start: first address of the window
        end: one past the window's last address
        meaning: what a write there does
    """

    start:int
    end:int
    meaning:str


class Mapper(TypedDict):
    """
    What a translator needs to know about one mapper.

    Keys:
        name: the mapper
        max_rom_banks: the most 16 KB ROM banks it can address
        max_ram_banks: the most 8 KB RAM banks it can address
        registers: its write windows
        note: anything that trips people up
    """

    name:str
    max_rom_banks:int
    max_ram_banks:int
    registers:list[MapperRegister]
    note:str


MBC1:Mapper = {
    "name": "MBC1",
    "max_rom_banks": 128,
    "max_ram_banks": 4,
    "registers": [
        {
            "start": 0x0000,
            "end": 0x2000,
            "meaning": "RAM enable: 0x0A in the low nibble turns it on",
        },
        {
            "start": 0x2000,
            "end": 0x4000,
            "meaning": "low 5 bits of the ROM bank. 0 reads as 1.",
        },
        {
            "start": 0x4000,
            "end": 0x6000,
            "meaning": "RAM bank, or the 2 high bits of the ROM bank",
        },
        {
            "start": 0x6000,
            "end": 0x8000,
            "meaning": "mode: whether the 2 bits above pick RAM or ROM",
        },
    ],
    "note": (
        "Banks 0x20, 0x40 and 0x60 are not reachable in the upper window: " +
        "the 0 to 1 substitution applies to the low 5 bits."
    ),
}
"""
MBC1, the common early mapper.
"""

MBC2:Mapper = {
    "name": "MBC2",
    "max_rom_banks": 16,
    "max_ram_banks": 1,
    "registers": [
        {
            "start": 0x0000,
            "end": 0x4000,
            "meaning": (
                "RAM enable when bit 8 of the address is clear, ROM bank " +
                "when it is set"
            ),
        },
    ],
    "note": "512 half bytes of RAM built into the mapper chip.",
}
"""
MBC2, whose RAM is on the chip.
"""

MBC3:Mapper = {
    "name": "MBC3",
    "max_rom_banks": 128,
    "max_ram_banks": 4,
    "registers": [
        {
            "start": 0x0000,
            "end": 0x2000,
            "meaning": "RAM and clock enable",
        },
        {
            "start": 0x2000,
            "end": 0x4000,
            "meaning": "ROM bank, 7 bits. 0 reads as 1.",
        },
        {
            "start": 0x4000,
            "end": 0x6000,
            "meaning": "RAM bank 0 to 3, or a clock register 0x08 to 0x0C",
        },
        {
            "start": 0x6000,
            "end": 0x8000,
            "meaning": "latch the clock: write 0 and then 1",
        },
    ],
    "note": "Some boards carry a battery backed real time clock.",
}
"""
MBC3, with the optional real time clock.
"""

MBC5:Mapper = {
    "name": "MBC5",
    "max_rom_banks": 512,
    "max_ram_banks": 16,
    "registers": [
        {
            "start": 0x0000,
            "end": 0x2000,
            "meaning": "RAM enable: 0x0A turns it on",
        },
        {
            "start": 0x2000,
            "end": 0x3000,
            "meaning": "low 8 bits of the ROM bank. 0 is allowed.",
        },
        {
            "start": 0x3000,
            "end": 0x4000,
            "meaning": "bit 8 of the ROM bank",
        },
        {
            "start": 0x4000,
            "end": 0x6000,
            "meaning": "RAM bank. On rumble boards bit 3 drives the motor.",
        },
    ],
    "note": (
        "The mapper most Color games use. Unlike the others it can show " +
        "bank 0 in the upper window."
    ),
}
"""
MBC5, which most Color games use.
"""

MAPPERS:dict[int, Mapper] = {
    0x01: MBC1,
    0x02: MBC1,
    0x03: MBC1,
    0x05: MBC2,
    0x06: MBC2,
    0x0F: MBC3,
    0x10: MBC3,
    0x11: MBC3,
    0x12: MBC3,
    0x13: MBC3,
    0x19: MBC5,
    0x1A: MBC5,
    0x1B: MBC5,
    0x1C: MBC5,
    0x1D: MBC5,
    0x1E: MBC5,
}
"""
The cartridge type bytes that name one of the mappers above.
"""


def rom_offset(bank:int, address:int) -> int:
    """
    Find where an address in the ROM windows is in the ROM image.

    Args:
        bank: the bank showing in the upper window. It does not matter for
              an address in the lower window.
        address: the CPU address, 0x0000 to 0x7FFF

    Returns:
        the offset into the image

    Raises:
        ValueError: when the address is not in ROM
    """
    ret:int = 0

    if (address < 0x4000):
        ret = address
    elif (address < 0x8000):
        ret = (bank * 0x4000) + (address - 0x4000)
    else:
        raise ValueError(f"{address:#06x} is not in ROM")

    return ret


MBC1_LOW_BITS:int = 0x1F
"""
How much of a write MBC1's ROM bank register keeps.
"""

MBC1_BANKS:int = 32
"""
How many ROM banks MBC1's low register reaches by itself; more needs the 2
high bits, set by a write that is not followed here.
"""

MBC2_ADDRESS_BIT:int = 0x100
"""
The bit of the address that tells MBC2's ROM bank register from its RAM
enable.
"""

MBC2_LOW_BITS:int = 0x0F
"""
How much of a write MBC2's ROM bank register keeps.
"""

MBC3_LOW_BITS:int = 0x7F
"""
How much of a write MBC3's ROM bank register keeps.
"""

MBC5_BANKS:int = 256
"""
How many ROM banks MBC5's low register reaches by itself; more needs bit 8.
"""

MBC5_HIGH_BIT:int = 0x100
"""
MBC5's ROM bank bit 8.
"""


def _masked(bank:int, rom_banks:int) -> int:
    """
    Wrap a bank number to the banks the cartridge has, as the board does by
    ignoring the bits of the number its ROM is too small for.

    Args:
        bank: the number written
        rom_banks: how many 16 KB banks the ROM has

    Returns:
        the bank that shows
    """
    ret:int = bank

    if ((rom_banks > 0) and (rom_banks & (rom_banks - 1) == 0)):
        ret = bank & (rom_banks - 1)

    return ret


def select(
    mapper:Mapper|None,
    rom_banks:int,
    address:int,
    value:int|None,
    current:int|None,
) -> tuple[bool, int|None]:
    """
    Say what a write to a ROM address does to the bank shown at 0x4000.

    Args:
        mapper: the board's mapper, or None for one with no switching
        rom_banks: how many 16 KB ROM banks the cartridge has
        address: where the write goes, 0x0000 to 0x7FFF
        value: the byte written, or None when it is not known
        current: the bank shown before, or None when it is not known

    Returns:
        whether the write is to a ROM bank register, and the bank that shows
        after it, None where that is not known (an unknown value, or a bank
        that needs a register this does not follow)
    """
    selects:bool = False
    bank:int|None = None
    name:str|None = None

    if (mapper is not None):
        name = mapper["name"]

    if ((name == "MBC1") and (0x2000 <= address < 0x4000)):
        selects = True

        if ((value is not None) and (rom_banks <= MBC1_BANKS)):
            bank = _masked((value & MBC1_LOW_BITS) or 1, rom_banks)
    elif (
        (name == "MBC2") and
        (address < 0x4000) and
        (address & MBC2_ADDRESS_BIT)
    ):
        selects = True

        if (value is not None):
            bank = _masked((value & MBC2_LOW_BITS) or 1, rom_banks)
    elif ((name == "MBC3") and (0x2000 <= address < 0x4000)):
        selects = True

        if (value is not None):
            bank = _masked((value & MBC3_LOW_BITS) or 1, rom_banks)
    elif ((name == "MBC5") and (0x2000 <= address < 0x3000)):
        selects = True

        if (value is not None):
            if (rom_banks <= MBC5_BANKS):
                bank = _masked(value, rom_banks)
            elif (current is not None):
                bank = (current & MBC5_HIGH_BIT) | value
    elif ((name == "MBC5") and (0x3000 <= address < 0x4000)):
        selects = True

        # Bit 8 only matters to a ROM of more than 256 banks.
        if (rom_banks <= MBC5_BANKS):
            bank = current
        elif ((value is not None) and (current is not None)):
            bank = (current & 0xFF) | ((value & 1) * MBC5_HIGH_BIT)

    ret:tuple[bool, int|None] = (selects, bank)

    return ret
