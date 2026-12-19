"""
What the 65816's registers hold, as far as a run of instructions says.

The processor state of `glorp.isa.w65816.state` is what widths, bank and
page are known at one instruction. This is the rest of it: the bytes of A,
X and Y, and the carry, when a load of a number or a transfer or a step
says what they are. Each register is kept as its two bytes, so that a
byte load leaves the byte above it as it was, which is what the processor
does.

Nothing is known at a label (something may jump there), after a call, or
after what is not followed here, so what is known is only ever what the
instructions before it in a run said.
"""

import dataclasses
from typing import Any

from glorp.isa.w65816 import state as states
from glorp.isa.w65816.definitions import (
    ACCUMULATOR,
    IMMEDIATE,
)

BYTE:int = 0xFF
"""
A byte's mask.
"""

WORD:int = 0xFFFF
"""
A word's mask.
"""

CALLS:frozenset[str] = frozenset(("jsr", "jsl"))
"""
The calls, after which nothing is known.
"""

FORGETS:frozenset[str] = frozenset(("plp", "xce", "rti", "mvn", "mvp"))
"""
What changes the widths or the registers in ways not followed.
"""

STEPS:dict[str, int] = {"inc": 1, "dec": -1, "inx": 1, "dex": -1, "iny": 1,
                        "dey": -1}
"""
The instructions that add one to a register or take one from it.
"""

WRITES_ZERO:frozenset[str] = frozenset(("absolute", "direct", "absolute_x",
                                        "direct_x"))
"""
The kinds of operand that a store of zero (stz) may have.
"""


@dataclasses.dataclass(frozen=True)
class Known:
    """
    What is known of the registers, a byte at a time.

    Attributes:
        a_low: A's low byte, or None
        a_high: A's high byte (B, in a byte mode), or None
        x_low: X's low byte, or None
        x_high: X's high byte, or None
        y_low: Y's low byte, or None
        y_high: Y's high byte, or None
        carry: the carry flag, or None
    """

    a_low:int|None = None
    a_high:int|None = None
    x_low:int|None = None
    x_high:int|None = None
    y_low:int|None = None
    y_high:int|None = None
    carry:int|None = None


NOTHING:Known = Known()
"""
Nothing known.
"""


def _pair(low:int|None, high:int|None, wide:bool) -> int|None:
    """
    Make the number a register holds, where it is known.

    Args:
        low: its low byte
        high: its high byte
        wide: whether it is a word wide

    Returns:
        the number, or None
    """
    ret:int|None = None

    if (low is not None):
        if (not wide):
            ret = low
        elif (high is not None):
            ret = (high << 8) | low

    return ret


def value_of(known:Known, register:str, wide:bool) -> int|None:
    """
    Say what a register holds, as wide as it is used.

    Args:
        known: what is known
        register: "a", "x" or "y"
        wide: whether it is a word wide

    Returns:
        the number, or None where it is not known
    """
    low:int|None = getattr(known, f"{register}_low")
    high:int|None = getattr(known, f"{register}_high")
    ret:int|None = _pair(low, high, wide)

    return ret


def _with(known:Known, register:str, value:int|None, wide:bool) -> Known:
    """
    Say that a register was loaded with a number, or with what is not known.

    Args:
        known: what was known
        register: "a", "x" or "y"
        value: the number, or None
        wide: whether it was a word wide

    Returns:
        what is known after
    """
    changes:dict[str, int|None] = {
        f"{register}_low": (None if (value is None) else value & BYTE),
    }

    if (wide):
        changes[f"{register}_high"] = (
            None if (value is None) else (value >> 8) & BYTE
        )

    ret:Known = dataclasses.replace(known, **changes)

    return ret


def _stepped(known:Known, mnemonic:str, line:Any) -> Known:
    """
    Add one to a register that is known, or take one from it.

    Args:
        known: what was known
        mnemonic: inc, dec, inx, dex, iny or dey
        line: the instruction

    Returns:
        what is known after
    """
    register:str = {"inc": "a", "dec": "a", "inx": "x", "dex": "x",
                    "iny": "y", "dey": "y"}[mnemonic]
    wide:bool = ((line.m if (register == "a") else line.x) == 0)
    value:int|None = value_of(known, register, wide)

    if (value is not None):
        value = (value + STEPS[mnemonic]) & (WORD if (wide) else BYTE)

    ret:Known = _with(known, register, value, wide)

    return ret


