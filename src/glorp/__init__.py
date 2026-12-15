"""
glorp: a repointing transpiler for classic game data.
"""

from . import (
    address,
    contract,
    gbc,
    isa,
    lexparse,
    machine,
    nes,
    snes,
)

__version__ = "0.0.1-indev"

__all__ = [
    "address",
    "contract",
    "gbc",
    "isa",
    "lexparse",
    "machine",
    "nes",
    "snes",
]
