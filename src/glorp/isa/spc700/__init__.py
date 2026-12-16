"""
The SPC700, the SNES's sound processor: its table, and its back end.

Built: every opcode, encode and decode, checked against asar's build of
each. The portable level is not lowered to it.
"""

from . import (
    instruction_set,
    table,
)
from .instruction_set import InstructionSet

__all__ = [
    "InstructionSet",
    "instruction_set",
    "table",
]
