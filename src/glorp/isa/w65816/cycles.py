"""
How many cycles each 65816 instruction takes, as the WDC manual's table
gives them, as a range worked out from the state reaching it.

These are the processor's cycles. What each costs in master clocks depends
on the memory speed of the address, which the platform knows and this does
not. The manual's extras are taken where the state says, and are a range
where it does not:

- one more for each byte of a 16 bit accumulator or index register read,
  written or pushed (two more for a read-modify-write of memory);
- one more for a direct page mode when the direct page register's low byte
  is not zero;
- one more for an indexed read that crosses a page, which is always so
  with 16 bit index registers and may be so with 8 bit ones;
- one more for a branch taken, and one more again for a branch taken across
  a page in emulation mode;
- one more for rti, brk and cop in native mode.

A block move takes seven cycles for each byte and wai and stp wait, so
they have no most.
"""

from glorp.isa.w65816.definitions import (
    ACCUMULATOR,
    IMMEDIATE,
)
from glorp.isa.w65816.state import State

Cycles = tuple[int, int|None]
"""
The fewest and the most cycles, the most None where there is no bound.
"""

BY_M:frozenset[str] = frozenset((
    "adc", "and", "bit", "cmp", "eor", "lda", "ora", "sbc", "sta", "stz",
    "asl", "lsr", "rol", "ror", "inc", "dec", "tsb", "trb", "pha", "pla",
))
"""
What is wider by a byte with a 16 bit accumulator.
"""

BY_X:frozenset[str] = frozenset((
    "ldx", "ldy", "cpx", "cpy", "stx", "sty", "phx", "phy", "plx", "ply",
))
"""
What is wider by a byte with 16 bit index registers.
"""

WRITES:frozenset[str] = frozenset(("sta", "stx", "sty", "stz"))
"""
What only writes its place.
"""

MODIFIES:frozenset[str] = frozenset((
    "asl", "lsr", "rol", "ror", "inc", "dec", "tsb", "trb",
))
"""
What reads its place, changes it and writes it back.
"""

READ_BASE:dict[str, int] = {
    IMMEDIATE: 2,
    "direct": 3,
    "direct_x": 4,
    "direct_y": 4,
    "direct_indirect": 5,
    "direct_indirect_long": 6,
    "direct_indexed_indirect": 6,
    "direct_indirect_y": 5,
    "direct_indirect_long_y": 6,
    "absolute": 4,
    "absolute_x": 4,
    "absolute_y": 4,
    "long": 5,
    "long_x": 5,
    "stack": 4,
    "stack_indirect_y": 7,
}
"""
A read's cycles by its operand's kind, with 8 bit registers.
"""

WRITE_BASE:dict[str, int] = {
    **READ_BASE,
    "direct_indirect_y": 6,
    "absolute_x": 5,
    "absolute_y": 5,
}
"""
A write's: an indexed write always takes the cycle a read may.
"""

MODIFY_BASE:dict[str, int] = {
    ACCUMULATOR: 2,
    "direct": 5,
    "direct_x": 6,
    "absolute": 6,
    "absolute_x": 7,
}
"""
A read-modify-write's.
"""

MAY_CROSS:frozenset[str] = frozenset((
    "direct_indirect_y", "absolute_x", "absolute_y",
))
"""
The kinds of a read that take a cycle more across a page.
"""

OWN:dict[tuple[str, str|None], int] = {
    ("rep", IMMEDIATE): 3,
    ("sep", IMMEDIATE): 3,
    ("pea", IMMEDIATE): 5,
    ("pei", "direct_indirect"): 6,
    ("per", "relative"): 6,
    ("bra", "relative"): 3,
    ("brl", "relative"): 4,
    ("jmp", "absolute"): 3,
    ("jmp", "indirect"): 5,
    ("jmp", "indexed_indirect"): 6,
    ("jml", "long"): 4,
    ("jml", "indirect_long"): 6,
    ("jsr", "absolute"): 6,
    ("jsr", "indexed_indirect"): 8,
    ("jsl", "long"): 8,
}
"""
The cycles of what has timing of its own, by mnemonic and kind.
"""

IMPLIED:dict[str, int] = {
    "clc": 2, "sec": 2, "cli": 2, "sei": 2, "cld": 2, "sed": 2, "clv": 2,
    "inx": 2, "iny": 2, "dex": 2, "dey": 2,
    "tax": 2, "tay": 2, "txa": 2, "tya": 2, "txy": 2, "tyx": 2,
    "tsx": 2, "txs": 2, "tcd": 2, "tdc": 2, "tcs": 2, "tsc": 2,
    "nop": 2, "xce": 2, "xba": 3, "wdm": 2,
    "pha": 3, "phx": 3, "phy": 3, "php": 3, "phb": 3, "phk": 3, "phd": 4,
    "pla": 4, "plx": 4, "ply": 4, "plp": 4, "plb": 4, "pld": 5,
    "rts": 6, "rtl": 6, "rti": 6, "brk": 7, "cop": 7,
}
"""
The cycles of what has no place to read, with 8 bit registers, and for
rti, brk and cop in emulation mode.
"""

NATIVE_EXTRA:frozenset[str] = frozenset(("rti", "brk", "cop"))
"""
What takes a cycle more in native mode, for the program bank.
"""

WAITING:dict[str, int] = {"wai": 3, "stp": 3, "mvn": 7, "mvp": 7}
"""
What has no most: the fewest each takes.
"""

