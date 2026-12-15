"""
The MIPS I instruction set: its registry, and the back end built on it.

Built: addresses to and from fields, the registered instructions, encode,
decode, the hazard check and lowering from the portable level.
"""

from . import (
    compiler,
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
    "compiler",
    "definitions",
    "hazards",
    "instruction_set",
    "registry",
]
