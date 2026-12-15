"""
The NES cartridge boards (mappers) a translator meets most, and how each is
told which bank to show.

A mapper is the logic on the cartridge that swaps banks of ROM into the
CPU's and PPU's windows. The CPU controls it by writing to ROM addresses, so
a store into 0x8000 to 0xFFFF is not a store at all: it is a bank switch.
Finding those stores is the first job of translating a game with a mapper.

The numbers are the ones iNES files use. Only boards seen often enough to be
worth a line are listed; the full list is in the NES development wiki.
"""

from typing import TypedDict


class Mapper(TypedDict):
    """
    What a translator needs to know about one board.

    Keys:
        name: the board, or the chip on it
        prg_window: bytes of program ROM one bank switch changes. Zero when
                    the board does not switch it.
        chr_window: bytes of character ROM one bank switch changes. Zero
                    when the board does not switch it.
        registers: where the bank switch writes go and what they do, as a
                   person would say it
        has_irq: whether the board can interrupt the CPU, for scanline
                 splits
        has_audio: whether the board adds sound channels of its own
    """

    name:str
    prg_window:int
    chr_window:int
    registers:str
    has_irq:bool
    has_audio:bool


MAPPERS:dict[int, Mapper] = {
    0: {
        "name": "NROM",
        "prg_window": 0,
        "chr_window": 0,
        "registers": "None. 16 KB or 32 KB of program, 8 KB of character.",
        "has_irq": False,
        "has_audio": False,
    },
    1: {
        "name": "MMC1",
        "prg_window": 16 * 1024,
        "chr_window": 4 * 1024,
        "registers": (
            "Any write to 0x8000-0xFFFF shifts one bit into a 5 bit " +
            "register; the fifth write picks the register by its address " +
            "(0x8000 control, 0xA000 and 0xC000 character banks, 0xE000 " +
            "program bank). A write with bit 7 set resets the shift."
        ),
        "has_irq": False,
        "has_audio": False,
    },
    2: {
        "name": "UxROM",
        "prg_window": 16 * 1024,
        "chr_window": 0,
        "registers": (
            "A write to 0x8000-0xFFFF picks the bank at 0x8000. The last " +
            "bank stays at 0xC000. Character memory is RAM."
        ),
        "has_irq": False,
        "has_audio": False,
    },
    3: {
        "name": "CNROM",
        "prg_window": 0,
        "chr_window": 8 * 1024,
        "registers": (
            "A write to 0x8000-0xFFFF picks the 8 KB character bank."
        ),
        "has_irq": False,
        "has_audio": False,
    },
    4: {
        "name": "MMC3",
        "prg_window": 8 * 1024,
        "chr_window": 1024,
        "registers": (
            "0x8000 picks which bank register the next write to 0x8001 " +
            "sets; 0xA000 sets mirroring; 0xA001 protects the program RAM; " +
            "0xC000 and 0xC001 set the scanline counter's reload value and " +
            "reload it; 0xE000 and 0xE001 turn its interrupt off and on."
        ),
        "has_irq": True,
        "has_audio": False,
    },
    5: {
        "name": "MMC5",
        "prg_window": 8 * 1024,
        "chr_window": 1024,
        "registers": (
            "Registers at 0x5000-0x5FFF: banking modes, extra RAM, a " +
            "scanline counter, a hardware multiplier and two pulse " +
            "channels."
        ),
        "has_irq": True,
        "has_audio": True,
    },
    7: {
        "name": "AxROM",
        "prg_window": 32 * 1024,
        "chr_window": 0,
        "registers": (
            "A write to 0x8000-0xFFFF picks the 32 KB bank (low bits) and " +
            "which single screen is shown (bit 4)."
        ),
        "has_irq": False,
        "has_audio": False,
    },
    9: {
        "name": "MMC2",
        "prg_window": 8 * 1024,
        "chr_window": 4 * 1024,
        "registers": (
            "0xA000 picks the program bank; 0xB000-0xE000 pick character " +
            "banks, switched automatically when the picture reads certain " +
            "tiles."
        ),
        "has_irq": False,
        "has_audio": False,
    },
    10: {
        "name": "MMC4",
        "prg_window": 16 * 1024,
        "chr_window": 4 * 1024,
        "registers": "Like MMC2, with a 16 KB program bank.",
        "has_irq": False,
        "has_audio": False,
    },
    11: {
        "name": "Color Dreams",
        "prg_window": 32 * 1024,
        "chr_window": 8 * 1024,
        "registers": (
            "A write to 0x8000-0xFFFF: low bits pick the 32 KB program " +
            "bank, high bits the 8 KB character bank."
        ),
        "has_irq": False,
        "has_audio": False,
    },
    19: {
        "name": "Namco 163",
        "prg_window": 8 * 1024,
        "chr_window": 1024,
        "registers": (
            "Registers across 0x5000-0xFFFF: banks, an interrupt counter " +
            "and up to 8 wavetable channels."
        ),
        "has_irq": True,
        "has_audio": True,
    },
    24: {
        "name": "VRC6 (A)",
        "prg_window": 8 * 1024,
        "chr_window": 1024,
        "registers": (
            "Banks, an interrupt counter, and two pulse channels and a " +
            "sawtooth channel."
        ),
        "has_irq": True,
        "has_audio": True,
    },
    26: {
        "name": "VRC6 (B)",
        "prg_window": 8 * 1024,
        "chr_window": 1024,
        "registers": "Mapper 24 with two address lines swapped.",
        "has_irq": True,
        "has_audio": True,
    },
    66: {
        "name": "GxROM",
        "prg_window": 32 * 1024,
        "chr_window": 8 * 1024,
        "registers": (
            "A write to 0x8000-0xFFFF: bits 4 and 5 pick the 32 KB program " +
            "bank, bits 0 and 1 the 8 KB character bank."
        ),
        "has_irq": False,
        "has_audio": False,
    },
    69: {
        "name": "FME-7 / Sunsoft 5B",
        "prg_window": 8 * 1024,
        "chr_window": 1024,
        "registers": (
            "0x8000 picks a command, 0xA000 gives it its value: banks, " +
            "mirroring and a cycle counting interrupt. The 5B adds three " +
            "tone channels."
        ),
        "has_irq": True,
        "has_audio": True,
    },
    85: {
        "name": "VRC7",
        "prg_window": 8 * 1024,
        "chr_window": 1024,
        "registers": (
            "Banks, an interrupt counter, and an FM synthesis chip with " +
            "six channels. The FM is not something a plain sample player " +
            "can stand in for."
        ),
        "has_irq": True,
        "has_audio": True,
    },
}
"""
The boards, by iNES mapper number.
"""


def mapper_for(number:int) -> Mapper:
    """
    Look a mapper up.

    Args:
        number: the iNES mapper number

    Returns:
        the board

    Raises:
        ValueError: when the board is not in the table
    """
    if (number not in MAPPERS):
        raise ValueError(f"Mapper {number} is not in glorp's table")

    ret:Mapper = MAPPERS[number]

    return ret
