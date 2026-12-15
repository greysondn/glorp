"""
The MIPS I instruction set: its registry, and the back end built on it.

Built: addresses to and from fields, the registered instructions, encode,
decode and the hazard check. Not built: lowering (compiler.py).
"""

from . import (
    definitions,
    hazards,
    instruction_set,
    registry,
)
from .instruction_set import InstructionSet
from .registry import Registry

__all__ = [
    "InstructionSet",
    "Registry",
    "definitions",
    "hazards",
    "instruction_set",
    "registry",
]
