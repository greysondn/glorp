"""
The Game Boy and Game Boy Color cartridge header.

Every cartridge carries a header at 0x0100 to 0x014F, between the interrupt
vectors and the program. The first four bytes are the entry point, a jump;
the rest says what the board is and carries two checksums, one of which the
console's boot code checks and refuses to start without.

The logo that follows the entry point is Nintendo's graphic, and the boot
code compares it with its own copy. It is not stored here: building a header
takes the logo as an argument, and a real one comes from a cartridge the
caller already has.
"""

from enum import Enum
from typing import TypedDict

HEADER_START:int = 0x0100
"""
Where the header starts: the entry point.
"""

LOGO_START:int = 0x0104
"""
Where the logo starts.
"""

LOGO_SIZE:int = 48
"""
Bytes in the logo.
"""

TITLE_START:int = 0x0134
"""
Where the title starts.
"""

TITLE_SIZE_DMG:int = 16
"""
Bytes in the title on the original Game Boy. A Color game shortens it to 11
and uses the bytes after it for a manufacturer code and the Color flag.
"""

TITLE_SIZE_CGB:int = 11
"""
Bytes in the title when the Color flag is present.
"""

CGB_FLAG_OFFSET:int = 0x0143
"""
Where the Color flag is.
"""

SGB_FLAG_OFFSET:int = 0x0146
"""
Where the Super Game Boy flag is. 0x03 means the game uses the Super Game
Boy's extra features.
"""

TYPE_OFFSET:int = 0x0147
"""
Where the cartridge type byte is.
"""

ROM_SIZE_OFFSET:int = 0x0148
"""
Where the ROM size byte is.
"""

RAM_SIZE_OFFSET:int = 0x0149
"""
Where the RAM size byte is.
"""

DESTINATION_OFFSET:int = 0x014A
"""
Where the destination byte is: 0 for Japan, 1 for everywhere else.
"""

OLD_LICENSEE_OFFSET:int = 0x014B
"""
Where the old licensee code is. 0x33 says the real one is the new licensee
code at 0x0144.
"""

VERSION_OFFSET:int = 0x014C
"""
Where the version byte is.
"""

HEADER_CHECKSUM_OFFSET:int = 0x014D
"""
Where the header checksum is. The boot code checks it.
"""

GLOBAL_CHECKSUM_OFFSET:int = 0x014E
"""
Where the two byte global checksum is, high byte first. Nothing checks it.
"""

HEADER_END:int = 0x0150
"""
One past the header's last byte.
"""

ROM_BANK_SIZE:int = 0x4000
"""
Bytes in one ROM bank.
"""

RAM_BANK_SIZE:int = 0x2000
"""
Bytes in one cartridge RAM bank.
"""


class CgbSupport(Enum):
    """
    What the Color flag says about the game.
    """

    NONE = "original Game Boy only"
    DUAL = "runs on both, in colour on a Color"
    ONLY = "Game Boy Color only"


CARTRIDGE_TYPES:dict[int, str] = {
    0x00: "ROM only",
    0x01: "MBC1",
    0x02: "MBC1 + RAM",
    0x03: "MBC1 + RAM + battery",
    0x05: "MBC2",
    0x06: "MBC2 + battery",
    0x08: "ROM + RAM",
    0x09: "ROM + RAM + battery",
    0x0B: "MMM01",
    0x0C: "MMM01 + RAM",
    0x0D: "MMM01 + RAM + battery",
    0x0F: "MBC3 + timer + battery",
    0x10: "MBC3 + timer + RAM + battery",
    0x11: "MBC3",
    0x12: "MBC3 + RAM",
    0x13: "MBC3 + RAM + battery",
    0x19: "MBC5",
    0x1A: "MBC5 + RAM",
    0x1B: "MBC5 + RAM + battery",
    0x1C: "MBC5 + rumble",
    0x1D: "MBC5 + rumble + RAM",
    0x1E: "MBC5 + rumble + RAM + battery",
    0x20: "MBC6",
    0x22: "MBC7 + sensor + rumble + RAM + battery",
    0xFC: "Pocket Camera",
    0xFD: "Bandai TAMA5",
    0xFE: "HuC3",
    0xFF: "HuC1 + RAM + battery",
}
"""
The cartridge type byte, and the board it names.
"""

RAM_SIZES:dict[int, int] = {
    0x00: 0,
    0x01: 2 * 1024,
    0x02: 8 * 1024,
    0x03: 32 * 1024,
    0x04: 128 * 1024,
    0x05: 64 * 1024,
}
"""
The RAM size byte, and the bytes of cartridge RAM it names. 0x01 is listed in
the documentation but was never used by a board.
"""


