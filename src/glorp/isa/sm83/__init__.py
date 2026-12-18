"""
The SM83, as the Game Boy and Game Boy Color's CPU runs it: its table of
opcodes, and a reader of its code for translation (reader.Reader).
"""

from . import (
    effects,
    reader,
    table,
)
from .reader import Reader
from .table import (
    CB_PREFIX,
    ENTRY_POINT,
    ILLEGAL_OPCODES,
    ISA,
    VECTOR_JOYPAD,
    VECTOR_RESET_BASE,
    VECTOR_SERIAL,
    VECTOR_STAT,
    VECTOR_TIMER,
    VECTOR_VBLANK,
    Sm83Mode,
)

__all__ = [
    "CB_PREFIX",
    "ENTRY_POINT",
    "ILLEGAL_OPCODES",
    "ISA",
    "Reader",
    "Sm83Mode",
    "VECTOR_JOYPAD",
    "VECTOR_RESET_BASE",
    "VECTOR_SERIAL",
    "VECTOR_STAT",
    "VECTOR_TIMER",
    "VECTOR_VBLANK",
    "effects",
    "reader",
    "table",
]
