"""
The 6502, as the NES's 2A03 runs it: its table of documented opcodes, and
a reader of its code for translation (reader.Reader), which reads through
the 65816's back end.
"""

from . import (
    reader,
    table,
)
from .reader import Reader
from .table import (
    IRQ_VECTOR,
    ISA,
    NMI_VECTOR,
    OPERATION_COUNT,
    RESET_VECTOR,
    STACK_PAGE,
    TABLE,
)

__all__ = [
    "IRQ_VECTOR",
    "ISA",
    "NMI_VECTOR",
    "OPERATION_COUNT",
    "RESET_VECTOR",
    "Reader",
    "STACK_PAGE",
    "TABLE",
    "reader",
    "table",
]
