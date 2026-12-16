"""
Instruction sets: the tables of opcodes for each processor glorp knows.
"""

from . import (
    base,
    m65xx,
    mips_i,
    mos6502,
    sm83,
    spc700,
    w65816,
)

__all__ = [
    "base",
    "m65xx",
    "mips_i",
    "mos6502",
    "sm83",
    "spc700",
    "w65816",
]