class GbHeader(TypedDict):
    """
    What a Game Boy header says about the cartridge.

    Keys:
        title: the title, with the padding removed
        cgb_support: what the Color flag says
        has_sgb: whether the game uses the Super Game Boy's features
        cartridge_type: the type byte
        cartridge_name: the board the type byte names, or "unknown"
        rom_size: bytes of ROM the header declares
        rom_banks: the same, in 16 KB banks
        ram_size: bytes of cartridge RAM the header declares
        is_japan: whether the destination byte says Japan
        version: the version byte
        header_checksum: the stored header checksum
        is_header_checksum_valid: whether the stored checksum is right
    """

    title:str
    cgb_support:CgbSupport
    has_sgb:bool
    cartridge_type:int
    cartridge_name:str
    rom_size:int
    rom_banks:int
    ram_size:int
    is_japan:bool
    version:int
    header_checksum:int
    is_header_checksum_valid:bool


def header_checksum(data:bytes) -> int:
    """
    Work out the header checksum the boot code expects.

    It subtracts each byte from 0x0134 to 0x014C, and one more for each,
    from zero, and keeps the low byte.

    Args:
        data: the ROM, at least up to 0x014C

    Returns:
        the checksum

    Raises:
        ValueError: when the ROM is too short
    """
    if (len(data) <= HEADER_CHECKSUM_OFFSET):
        raise ValueError("The ROM is too short to hold a header")

    ret:int = 0

    for index in range(TITLE_START, HEADER_CHECKSUM_OFFSET):
        ret = (ret - data[index] - 1) & 0xFF

    return ret


def global_checksum(data:bytes) -> int:
    """
    Work out the global checksum: the sum of every byte of the ROM except the
    two checksum bytes themselves, modulo 65536. No console checks it.

    Args:
        data: the whole ROM

    Returns:
        the checksum

    Raises:
        ValueError: when the ROM is too short to hold a header
    """
    if (len(data) < HEADER_END):
        raise ValueError("The ROM is too short to hold a header")

    total:int = sum(data)
    total = total - data[GLOBAL_CHECKSUM_OFFSET]
    total = total - data[GLOBAL_CHECKSUM_OFFSET + 1]

    ret:int = total & 0xFFFF

    return ret


def write_checksums(image:bytearray) -> None:
    """
    Store the header checksum and then the global checksum in a ROM image.
    The order matters: the global checksum counts the header checksum.

    Args:
        image: the ROM, which this changes
    """
    image[HEADER_CHECKSUM_OFFSET] = header_checksum(bytes(image))

    checksum:int = global_checksum(bytes(image))
    image[GLOBAL_CHECKSUM_OFFSET:GLOBAL_CHECKSUM_OFFSET + 2] = (
        checksum.to_bytes(2, "big")
    )


def parse_header(data:bytes) -> GbHeader:
    """
    Read a cartridge header.

    Args:
        data: the ROM, at least up to 0x014F

    Returns:
        what the header says

    Raises:
        ValueError: when the ROM is too short
    """
    if (len(data) < HEADER_END):
        raise ValueError("The ROM is too short to hold a header")

    cgb_support:CgbSupport = _cgb_support(data[CGB_FLAG_OFFSET])
    title_size:int = TITLE_SIZE_DMG

    if (cgb_support != CgbSupport.NONE):
        title_size = TITLE_SIZE_CGB

    raw_title:bytes = data[TITLE_START:TITLE_START + title_size]
    cartridge_type:int = data[TYPE_OFFSET]
    rom_size:int = (32 * 1024) << data[ROM_SIZE_OFFSET]

    ret:GbHeader = {
        "title": raw_title.rstrip(b"\x00").decode("ascii", "replace"),
        "cgb_support": cgb_support,
        "has_sgb": (data[SGB_FLAG_OFFSET] == 0x03),
        "cartridge_type": cartridge_type,
        "cartridge_name": CARTRIDGE_TYPES.get(cartridge_type, "unknown"),
        "rom_size": rom_size,
        "rom_banks": rom_size // ROM_BANK_SIZE,
        "ram_size": RAM_SIZES.get(data[RAM_SIZE_OFFSET], 0),
        "is_japan": (data[DESTINATION_OFFSET] == 0),
        "version": data[VERSION_OFFSET],
        "header_checksum": data[HEADER_CHECKSUM_OFFSET],
        "is_header_checksum_valid": (
            data[HEADER_CHECKSUM_OFFSET] == header_checksum(data)
        ),
    }

    return ret


def _cgb_support(flag:int) -> CgbSupport:
    """
    Read the Color flag.

    Args:
        flag: the byte at 0x0143

    Returns:
        what it says. 0x80 is a game that runs on both, 0xC0 a Color-only
        game, and anything else an original Game Boy game.
    """
    ret:CgbSupport = CgbSupport.NONE

    if (flag == 0x80):
        ret = CgbSupport.DUAL
    elif (flag == 0xC0):
        ret = CgbSupport.ONLY

    return ret
