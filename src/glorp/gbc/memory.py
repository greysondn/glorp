"""
The Game Boy's memory map and hardware registers, with the Color's additions.

The address space is 16 bit. The cartridge fills the bottom and the
external RAM window, the console's own memory the rest, and the hardware
registers sit in the high page at 0xFF00. The Game Boy Color adds a second bank
of video memory, seven more banks of work RAM and a block of registers; the
original Game Boy has none of them.
"""

from ..machine.memory import (
    MemoryMap,
    MemoryRegion,
    RegionKind,
)

REGIONS:list[MemoryRegion] = [
    {
        "name": "ROM bank 0",
        "start": 0x0000,
        "end": 0x4000,
        "kind": RegionKind.ROM,
        "note": (
            "Always the first bank. The restart and interrupt vectors are " +
            "here, at 0x0000 to 0x0067, and the entry point at 0x0100."
        ),
    },
    {
        "name": "ROM bank N",
        "start": 0x4000,
        "end": 0x8000,
        "kind": RegionKind.ROM,
        "note": (
            "The bank the mapper has switched in. Writes here and to ROM " +
            "bank 0 reach the mapper's registers."
        ),
    },
    {
        "name": "video RAM",
        "start": 0x8000,
        "end": 0xA000,
        "kind": RegionKind.VIDEO,
        "note": (
            "Tiles and two background maps. A Color has two banks, picked " +
            "by VBK; bank 1 holds tile attributes and more tiles. Not " +
            "readable or writable while the picture chip is drawing."
        ),
    },
    {
        "name": "cartridge RAM",
        "start": 0xA000,
        "end": 0xC000,
        "kind": RegionKind.RAM,
        "note": "Battery RAM or a mapper's clock, when the board has it.",
    },
    {
        "name": "work RAM bank 0",
        "start": 0xC000,
        "end": 0xD000,
        "kind": RegionKind.RAM,
    },
    {
        "name": "work RAM bank N",
        "start": 0xD000,
        "end": 0xE000,
        "kind": RegionKind.RAM,
        "note": "A Color picks banks 1 to 7 with SVBK. Others have one.",
    },
    {
        "name": "echo RAM",
        "start": 0xE000,
        "end": 0xFE00,
        "kind": RegionKind.RAM,
        "mirror_of": 0xC000,
        "mirror_size": 0x2000,
        "note": "A mirror of work RAM. Games should not use it.",
    },
    {
        "name": "sprite attribute memory",
        "start": 0xFE00,
        "end": 0xFEA0,
        "kind": RegionKind.VIDEO,
        "note": (
            "40 sprites of 4 bytes (y, x, tile, attributes). Filled by " +
            "writing 0xFF46 for a DMA from a page of RAM."
        ),
    },
    {
        "name": "not usable",
        "start": 0xFEA0,
        "end": 0xFF00,
        "kind": RegionKind.UNMAPPED,
    },
    {
        "name": "I/O registers",
        "start": 0xFF00,
        "end": 0xFF80,
        "kind": RegionKind.REGISTERS,
    },
    {
        "name": "high RAM",
        "start": 0xFF80,
        "end": 0xFFFF,
        "kind": RegionKind.RAM,
        "note": (
            "Fast RAM the CPU can reach while a DMA is running. The OAM " +
            "DMA routine has to run from here."
        ),
    },
    {
        "name": "interrupt enable",
        "start": 0xFFFF,
        "end": 0x10000,
        "kind": RegionKind.REGISTERS,
    },
]
"""
The Game Boy's address space.
"""

MEMORY_MAP:MemoryMap = MemoryMap("Game Boy", REGIONS)
"""
The Game Boy's memory map.
"""

