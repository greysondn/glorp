"""
The SNES cartridge header: where it is, what it says, and its checksum.

A SNES image has no file header of its own. The cartridge carries a 64 byte
header inside the ROM, in the last bytes of the first bank the mapping mode
shows, and the interrupt vectors follow it. Some copiers put 512 extra bytes
in front of the whole image; those are not part of the cartridge.
"""

from enum import Enum
from typing import TypedDict

COPIER_HEADER_SIZE:int = 512
"""
Bytes some copiers put in front of an image.
"""

COPIER_REMAINDER:int = 0x200
"""
What a copier headered image's length leaves over when divided by 32 KB. Real
cartridge sizes are whole numbers of 32 KB banks.
"""

BANK_SIZE:int = 0x8000
"""
Bytes in one LoROM bank, which is also the smallest unit a cartridge comes
in.
"""

HEADER_LENGTH:int = 0x40
"""
Bytes in the header.
"""

TITLE_LENGTH:int = 21
"""
Bytes in the title.
"""

CHECKSUM_FILL:bytes = bytes([0xFF, 0xFF, 0x00, 0x00])
"""
What the complement and checksum fields are taken to hold while the checksum
is being worked out: the complement at its largest, the checksum at zero.
"""


class MapLayout(Enum):
    """
    How the cartridge's ROM is wired into the CPU's address space.
    """

    LOROM = "LoROM"
    """
    32 KB of ROM in the top half of each bank.
    """

    HIROM = "HiROM"
    """
    64 KB of ROM filling each bank from the top of memory.
    """

    EXHIROM = "ExHiROM"
    """
    HiROM for images past 4 MB.
    """


HEADER_OFFSETS:dict[MapLayout, int] = {
    MapLayout.LOROM: 0x007FC0,
    MapLayout.HIROM: 0x00FFC0,
    MapLayout.EXHIROM: 0x40FFC0,
}
"""
Where the header starts in an image of each layout.
"""

MAP_MODE_LAYOUTS:dict[int, MapLayout] = {
    0x0: MapLayout.LOROM,
    0x1: MapLayout.HIROM,
    0x5: MapLayout.EXHIROM,
}
"""
The low nibble of the mapping mode byte, and the layout it names. Other
values name boards with extra chips (SA-1 and the like), which this does not
cover.
"""

FAST_ROM_BIT:int = 0x10
"""
The bit of the mapping mode byte that says the ROM is fast enough to be read
at 3.58 MHz instead of 2.68 MHz.
"""

VECTOR_OFFSETS:dict[str, int] = {
    "native_cop": 0x24,
    "native_brk": 0x26,
    "native_abort": 0x28,
    "native_nmi": 0x2A,
    "native_irq": 0x2E,
    "emulation_cop": 0x34,
    "emulation_abort": 0x38,
    "emulation_nmi": 0x3A,
    "emulation_reset": 0x3C,
    "emulation_irq": 0x3E,
}
"""
Where each interrupt vector is, as an offset from the start of the header.
Native mode has no reset vector: the processor always resets into emulation
mode.
"""


MAP_MODE_BYTES:dict[MapLayout, int] = {
    MapLayout.LOROM: 0x20,
    MapLayout.HIROM: 0x21,
    MapLayout.EXHIROM: 0x25,
}
"""
The mapping mode byte of a slow cartridge of each layout.
"""

ROM_AND_BATTERY_RAM:int = 0x02
"""
The cartridge type of ROM with battery RAM. ROM alone is 0.
"""


class SnesHeader(TypedDict):
    """
    What a SNES header says about the cartridge.

    Keys:
        title: the 21 byte title, with trailing spaces removed
        layout: how the ROM is wired
        is_fast: whether the mapping mode says the ROM is fast
        map_mode: the mapping mode byte as stored
        cartridge_type: the byte that says which chips the board has
        rom_size: bytes the header declares. It rounds up: the real image
                  can be smaller.
        sram_size: bytes of battery RAM the header declares
        region: the destination code
        licensee: the old licensee code. 0x33 means the real one is in the
                  extended header.
        version: the version byte
        checksum_complement: the stored complement
        checksum: the stored checksum
    """

    title:str
    layout:MapLayout
    is_fast:bool
    map_mode:int
    cartridge_type:int
    rom_size:int
    sram_size:int
    region:int
    licensee:int
    version:int
    checksum_complement:int
    checksum:int


