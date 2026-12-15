"""
How the SNES's 24 bit address space maps onto a cartridge.

An address is a bank byte and a 16 bit offset. The system areas (work RAM,
the chips' registers) are the same on every cartridge; where the ROM and
battery RAM appear depends on the board's layout. The two real layouts are
handled here: LoROM, which shows 32 KB of ROM in the upper half of each
bank, and HiROM, which shows 64 KB in each bank. ExHiROM and boards with
extra mapping chips are not.
"""

from ..machine.memory import RegionKind
from .header import MapLayout

BANK_SIZE_LOROM:int = 0x8000
"""
Bytes of ROM one LoROM bank shows.
"""

BANK_SIZE_HIROM:int = 0x10000
"""
Bytes of ROM one HiROM bank shows.
"""

WORK_RAM_SIZE:int = 0x20000
"""
Bytes of work RAM: banks 0x7E and 0x7F.
"""

FAST_BANK_BIT:int = 0x80
"""
The bank bit that picks the fast mirror of a ROM bank, for a cartridge whose
header says it is fast. The banks without it are always slow.
"""


def rom_offset(address:int, layout:MapLayout) -> int:
    """
    Find where an address reads in the ROM image.

    Args:
        address: the 24 bit address
        layout: how the ROM is wired

    Returns:
        the offset into the image, without any copier header. Mirrors give
        the same offset as the original.

    Raises:
        ValueError: when the address does not read the ROM on this layout,
                    or the layout is not supported
    """
    bank:int = address >> 16
    offset:int = address & 0xFFFF

    ret:int = 0

    match layout:
        case MapLayout.LOROM:
            if (offset < 0x8000):
                raise ValueError(f"{address:#08x} is not ROM in LoROM")

            ret = ((bank & 0x7F) * BANK_SIZE_LOROM) + (offset - 0x8000)
        case MapLayout.HIROM:
            if (_is_hirom_rom(bank, offset)):
                ret = ((bank & 0x3F) * BANK_SIZE_HIROM) + offset
            else:
                raise ValueError(f"{address:#08x} is not ROM in HiROM")
        case _:
            raise ValueError(f"{layout.value} is not supported")

    return ret


