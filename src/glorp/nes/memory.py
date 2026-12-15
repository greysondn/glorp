"""
The NES's memory maps and hardware registers.

There are two address spaces. The CPU's is 16 bit and holds work RAM, the
chips' registers and the cartridge. The PPU (the picture chip) has its own
14 bit space, which the CPU reaches only through two registers.
"""

from ..machine.memory import (
    MemoryMap,
    MemoryRegion,
    RegionKind,
)

CPU_REGIONS:list[MemoryRegion] = [
    {
        "name": "work RAM",
        "start": 0x0000,
        "end": 0x0800,
        "kind": RegionKind.RAM,
        "note": (
            "Page 1 (0x0100) is the stack; page 2 is commonly the " +
            "sprite buffer for the OAM DMA."
        ),
    },
    {
        "name": "work RAM mirrors",
        "start": 0x0800,
        "end": 0x2000,
        "kind": RegionKind.RAM,
        "mirror_of": 0x0000,
        "mirror_size": 0x0800,
    },
    {
        "name": "PPU registers",
        "start": 0x2000,
        "end": 0x2008,
        "kind": RegionKind.REGISTERS,
    },
    {
        "name": "PPU register mirrors",
        "start": 0x2008,
        "end": 0x4000,
        "kind": RegionKind.REGISTERS,
        "mirror_of": 0x2000,
        "mirror_size": 0x0008,
    },
    {
        "name": "APU and I/O registers",
        "start": 0x4000,
        "end": 0x4018,
        "kind": RegionKind.REGISTERS,
    },
    {
        "name": "disabled APU and I/O test registers",
        "start": 0x4018,
        "end": 0x4020,
        "kind": RegionKind.UNMAPPED,
    },
    {
        "name": "cartridge expansion",
        "start": 0x4020,
        "end": 0x6000,
        "kind": RegionKind.EXPANSION,
        "note": (
            "Mapper registers and extra audio live here on some " +
            "boards."
        ),
    },
    {
        "name": "program RAM",
        "start": 0x6000,
        "end": 0x8000,
        "kind": RegionKind.RAM,
        "note": "On the cartridge, and battery backed on some boards.",
    },
    {
        "name": "program ROM",
        "start": 0x8000,
        "end": 0x10000,
        "kind": RegionKind.ROM,
        "note": (
            "A 16 KB program appears twice, at 0x8000 and 0xC000. " +
            "Writes here reach the mapper, not the ROM."
        ),
    },
]
"""
The CPU's address space.
"""

PPU_REGIONS:list[MemoryRegion] = [
    {
        "name": "pattern tables",
        "start": 0x0000,
        "end": 0x2000,
        "kind": RegionKind.VIDEO,
        "note": "Tile graphics, from the cartridge's character ROM or RAM.",
    },
    {
        "name": "nametables",
        "start": 0x2000,
        "end": 0x3000,
        "kind": RegionKind.VIDEO,
        "note": (
            "Four screens of 960 tile numbers and 64 attribute bytes. " +
            "The console has memory for two; mirroring decides which."
        ),
    },
    {
        "name": "nametable mirrors",
        "start": 0x3000,
        "end": 0x3F00,
        "kind": RegionKind.VIDEO,
        "mirror_of": 0x2000,
        "mirror_size": 0x1000,
    },
    {
        "name": "palettes",
        "start": 0x3F00,
        "end": 0x3F20,
        "kind": RegionKind.VIDEO,
        "note": (
            "0x3F10, 0x3F14, 0x3F18 and 0x3F1C mirror 0x3F00, 0x3F04, " +
            "0x3F08 and 0x3F0C: the background colour is shared."
        ),
    },
    {
        "name": "palette mirrors",
        "start": 0x3F20,
        "end": 0x4000,
        "kind": RegionKind.VIDEO,
        "mirror_of": 0x3F00,
        "mirror_size": 0x0020,
    },
]
"""
The PPU's address space. It is 14 bits wide, so the CPU's two address
registers only reach this far.
"""