def _transferred(known:Known, mnemonic:str, line:Any) -> Known:
    """
    Copy a register to another, as the processor does, byte by byte.

    Args:
        known: what was known
        mnemonic: tax, tay, txa or tya
        line: the instruction

    Returns:
        what is known after
    """
    source:str = mnemonic[1]
    target:str = mnemonic[2]
    # The width of what is written says how many bytes move.
    wide:bool = ((line.m if (target == "a") else line.x) == 0)
    low:int|None = getattr(known, f"{source}_low")
    high:int|None = getattr(known, f"{source}_high")
    changes:dict[str, int|None] = {f"{target}_low": low}

    if (wide):
        changes[f"{target}_high"] = high
    elif (target != "a"):
        # In a byte mode of the index registers the high byte is 0.
        changes[f"{target}_high"] = 0

    ret:Known = dataclasses.replace(known, **changes)

    return ret


def _loaded(known:Known, line:Any) -> Known:
    """
    Load a register: a number is known, anything else is not.

    Args:
        known: what was known
        line: the instruction

    Returns:
        what is known after
    """
    register:str = line.mnemonic[2]
    wide:bool = ((line.m if (register == "a") else line.x) == 0)
    value:int|None = None

    if ((line.kind == IMMEDIATE) and (line.number is not None)):
        value = line.number

    ret:Known = _with(known, register, value, wide)

    if ((register != "a") and (not wide)):
        ret = dataclasses.replace(ret, **{f"{register}_high": 0})

    return ret


def after(known:Known, line:Any, used:Any) -> Known:
    """
    Say what is known once an instruction is done.

    Args:
        known: what was known before it
        line: the instruction: its mnemonic, kind, number and widths
        used: what it reads and writes

    Returns:
        what is known after
    """
    mnemonic:str = line.mnemonic
    ret:Known = known

    if ((mnemonic in CALLS) or (mnemonic in FORGETS)):
        ret = NOTHING
    elif (mnemonic == "clc"):
        ret = dataclasses.replace(known, carry=0)
    elif (mnemonic == "sec"):
        ret = dataclasses.replace(known, carry=1)
    elif (mnemonic in ("rep", "sep")):
        ret = _flagged(known, line)
    elif (mnemonic in ("lda", "ldx", "ldy")):
        ret = _loaded(known, line)
    elif (mnemonic in ("tax", "tay", "txa", "tya")):
        ret = _transferred(known, mnemonic, line)
    elif (
        (mnemonic in ("inx", "dex", "iny", "dey")) or
        ((mnemonic in ("inc", "dec")) and (line.kind == ACCUMULATOR))
    ):
        ret = _stepped(known, mnemonic, line)
    elif (mnemonic == "xba"):
        ret = dataclasses.replace(
            known, a_low=known.a_high, a_high=known.a_low,
        )
    else:
        ret = _written(known, line, used)

    return ret


def _flagged(known:Known, line:Any) -> Known:
    """
    Follow a rep or a sep: its carry bit, and the index registers' high
    bytes, which a byte mode clears.

    Args:
        known: what was known
        line: the instruction

    Returns:
        what is known after
    """
    ret:Known = known
    mask:int = line.number or 0
    is_set:bool = (line.mnemonic == "sep")

    if (mask & 1):
        ret = dataclasses.replace(ret, carry=int(is_set))

    if ((is_set) and (mask & states.X_BIT)):
        ret = dataclasses.replace(ret, x_high=0, y_high=0)

    return ret


def _written(known:Known, line:Any, used:Any) -> Known:
    """
    Forget what an instruction writes, for those that are not followed.

    Args:
        known: what was known
        line: the instruction
        used: what it reads and writes

    Returns:
        what is known after
    """
    ret:Known = known

    for register in ("a", "x", "y"):
        if (register in used.writes):
            wide:bool = ((line.m if (register == "a") else line.x) == 0)

            ret = _with(ret, register, None, wide)

    if ("p.c" in used.writes):
        ret = dataclasses.replace(ret, carry=None)

    return ret


def transfer_for(known:Known, line:Any) -> str|None:
    """
    Find a one byte transfer that loads what a load of a number does.

    Args:
        known: what is known before the load
        line: a lda, ldx or ldy of a number

    Returns:
        tax, tay, txa or tya, or None where none gives the same
    """
    register:str = line.mnemonic[2]
    wide:bool = ((line.m if (register == "a") else line.x) == 0)
    ret:str|None = None
    options:tuple[str, ...] = {
        "a": ("txa", "tya"),
        "x": ("tax",),
        "y": ("tay",),
    }[register]

    for mnemonic in options:
        if (ret is None):
            moved:Known = _transferred(known, mnemonic, line)
            wanted:int|None = value_of(moved, register, wide)

            if ((wanted is not None) and (wanted == line.number)):
                ret = mnemonic

    return ret