BRANCHES:frozenset[str] = frozenset((
    "bcc", "bcs", "beq", "bne", "bmi", "bpl", "bvc", "bvs",
))
"""
The conditional branches: two cycles, more when taken.
"""

DIRECT_PREFIX:str = "direct"
"""
How every direct page kind starts.
"""


def cycles_of(mnemonic:str, kind:str|None, state:State) -> Cycles:
    """
    Work out one instruction's cycles.

    Args:
        mnemonic: the instruction
        kind: its operand's kind, or None for none
        state: what reaches it

    Returns:
        the fewest and the most
    """
    ret:Cycles = (0, 0)

    if (mnemonic in WAITING):
        ret = (WAITING[mnemonic], None)
    elif (mnemonic in BRANCHES):
        ret = _branch(2, state)
    elif ((mnemonic, kind) in OWN):
        ret = _own(mnemonic, kind, state)
    elif (mnemonic in IMPLIED):
        # brk, cop and wdm carry a byte that is no place.
        ret = _implied(mnemonic, state)
    else:
        ret = _placed(mnemonic, kind, state)

    return ret


def _branch(base:int, state:State) -> Cycles:
    """
    Work out a branch's: one more when taken, and in emulation one more
    again across a page.

    Args:
        base: its cycles when not taken
        state: what reaches it

    Returns:
        the fewest and the most
    """
    most:int = base + 1

    if (state.e == 1):
        most += 1

    ret:Cycles = (base, most)

    return ret


def _own(mnemonic:str, kind:str|None, state:State) -> Cycles:
    """
    Work out the cycles of what has timing of its own.

    Args:
        mnemonic: the instruction
        kind: its operand's kind
        state: what reaches it

    Returns:
        the fewest and the most
    """
    base:int = OWN[(mnemonic, kind)]
    ret:Cycles = (base, base)

    if (mnemonic == "bra"):
        # Always taken: only the page in emulation varies.
        ret = (base, base + (1 if (state.e == 1) else 0))
    elif (mnemonic == "pei"):
        ret = _plus(ret, _direct_extra(state))

    return ret


def _implied(mnemonic:str, state:State) -> Cycles:
    """
    Work out the cycles of what names no place.

    Args:
        mnemonic: the instruction
        state: what reaches it

    Returns:
        the fewest and the most
    """
    base:int = IMPLIED[mnemonic]
    ret:Cycles = (base, base)

    if ((mnemonic in NATIVE_EXTRA) and (state.e != 1)):
        ret = (base + 1, base + 1)

    ret = _plus(ret, _width_extra(mnemonic, state, 1))

    return ret


def _placed(mnemonic:str, kind:str, state:State) -> Cycles:
    """
    Work out the cycles of what reads, writes or changes a place, or the
    accumulator.

    Args:
        mnemonic: the instruction
        kind: its operand's kind
        state: what reaches it

    Returns:
        the fewest and the most
    """
    ret:Cycles = (0, 0)

    if (mnemonic in MODIFIES):
        base:int = MODIFY_BASE[kind]
        ret = (base, base)

        # Only memory takes the two cycles more; the accumulator none.
        if (kind != ACCUMULATOR):
            ret = _plus(ret, _width_extra(mnemonic, state, 2))
    elif (mnemonic in WRITES):
        base = WRITE_BASE[kind]
        ret = _plus((base, base), _width_extra(mnemonic, state, 1))
    else:
        base = READ_BASE[kind]
        ret = _plus((base, base), _width_extra(mnemonic, state, 1))

        if (kind in MAY_CROSS):
            ret = _plus(ret, _crossing_extra(state))

    if (kind.startswith(DIRECT_PREFIX)):
        ret = _plus(ret, _direct_extra(state))

    return ret


def _width_extra(mnemonic:str, state:State, cycles:int) -> Cycles:
    """
    Work out what a 16 bit register adds.

    Args:
        mnemonic: the instruction
        state: what reaches it
        cycles: what 16 bits adds

    Returns:
        the fewest and the most added
    """
    flag:str|None = None
    ret:Cycles = (0, 0)

    if (mnemonic in BY_M):
        flag = "m"
    elif (mnemonic in BY_X):
        flag = "x"

    if (flag is not None):
        narrow:int|None = getattr(state, flag)

        if (narrow == 0):
            ret = (cycles, cycles)
        elif (narrow is None):
            ret = (0, cycles)

    return ret


def _direct_extra(state:State) -> Cycles:
    """
    Work out what a direct page not on a page's start adds.

    Args:
        state: what reaches it

    Returns:
        the fewest and the most added
    """
    ret:Cycles = (0, 1)

    if (state.dp is not None):
        added:int = 1 if ((state.dp & 0xFF) != 0) else 0
        ret = (added, added)

    return ret


def _crossing_extra(state:State) -> Cycles:
    """
    Work out what an indexed read across a page adds: always with 16 bit
    index registers, and maybe with 8 bit ones.

    Args:
        state: what reaches it

    Returns:
        the fewest and the most added
    """
    ret:Cycles = (0, 1)

    if (state.x == 0):
        ret = (1, 1)

    return ret


def _plus(first:Cycles, second:Cycles) -> Cycles:
    """
    Add two ranges.

    Args:
        first: one
        second: the other

    Returns:
        their sum, with no most where either has none
    """
    most:int|None = None

    if ((first[1] is not None) and (second[1] is not None)):
        most = first[1] + second[1]

    ret:Cycles = (first[0] + second[0], most)

    return ret
