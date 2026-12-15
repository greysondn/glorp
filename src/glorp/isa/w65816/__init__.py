"""
The 65816, the SNES's processor: its table, and its back end.

Built: the whole table registered, encode, decode, and the state that
reaches each instruction.
"""

from . import (
    compiler,
    definitions,
    instruction_set,
    operand,
    state,
    table,
)
from .instruction_set import InstructionSet
from .table import ISA

__all__ = [
    "ISA",
    "InstructionSet",
    "compiler",
    "definitions",
    "instruction_set",
    "operand",
    "state",
    "table",
]