def copier_header_size(data:bytes) -> int:
    """
    Tell whether an image has a copier header.

    Args:
        data: the file

    Returns:
        512 when the file's length is 512 more than a whole number of
        32 KB banks, otherwise 0
    """
    ret:int = 0

    if ((len(data) % BANK_SIZE) == COPIER_REMAINDER):
        ret = COPIER_HEADER_SIZE

    return ret


def compute_checksum(data:bytes, layout:MapLayout) -> int:
    """
    Work out the checksum a cartridge should carry.

    The checksum is the sum of every byte of the ROM, modulo 65536, with the
    checksum and its complement taken as 0xFFFF and 0x0000. An image that is
    not a power of two long is treated as the largest power of two plus the
    rest, with the rest repeated until it fills a second power of two, the
    way the hardware mirrors it.

    Args:
        data: the image, without any copier header
        layout: how the ROM is wired, which says where the checksum fields
                are

    Returns:
        the checksum

    Raises:
        ValueError: when the image is too short to hold the header, or its
                    odd-sized tail does not divide the power of two evenly
    """
    offset:int = HEADER_OFFSETS[layout] + 0x1C

    if (len(data) < offset + 4):
        raise ValueError("The image is too short to hold a header")

    image:bytearray = bytearray(data)
    image[offset:offset + 4] = CHECKSUM_FILL

    power:int = 1 << (len(image).bit_length() - 1)
    total:int = sum(image[:power])

    if (power != len(image)):
        tail:bytes = bytes(image[power:])

        if ((power % len(tail)) != 0):
            raise ValueError(
                f"A tail of {len(tail)} bytes does not mirror evenly " +
                f"into {power}"
            )

        total = total + (sum(tail) * (power // len(tail)))

    ret:int = total & 0xFFFF

    return ret


def write_checksum(image:bytearray, layout:MapLayout) -> None:
    """
    Compute the checksum and store it, with its complement, in the header.

    Args:
        image: the image, without any copier header, which this changes
        layout: how the ROM is wired
    """
    checksum:int = compute_checksum(bytes(image), layout)
    offset:int = HEADER_OFFSETS[layout] + 0x1C

    image[offset:offset + 2] = (checksum ^ 0xFFFF).to_bytes(2, "little")
    image[offset + 2:offset + 4] = checksum.to_bytes(2, "little")


def build_header(
    layout:MapLayout,
    title:str,
    rom_size:int,
    sram_size:int=0,
    region:int=1,
    version:int=0,
    is_fast:bool=False,
) -> bytes:
    """
    Make the first 32 bytes of a header, up to the vectors, with the checksum
    fields as write_checksum finds them.

    Args:
        layout: how the ROM is wired
        title: up to 21 plain ASCII characters
        rom_size: bytes in the image
        sram_size: bytes of battery RAM, 0 or a power of two from 2 KB
        region: the destination code, 1 for North America
        version: the version byte
        is_fast: whether the ROM is fast

    Returns:
        the bytes

    Raises:
        ValueError: when a value does not fit its field
    """
    if (
        (len(title) > TITLE_LENGTH) or
        (not title.isascii()) or
        (not title.isprintable())
    ):
        raise ValueError(
            f"a title is at most {TITLE_LENGTH} plain ASCII characters"
        )

    if (
        (sram_size != 0) and
        ((sram_size < 0x800) or (sram_size > 0x20000) or
         ((sram_size & (sram_size - 1)) != 0))
    ):
        raise ValueError("battery RAM is 0 or a power of two, 2 KB to 128 KB")

    for name, value in (("region", region), ("version", version)):
        if ((value < 0) or (value > 0xFF)):
            raise ValueError(f"a {name} is one byte")

    mode:int = MAP_MODE_BYTES[layout]
    cartridge_type:int = 0
    sram_code:int = 0

    if (is_fast):
        mode |= FAST_ROM_BIT

    if (sram_size != 0):
        cartridge_type = ROM_AND_BATTERY_RAM
        sram_code = (sram_size // 1024).bit_length() - 1

    # The size is said in KB as a power of two, rounded up.
    rom_code:int = ((rom_size - 1) // 1024).bit_length()

    ret:bytes = (
        title.ljust(TITLE_LENGTH).encode("ascii") +
        bytes((
            mode,
            cartridge_type,
            rom_code,
            sram_code,
            region,
            0,
            version,
        )) +
        CHECKSUM_FILL
    )

    return ret


def parse_header(data:bytes, layout:MapLayout) -> SnesHeader:
    """
    Read the header of an image, assuming a layout.

    Args:
        data: the image, without any copier header
        layout: where to look for the header

    Returns:
        what the header says

    Raises:
        ValueError: when the image is too short, or the mapping mode byte
                    names a board this does not cover
    """
    start:int = HEADER_OFFSETS[layout]

    if (len(data) < start + HEADER_LENGTH):
        raise ValueError(f"The image is too short for a {layout.value} header")

    map_mode:int = data[start + 0x15]

    if ((map_mode & 0x0F) not in MAP_MODE_LAYOUTS):
        raise ValueError(f"Mapping mode {map_mode:#04x} is not covered")

    raw_title:bytes = data[start:start + TITLE_LENGTH]

    ret:SnesHeader = {
        "title": raw_title.decode("ascii", "replace").rstrip(" "),
        "layout": MAP_MODE_LAYOUTS[map_mode & 0x0F],
        "is_fast": ((map_mode & FAST_ROM_BIT) != 0),
        "map_mode": map_mode,
        "cartridge_type": data[start + 0x16],
        "rom_size": _size_from_byte(data[start + 0x17]),
        "sram_size": _size_from_byte(data[start + 0x18]),
        "region": data[start + 0x19],
        "licensee": data[start + 0x1A],
        "version": data[start + 0x1B],
        "checksum_complement": int.from_bytes(
            data[start + 0x1C:start + 0x1E],
            "little",
        ),
        "checksum": int.from_bytes(
            data[start + 0x1E:start + 0x20],
            "little",
        ),
    }

    return ret


def find_header(data:bytes) -> SnesHeader:
    """
    Find the header of an image, whichever layout it has.

    Every layout that fits the image is tried. The one whose stored checksum
    agrees with its complement and whose mapping mode names the same layout
    wins.

    Args:
        data: the image, with or without a copier header

    Returns:
        what the header says

    Raises:
        ValueError: when no layout gives a header that holds together
    """
    image:bytes = data[copier_header_size(data):]
    ret:SnesHeader|None = None

    for layout in MapLayout:
        start:int = HEADER_OFFSETS[layout]

        # Only look where the image reaches and the mode byte is one we
        # cover.
        if (
            (start + HEADER_LENGTH <= len(image)) and
            ((image[start + 0x15] & 0x0F) in MAP_MODE_LAYOUTS)
        ):
            candidate:SnesHeader = parse_header(image, layout)

            if ((ret is None) and (_is_consistent(candidate, layout))):
                ret = candidate

    if (ret is None):
        raise ValueError("No layout gives a header that holds together")

    return ret


def read_vectors(data:bytes, layout:MapLayout) -> dict[str, int]:
    """
    Read the interrupt vectors.

    Args:
        data: the image, without any copier header
        layout: where the header is

    Returns:
        each vector's name (see VECTOR_OFFSETS) and the address it holds

    Raises:
        ValueError: when the image is too short
    """
    start:int = HEADER_OFFSETS[layout]

    if (len(data) < start + HEADER_LENGTH):
        raise ValueError("The image is too short to hold the vectors")

    ret:dict[str, int] = {}

    for name, offset in VECTOR_OFFSETS.items():
        ret[name] = int.from_bytes(
            data[start + offset:start + offset + 2],
            "little",
        )

    return ret


def _is_consistent(header:SnesHeader, layout:MapLayout) -> bool:
    """
    Tell whether a header read at a layout's place holds together.

    Args:
        header: the header
        layout: the layout it was read for

    Returns:
        True when the checksum and its complement add to 0xFFFF and the
        mapping mode names that same layout
    """
    ret:bool = (
        ((header["checksum"] + header["checksum_complement"]) == 0xFFFF) and
        (header["layout"] == layout)
    )

    return ret


def _size_from_byte(code:int) -> int:
    """
    Turn a header size byte into bytes.

    Args:
        code: the byte: a power of two, in kilobytes

    Returns:
        the size in bytes, or 0 when the byte is 0
    """
    ret:int = 0

    if (code != 0):
        ret = 1024 << code

    return ret