def address_of(
    offset:int,
    layout:MapLayout,
    *,
    is_fast:bool=False,
) -> int:
    """
    Find an address that reads a byte of the ROM image. It is the inverse of
    rom_offset, and picks one of the mirrors.

    Args:
        offset: the offset into the image, without any copier header
        layout: how the ROM is wired
        is_fast: whether to use the mirror in banks 0x80 and up, which a
                 fast ROM reads at the fast speed

    Returns:
        the 24 bit address. For LoROM it is in the low banks, 0x00 to 0x7D,
        and for HiROM in the 0xC0 banks: where the cartridge shows the whole
        bank.

    Raises:
        ValueError: when the layout is not supported
    """
    ret:int = 0

    match layout:
        case MapLayout.LOROM:
            bank:int = offset // BANK_SIZE_LOROM
            ret = (bank << 16) | 0x8000 | (offset % BANK_SIZE_LOROM)
        case MapLayout.HIROM:
            bank = (offset // BANK_SIZE_HIROM) | 0xC0
            ret = (bank << 16) | (offset % BANK_SIZE_HIROM)
        case _:
            raise ValueError(f"{layout.value} is not supported")

    if (is_fast):
        ret = ret | (FAST_BANK_BIT << 16)

    return ret


def classify(address:int, layout:MapLayout) -> tuple[RegionKind, str]:
    """
    Say what an address is.

    Args:
        address: the 24 bit address
        layout: how the ROM is wired

    Returns:
        what kind of thing is there, and a name for it
    """
    bank:int = address >> 16
    offset:int = address & 0xFFFF

    ret:tuple[RegionKind, str] = (RegionKind.UNMAPPED, "open bus")

    if ((bank == 0x7E) or (bank == 0x7F)):
        ret = (RegionKind.RAM, "work RAM")
    elif (_is_system_bank(bank)):
        ret = _classify_system(bank, offset, layout)
    elif (_is_cartridge_ram(bank, offset, layout)):
        ret = (RegionKind.RAM, "cartridge RAM")
    elif (_is_rom(bank, offset, layout)):
        ret = (RegionKind.ROM, "ROM")

    return ret


def _is_system_bank(bank:int) -> bool:
    """
    Tell whether a bank has the system areas in its low half.

    Args:
        bank: the bank

    Returns:
        True for banks 0x00 to 0x3F and 0x80 to 0xBF
    """
    ret:bool = ((bank < 0x40) or ((0x80 <= bank) and (bank < 0xC0)))

    return ret


def _is_hirom_rom(bank:int, offset:int) -> bool:
    """
    Tell whether an address reads ROM on a HiROM cartridge.

    Args:
        bank: the bank
        offset: the 16 bit offset

    Returns:
        True for the upper half of the system banks, and for every offset
        of banks 0x40 to 0x7D and 0xC0 to 0xFF
    """
    ret:bool = False

    if (_is_system_bank(bank)):
        ret = (offset >= 0x8000)
    else:
        ret = ((0x40 <= bank) and (bank != 0x7E) and (bank != 0x7F))

    return ret


def _is_rom(bank:int, offset:int, layout:MapLayout) -> bool:
    """
    Tell whether an address reads ROM, on a layout.

    Args:
        bank: the bank
        offset: the 16 bit offset
        layout: how the ROM is wired

    Returns:
        True when it does
    """
    ret:bool = False

    match layout:
        case MapLayout.LOROM:
            ret = ((offset >= 0x8000) and (bank != 0x7E) and (bank != 0x7F))
        case MapLayout.HIROM:
            ret = _is_hirom_rom(bank, offset)
        case _:
            ret = False

    return ret


def _is_cartridge_ram(bank:int, offset:int, layout:MapLayout) -> bool:
    """
    Tell whether an address reads the cartridge's battery RAM.

    Args:
        bank: the bank
        offset: the 16 bit offset
        layout: how the ROM is wired

    Returns:
        True when it does. On LoROM that is the lower half of banks 0x70 to
        0x7D and 0xF0 to 0xFF; on HiROM the 0x6000 window of banks 0x20 to
        0x3F and 0xA0 to 0xBF.
    """
    ret:bool = False

    # Each layout puts the battery RAM in a window of its own.
    match layout:
        case MapLayout.LOROM:
            ret = (
                ((0x70 <= (bank & 0x7F)) and ((bank & 0x7F) <= 0x7D)) and
                (offset < 0x8000)
            )
        case MapLayout.HIROM:
            ret = (
                ((0x20 <= (bank & 0x7F)) and ((bank & 0x7F) <= 0x3F)) and
                ((0x6000 <= offset) and (offset < 0x8000))
            )
        case _:
            ret = False

    return ret


def _classify_system(
    bank:int,
    offset:int,
    layout:MapLayout,
) -> tuple[RegionKind, str]:
    """
    Say what an offset is in a bank that has the system areas.

    Args:
        bank: the bank, 0x00 to 0x3F or 0x80 to 0xBF
        offset: the 16 bit offset
        layout: how the ROM is wired

    Returns:
        the kind and name
    """
    ret:tuple[RegionKind, str] = (RegionKind.UNMAPPED, "open bus")

    if (offset < 0x2000):
        ret = (RegionKind.RAM, "work RAM mirror")
    elif (offset < 0x2100):
        ret = (RegionKind.UNMAPPED, "unused")
    elif (offset < 0x2140):
        ret = (RegionKind.REGISTERS, "PPU registers")
    elif (offset < 0x2180):
        ret = (RegionKind.REGISTERS, "APU ports")
    elif (offset < 0x2184):
        ret = (RegionKind.REGISTERS, "work RAM port")
    elif (offset < 0x4000):
        ret = (RegionKind.UNMAPPED, "unused")
    elif (offset < 0x4200):
        ret = (RegionKind.REGISTERS, "joypad ports")
    elif (offset < 0x4300):
        ret = (RegionKind.REGISTERS, "CPU registers")
    elif (offset < 0x4380):
        ret = (RegionKind.REGISTERS, "DMA registers")
    elif (offset < 0x6000):
        ret = (RegionKind.EXPANSION, "expansion")
    elif (_is_cartridge_ram(bank, offset, layout)):
        ret = (RegionKind.RAM, "cartridge RAM")
    elif (offset < 0x8000):
        ret = (RegionKind.EXPANSION, "expansion")
    elif (_is_rom(bank, offset, layout)):
        ret = (RegionKind.ROM, "ROM")

    return ret