CPU_MAP:MemoryMap = MemoryMap("NES CPU", CPU_REGIONS)
"""
The CPU's memory map.
"""

PPU_MAP:MemoryMap = MemoryMap("NES PPU", PPU_REGIONS)
"""
The PPU's memory map.
"""

PPU_REGISTERS:dict[str, int] = {
    "PPUCTRL": 0x2000,
    "PPUMASK": 0x2001,
    "PPUSTATUS": 0x2002,
    "OAMADDR": 0x2003,
    "OAMDATA": 0x2004,
    "PPUSCROLL": 0x2005,
    "PPUADDR": 0x2006,
    "PPUDATA": 0x2007,
}
"""
The PPU's registers. PPUSCROLL and PPUADDR take two writes, high part first,
and share a latch that reading PPUSTATUS resets.
"""

APU_REGISTERS:dict[str, int] = {
    "SQ1_VOL": 0x4000,
    "SQ1_SWEEP": 0x4001,
    "SQ1_LO": 0x4002,
    "SQ1_HI": 0x4003,
    "SQ2_VOL": 0x4004,
    "SQ2_SWEEP": 0x4005,
    "SQ2_LO": 0x4006,
    "SQ2_HI": 0x4007,
    "TRI_LINEAR": 0x4008,
    "TRI_LO": 0x400A,
    "TRI_HI": 0x400B,
    "NOISE_VOL": 0x400C,
    "NOISE_LO": 0x400E,
    "NOISE_HI": 0x400F,
    "DMC_FREQ": 0x4010,
    "DMC_RAW": 0x4011,
    "DMC_START": 0x4012,
    "DMC_LEN": 0x4013,
    "OAMDMA": 0x4014,
    "SND_CHN": 0x4015,
    "JOY1": 0x4016,
    "JOY2": 0x4017,
}
"""
The APU's and the I/O registers. JOY2 is also the APU frame counter when
written.
"""

PPUCTRL_BITS:dict[str, int] = {
    "NAMETABLE_SELECT": 0x03,
    "VRAM_INCREMENT_32": 0x04,
    "SPRITE_TABLE_1000": 0x08,
    "BACKGROUND_TABLE_1000": 0x10,
    "SPRITES_8X16": 0x20,
    "MASTER_SLAVE": 0x40,
    "NMI_ENABLE": 0x80,
}
"""
PPUCTRL's bits, as masks.
"""

PPUMASK_BITS:dict[str, int] = {
    "GREYSCALE": 0x01,
    "SHOW_BACKGROUND_LEFT": 0x02,
    "SHOW_SPRITES_LEFT": 0x04,
    "SHOW_BACKGROUND": 0x08,
    "SHOW_SPRITES": 0x10,
    "EMPHASIZE_RED": 0x20,
    "EMPHASIZE_GREEN": 0x40,
    "EMPHASIZE_BLUE": 0x80,
}
"""
PPUMASK's bits, as masks.
"""

PPUSTATUS_BITS:dict[str, int] = {
    "SPRITE_OVERFLOW": 0x20,
    "SPRITE_ZERO_HIT": 0x40,
    "VBLANK": 0x80,
}
"""
PPUSTATUS's bits, as masks. Reading the register clears VBLANK. The sprite
zero hit is how games time a mid-frame split without a mapper interrupt.
"""

NMI_VECTOR:int = 0xFFFA
"""
Where the CPU reads the address of the vertical blank handler.
"""

RESET_VECTOR:int = 0xFFFC
"""
Where the CPU reads the address it starts at.
"""

IRQ_VECTOR:int = 0xFFFE
"""
Where the CPU reads the address of the interrupt request handler.
"""

OAM_SIZE:int = 256
"""
Bytes of sprite memory: 64 sprites of 4 bytes (y, tile, attributes, x).
"""
