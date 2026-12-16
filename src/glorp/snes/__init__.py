"""
The SNES: its platform, and what is known about the machine: the cartridge
header, the address map, and the hardware registers.

The processor is the 65816; its back end is glorp.isa.w65816. The sound
processor, the SPC700, is a machine of its own in apu.py.
"""

from . import (
    apu,
    header,
    memory,
    platform,
    ram,
    registers,
    rom,
)
from .rom import (
    SnesROM,
    SnesROMType,
)

__all__ = [
    "SnesROM",
    "SnesROMType",
    "apu",
    "header",
    "memory",
    "platform",
    "ram",
    "registers",
    "rom",
]
