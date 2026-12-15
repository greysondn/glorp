"""
The iNES cartridge file format: a 16 byte header, then the program ROM and
the character ROM.

The format was made for emulators, not the hardware: the header describes
the cartridge's board (its mapper, mirroring wiring and battery) in a few
bits. This module reads both revisions, iNES and NES 2.0, and writes the
first.
"""

from enum import Enum
from typing import TypedDict

MAGIC:bytes = b"NES\x1a"
"""
The four bytes every iNES file starts with.
"""

HEADER_SIZE:int = 16
"""
Bytes in the header.
"""

TRAINER_SIZE:int = 512
"""
Bytes in the trainer, a block some copiers put between the header and the
program ROM. Almost no file has one.
"""

PRG_BANK_SIZE:int = 16 * 1024
"""
Bytes in one unit of program ROM, as the header counts it.
"""

CHR_BANK_SIZE:int = 8 * 1024
"""
Bytes in one unit of character ROM, as the header counts it.
"""

NES2_FLAG:int = 0x08
"""
The value of the two bits (mask 0x0C) in byte 7 that mark a NES 2.0 header.
"""

NES2_FLAG_MASK:int = 0x0C
"""
The mask over byte 7 that holds the NES 2.0 marker.
"""


class Mirroring(Enum):
    """
    How the console's two nametables are wired to the four screens.
    """

    HORIZONTAL = "horizontal"
    """
    Screens side by side repeat vertically: the picture scrolls up and down.
    """

    VERTICAL = "vertical"
    """
    Screens one above the other repeat: the picture scrolls left and right.
    """

    FOUR_SCREEN = "four screen"
    """
    The cartridge brings its own memory, so all four screens are separate.
    """


class InesHeader(TypedDict):
    """
    What an iNES header says about the cartridge.

    Keys:
        is_nes2: whether the header is the NES 2.0 revision
        prg_banks: program ROM, in 16 KB units
        chr_banks: character ROM, in 8 KB units. Zero means the board has
                   character RAM instead.
        mapper: the board's mapper number
        submapper: the NES 2.0 submapper, or 0
        mirroring: how the screens are wired
        has_battery: whether the program RAM is battery backed
        has_trainer: whether a 512 byte trainer follows the header
        prg_ram_size: bytes of program RAM, when the header says. iNES says
                      it in 8 KB units in byte 8, with zero meaning one unit.
    """

    is_nes2:bool
    prg_banks:int
    chr_banks:int
    mapper:int
    submapper:int
    mirroring:Mirroring
    has_battery:bool
    has_trainer:bool
    prg_ram_size:int


def parse_header(data:bytes) -> InesHeader:
    """
    Read the header of an iNES file.

    Args:
        data: the file, or at least its first 16 bytes

    Returns:
        what the header says

    Raises:
        ValueError: when the file is too short, does not start with the
                    magic bytes, or uses a NES 2.0 size this module does not
                    read (the exponent form)
    """
    if (len(data) < HEADER_SIZE):
        raise ValueError("An iNES header is 16 bytes")

    if (data[0:4] != MAGIC):
        raise ValueError("Not an iNES file: the magic bytes are wrong")

    flags6:int = data[6]
    flags7:int = data[7]

    is_nes2:bool = ((flags7 & NES2_FLAG_MASK) == NES2_FLAG)

    mirroring:Mirroring = Mirroring.HORIZONTAL

    if ((flags6 & 0x08) != 0):
        mirroring = Mirroring.FOUR_SCREEN
    elif ((flags6 & 0x01) != 0):
        mirroring = Mirroring.VERTICAL

    ret:InesHeader = {
        "is_nes2": is_nes2,
        "prg_banks": data[4],
        "chr_banks": data[5],
        "mapper": (flags7 & 0xF0) | (flags6 >> 4),
        "submapper": 0,
        "mirroring": mirroring,
        "has_battery": ((flags6 & 0x02) != 0),
        "has_trainer": ((flags6 & 0x04) != 0),
        "prg_ram_size": max(data[8], 1) * 8 * 1024,
    }

    if (is_nes2):
        _read_nes2_extras(data, ret)

    return ret


