"""
The NES: the file format, the memory maps and registers, and the mappers.

The processor is the 2A03, a 6502 without decimal mode; its instruction set
is in glorp.isa.mos6502. The machine, as code is read from it for
translation, is platform.Platform.
"""

from . import (
    header,
    mappers,
    memory,
    platform,
)

__all__ = [
    "header",
    "mappers",
    "memory",
    "platform",
]