REGISTERS:dict[str, int] = {
    "JOYP": 0xFF00,
    "SB": 0xFF01,
    "SC": 0xFF02,
    "DIV": 0xFF04,
    "TIMA": 0xFF05,
    "TMA": 0xFF06,
    "TAC": 0xFF07,
    "IF": 0xFF0F,
    "NR10": 0xFF10,
    "NR11": 0xFF11,
    "NR12": 0xFF12,
    "NR13": 0xFF13,
    "NR14": 0xFF14,
    "NR21": 0xFF16,
    "NR22": 0xFF17,
    "NR23": 0xFF18,
    "NR24": 0xFF19,
    "NR30": 0xFF1A,
    "NR31": 0xFF1B,
    "NR32": 0xFF1C,
    "NR33": 0xFF1D,
    "NR34": 0xFF1E,
    "NR41": 0xFF20,
    "NR42": 0xFF21,
    "NR43": 0xFF22,
    "NR44": 0xFF23,
    "NR50": 0xFF24,
    "NR51": 0xFF25,
    "NR52": 0xFF26,
    "LCDC": 0xFF40,
    "STAT": 0xFF41,
    "SCY": 0xFF42,
    "SCX": 0xFF43,
    "LY": 0xFF44,
    "LYC": 0xFF45,
    "DMA": 0xFF46,
    "BGP": 0xFF47,
    "OBP0": 0xFF48,
    "OBP1": 0xFF49,
    "WY": 0xFF4A,
    "WX": 0xFF4B,
    "IE": 0xFFFF,
}
"""
The registers every Game Boy has. NR10 to NR52 are the four sound channels
(pulse with sweep, pulse, wave, noise) and the master controls; wave RAM is
at 0xFF30 to 0xFF3F.
"""

COLOR_REGISTERS:dict[str, int] = {
    "KEY1": 0xFF4D,
    "VBK": 0xFF4F,
    "HDMA1": 0xFF51,
    "HDMA2": 0xFF52,
    "HDMA3": 0xFF53,
    "HDMA4": 0xFF54,
    "HDMA5": 0xFF55,
    "RP": 0xFF56,
    "BCPS": 0xFF68,
    "BCPD": 0xFF69,
    "OCPS": 0xFF6A,
    "OCPD": 0xFF6B,
    "OPRI": 0xFF6C,
    "SVBK": 0xFF70,
}
"""
The registers only a Color has: KEY1 the double speed switch, VBK the video
RAM bank, HDMA1 to HDMA5 the DMA into video RAM, RP the infrared port, BCPS
to OCPD the colour palette ports (index then data, 64 bytes each for
background and sprites), OPRI the sprite priority mode and SVBK the work RAM
bank.
"""

WAVE_RAM_START:int = 0xFF30
"""
Where the 16 bytes of wave channel samples start.
"""

LCDC_BITS:dict[str, int] = {
    "BACKGROUND_ENABLE": 0x01,
    "SPRITES_ENABLE": 0x02,
    "SPRITES_8X16": 0x04,
    "BACKGROUND_MAP_9C00": 0x08,
    "TILE_DATA_8000": 0x10,
    "WINDOW_ENABLE": 0x20,
    "WINDOW_MAP_9C00": 0x40,
    "LCD_ENABLE": 0x80,
}
"""
LCDC's bits, as masks. With TILE_DATA_8000 clear, background tile numbers
are signed and count from 0x9000, so 0 to 127 are at 0x9000 and 128 to 255
at 0x8800. On the original Game Boy BACKGROUND_ENABLE also gates the window;
on a Color it only sets the priority of background over sprites.
"""

DISPLAY_WIDTH:int = 160
"""
Pixels across the screen.
"""

DISPLAY_HEIGHT:int = 144
"""
Pixels down the screen. Lines 144 to 153 are the vertical blank.
"""

LINES_PER_FRAME:int = 154
"""
Lines the picture chip counts in a frame, drawn and not.
"""

CLOCK_HZ:int = 4194304
"""
The CPU clock at single speed. A Color can double it.
"""

OAM_DMA_STUB:bytes = bytes.fromhex("3E C0 E0 46 3E 28 3D 20 FD C9")
"""
The ten byte routine games copy to high RAM to run the sprite DMA: load the
page of the sprite buffer, write it to DMA, then wait out the 160 cycles the
transfer takes in a loop, because the CPU can only read high RAM until it is
done. 0xC0 is the page; games with their buffer elsewhere change that byte.

It is machine code kept in the package as a decided exception to "The legal
line" in docs/why/legal-line.md, which covers this constant and nothing else.
"""