def build_header(
    prg_banks:int,
    chr_banks:int,
    mapper:int=0,
    mirroring:Mirroring=Mirroring.HORIZONTAL,
    has_battery:bool=False,
) -> bytes:
    """
    Write an iNES header (the first revision).

    Args:
        prg_banks: program ROM, in 16 KB units, 1 to 255
        chr_banks: character ROM, in 8 KB units, 0 to 255
        mapper: the mapper number, 0 to 255
        mirroring: how the screens are wired
        has_battery: whether the program RAM is battery backed

    Returns:
        the 16 header bytes

    Raises:
        ValueError: when a value does not fit its byte
    """
    for name, value in (
        ("prg_banks", prg_banks),
        ("chr_banks", chr_banks),
        ("mapper", mapper),
    ):
        if ((value < 0) or (value > 255)):
            raise ValueError(f"{name} {value} does not fit in a byte")

    flags6:int = (mapper & 0x0F) << 4

    if (mirroring == Mirroring.VERTICAL):
        flags6 = flags6 | 0x01
    elif (mirroring == Mirroring.FOUR_SCREEN):
        flags6 = flags6 | 0x08

    if (has_battery):
        flags6 = flags6 | 0x02

    flags7:int = mapper & 0xF0

    ret:bytes = (
        MAGIC +
        bytes([prg_banks, chr_banks, flags6, flags7]) +
        bytes(8)
    )

    return ret


def split_image(data:bytes) -> tuple[InesHeader, bytes, bytes]:
    """
    Cut an iNES file into its header, program ROM and character ROM.

    Args:
        data: the whole file

    Returns:
        the parsed header, the program ROM and the character ROM. The
        character ROM is empty for a board with character RAM.

    Raises:
        ValueError: when the header is bad or the file is shorter than the
                    header says
    """
    header:InesHeader = parse_header(data)

    start:int = HEADER_SIZE

    if (header["has_trainer"]):
        start = start + TRAINER_SIZE

    prg_end:int = start + (header["prg_banks"] * PRG_BANK_SIZE)
    chr_end:int = prg_end + (header["chr_banks"] * CHR_BANK_SIZE)

    if (len(data) < chr_end):
        raise ValueError(
            f"The header wants {chr_end} bytes, the file has {len(data)}"
        )

    ret:tuple[InesHeader, bytes, bytes] = (
        header,
        data[start:prg_end],
        data[prg_end:chr_end],
    )

    return ret


def _read_nes2_extras(data:bytes, header:InesHeader) -> None:
    """
    Add what a NES 2.0 header says over an iNES one: a wider mapper number,
    a submapper, larger ROM sizes and RAM sizes in shifts.

    Args:
        data: the file
        header: the header read so far, which this changes

    Raises:
        ValueError: when a ROM size is in the exponent form (its top nibble
                    is 0xF), which this module does not read
    """
    header["mapper"] = header["mapper"] | ((data[8] & 0x0F) << 8)
    header["submapper"] = data[8] >> 4

    prg_high:int = data[9] & 0x0F
    chr_high:int = data[9] >> 4

    if ((prg_high == 0x0F) or (chr_high == 0x0F)):
        raise ValueError("NES 2.0 exponent sizes are not supported")

    header["prg_banks"] = (prg_high << 8) | data[4]
    header["chr_banks"] = (chr_high << 8) | data[5]

    # A RAM size is a shift: 64 shifted left that many times, and zero means
    # none. The low nibble is the plain RAM and the high nibble the battery
    # backed RAM. The header gets the two added up.
    header["prg_ram_size"] = (
        _ram_size(data[10] & 0x0F) +
        _ram_size(data[10] >> 4)
    )


def _ram_size(shift:int) -> int:
    """
    Turn a NES 2.0 RAM size shift into bytes.

    Args:
        shift: the nibble from the header

    Returns:
        the size in bytes, 0 when the shift is 0
    """
    ret:int = 0

    if (shift != 0):
        ret = 64 << shift

    return ret
