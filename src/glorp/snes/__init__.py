"""
The SNES: its platform, and what is known about the machine: the cartridge
header, the address map, and the hardware registers.

The processor is the 65816; its back end is glorp.isa.w65816.
"""

from . import (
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
    "header",
    "memory",
    "platform",
    "ram",
    "registers",
    "rom",
]
