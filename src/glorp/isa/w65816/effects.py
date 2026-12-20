"""
What each 65816 instruction reads and writes: registers, flags, memory and the
stack. It is data, as docs/internals/processor-contract.md asks, so liveness
and lowering are written once for every processor.

Registers are a, x, y, s (the stack pointer), d (the direct page), db (the
data bank) and pb (the program bank). Flags are p.n, p.v, p.m, p.x, p.d,
p.i, p.z, p.c and p.e (emulation, swapped with the carry by xce).
"""

from typing import NamedTuple

from glorp.contract import Effects
from glorp.isa.w65816.definitions import (
    ACCUMULATOR,
    IMMEDIATE,
)
from glorp.isa.w65816.state import State

FLAGS:tuple[str, ...] = (
    "p.n", "p.v", "p.m", "p.x", "p.d", "p.i", "p.z", "p.c",
)
"""
The status register's flags, from bit 7 down: what rep, sep, php and plp
touch.
"""

NZ:frozenset[str] = frozenset(("p.n", "p.z"))
"""
What a load or a result sets.
"""

NZC:frozenset[str] = frozenset(("p.n", "p.z", "p.c"))
"""
What a compare or a shift sets.
"""


class Use(NamedTuple):
    """
    What one mnemonic does, whatever its operand.

    Attributes:
        reads: the registers and flags it reads
        writes: those it writes
        reads_memory: whether it reads what its operand names
        writes_memory: whether it writes what its operand names
        stack: bytes pushed, pulled as negative; or "m" or "x" for one byte
               or two by that flag, signed as the word says ("-m" pulls)
    """

    reads:frozenset[str]
    writes:frozenset[str]
    reads_memory:bool
    writes_memory:bool
    stack:int|str


def _use(
    reads:str,
    writes:str,
    memory:str="",
    stack:int|str=0,
) -> Use:
    """
    Write a use briefly.

    Args:
        reads: what it reads, by name, space between
        writes: what it writes
        memory: "r", "w" or "rw" for what it does to its operand's place
        stack: what it does to the stack

    Returns:
        the use
    """
    ret:Use = Use(
        frozenset(reads.split()),
        frozenset(writes.split()),
        ("r" in memory),
        ("w" in memory),
        stack,
    )

    return ret


USES:dict[str, Use] = {
    "adc": _use("a p.m p.d p.c", "a p.n p.v p.z p.c", "r"),
    "sbc": _use("a p.m p.d p.c", "a p.n p.v p.z p.c", "r"),
    "and": _use("a p.m", "a p.n p.z", "r"),
    "ora": _use("a p.m", "a p.n p.z", "r"),
    "eor": _use("a p.m", "a p.n p.z", "r"),
    "bit": _use("a p.m", "p.n p.v p.z", "r"),
    "cmp": _use("a p.m", "p.n p.z p.c", "r"),
    "cpx": _use("x p.x", "p.n p.z p.c", "r"),
    "cpy": _use("y p.x", "p.n p.z p.c", "r"),
    "asl": _use("p.m", "p.n p.z p.c", "rw"),
    "lsr": _use("p.m", "p.n p.z p.c", "rw"),
    "rol": _use("p.m p.c", "p.n p.z p.c", "rw"),
    "ror": _use("p.m p.c", "p.n p.z p.c", "rw"),
    "inc": _use("p.m", "p.n p.z", "rw"),
    "dec": _use("p.m", "p.n p.z", "rw"),
    "inx": _use("x p.x", "x p.n p.z"),
    "dex": _use("x p.x", "x p.n p.z"),
    "iny": _use("y p.x", "y p.n p.z"),
    "dey": _use("y p.x", "y p.n p.z"),
    "lda": _use("p.m", "a p.n p.z", "r"),
    "ldx": _use("p.x", "x p.n p.z", "r"),
    "ldy": _use("p.x", "y p.n p.z", "r"),
    "sta": _use("a p.m", "", "w"),
    "stx": _use("x p.x", "", "w"),
    "sty": _use("y p.x", "", "w"),
    "stz": _use("p.m", "", "w"),
    "tsb": _use("a p.m", "p.z", "rw"),
    "trb": _use("a p.m", "p.z", "rw"),
    "tax": _use("a p.x", "x p.n p.z"),
    "tay": _use("a p.x", "y p.n p.z"),
    "txa": _use("x p.m", "a p.n p.z"),
    "tya": _use("y p.m", "a p.n p.z"),
    "txy": _use("x p.x", "y p.n p.z"),
    "tyx": _use("y p.x", "x p.n p.z"),
    "tsx": _use("s p.x", "x p.n p.z"),
    "txs": _use("x", "s"),
    "tcd": _use("a", "d p.n p.z"),
    "tdc": _use("d", "a p.n p.z"),
    "tcs": _use("a", "s"),
    "tsc": _use("s", "a p.n p.z"),
    "xba": _use("a", "a p.n p.z"),
    "pha": _use("a p.m s", "s", "", "m"),
    "phx": _use("x p.x s", "s", "", "x"),
    "phy": _use("y p.x s", "s", "", "x"),
    "php": _use(" ".join(FLAGS) + " s", "s", "", 1),
    "phb": _use("db s", "s", "", 1),
    "phd": _use("d s", "s", "", 2),
    "phk": _use("pb s", "s", "", 1),
    "pea": _use("s", "s", "", 2),
    "pei": _use("s", "s", "r", 2),
    "per": _use("s", "s", "", 2),
    "pla": _use("p.m s", "a s p.n p.z", "", "-m"),
    "plx": _use("p.x s", "x s p.n p.z", "", "-x"),
    "ply": _use("p.x s", "y s p.n p.z", "", "-x"),
    "plp": _use("s", " ".join(FLAGS) + " s", "", -1),
    "plb": _use("s", "db s p.n p.z", "", -1),
    "pld": _use("s", "d s p.n p.z", "", -2),
    "clc": _use("", "p.c"),
    "sec": _use("", "p.c"),
    "cli": _use("", "p.i"),
    "sei": _use("", "p.i"),
    "cld": _use("", "p.d"),
    "sed": _use("", "p.d"),
    "clv": _use("", "p.v"),
    "xce": _use("p.c p.e", "p.c p.e p.m p.x"),
    "bcc": _use("p.c", ""),
    "bcs": _use("p.c", ""),
    "beq": _use("p.z", ""),
    "bne": _use("p.z", ""),
    "bmi": _use("p.n", ""),
    "bpl": _use("p.n", ""),
    "bvc": _use("p.v", ""),
    "bvs": _use("p.v", ""),
    "bra": _use("", ""),
    "brl": _use("", ""),
    "jmp": _use("", ""),
    "jml": _use("", "pb"),
    "jsr": _use("pb s", "s", "", 2),
    "jsl": _use("pb s", "pb s", "", 3),
    "rts": _use("s", "s", "", -2),
    "rtl": _use("s", "pb s", "", -3),
    "rti": _use("s p.e", " ".join(FLAGS) + " pb s", "", "-interrupt"),
    "brk": _use(" ".join(FLAGS) + " pb s p.e", "p.i p.d pb s", "",
                "interrupt"),
    "cop": _use(" ".join(FLAGS) + " pb s p.e", "p.i p.d pb s", "",
                "interrupt"),
    "mvn": _use("a x y", "a x y db", "rw"),
    "mvp": _use("a x y", "a x y db", "rw"),
    "nop": _use("", ""),
    "wdm": _use("", ""),
    "wai": _use("", ""),
    "stp": _use("", ""),
}
"""
Each mnemonic's use. The flags rep and sep change are their operand's, so
they are worked out and not listed here.
"""

KIND_READS:dict[str, frozenset[str]] = {
    "direct": frozenset(("d",)),
    "direct_x": frozenset(("d", "x")),
    "direct_y": frozenset(("d", "y")),
    "absolute": frozenset(("db",)),
    "absolute_x": frozenset(("db", "x")),
    "absolute_y": frozenset(("db", "y")),
    "long_x": frozenset(("x",)),
    "indexed_indirect": frozenset(("x",)),
    "direct_indexed_indirect": frozenset(("d", "x", "db")),
    "direct_indirect": frozenset(("d", "db")),
    "direct_indirect_y": frozenset(("d", "y", "db")),
    "direct_indirect_long": frozenset(("d",)),
    "direct_indirect_long_y": frozenset(("d", "y")),
    "stack": frozenset(("s",)),
    "stack_indirect_y": frozenset(("s", "y", "db")),
}
"""
What an operand kind reads to find its place.
"""

JUMP_KINDS:frozenset[str] = frozenset((
    "indirect", "indexed_indirect", "indirect_long",
))
"""
The kinds a jump reads its target through, from memory.
"""

FLOW_MNEMONICS:frozenset[str] = frozenset(("jmp", "jml", "jsr", "jsl"))
"""
What names where to go rather than a place to read or write.
"""

BRANCH_KIND:str = "relative"
"""
A branch's operand, which names no place.
"""

INTERRUPT_BYTES:dict[int, int] = {0: 4, 1: 3}
"""
What an interrupt pushes, by e: native pushes the program bank too.
"""


def effects_of(
    mnemonic:str,
    kind:str|None,
    mask:int|None,
    state:State,
) -> Effects:
    """
    Work out one instruction's effects.

    Args:
        mnemonic: the instruction
        kind: its operand's kind, or None for none
        mask: a rep's or sep's bits, or None where they are not known
        state: what reaches it

    Returns:
        the effects
    """
    ret:Effects

    if (mnemonic in ("rep", "sep")):
        ret = _flags_changed(mask)
    else:
        ret = _used(USES[mnemonic], mnemonic, kind, state)

    return ret


def _used(use:Use, mnemonic:str, kind:str|None, state:State) -> Effects:
    """
    Work out a listed use, with what its operand adds.

    Args:
        use: the mnemonic's use
        mnemonic: the mnemonic
        kind: its operand's kind
        state: what reaches it

    Returns:
        the effects
    """
    reads:set[str] = set(use.reads)
    writes:set[str] = set(use.writes)
    reads_memory:bool = use.reads_memory
    writes_memory:bool = use.writes_memory

    if (kind == ACCUMULATOR):
        # The accumulator, not memory, is what is changed.
        reads.add("a")
        writes.add("a")
        reads_memory = False
        writes_memory = False
    elif ((kind is None) or (kind.startswith(IMMEDIATE))):
        reads_memory = False
        writes_memory = False

        # bit with an immediate sets only the zero flag.
        if ((mnemonic == "bit") and (kind is not None)):
            writes = {"p.z"}
    elif ((mnemonic in FLOW_MNEMONICS) or (kind == BRANCH_KIND)):
        reads_memory = (kind in JUMP_KINDS)

    if (kind is not None):
        reads |= KIND_READS.get(kind, frozenset())

    ret:Effects = Effects(
        frozenset(reads),
        frozenset(writes),
        reads_memory,
        writes_memory,
        _stack_bytes(use.stack, state),
    )

    return ret


def _stack_bytes(stack:int|str, state:State) -> int|None:
    """
    Work out how many bytes go on the stack, where the state says.

    Args:
        stack: the use's word for it
        state: what reaches the instruction

    Returns:
        bytes pushed, pulled as negative, or None where it is not known
    """
    ret:int|None = None
    sign:int = 1
    word:int|str = stack

    if ((isinstance(word, str)) and (word.startswith("-"))):
        sign = -1
        word = word[1:]

    match word:
        case int():
            ret = word
        case "m" | "x":
            wide:int|None = getattr(state, word)

            if (wide is not None):
                ret = sign * (2 - wide)
        case "interrupt":
            # Nothing said is native.
            ret = sign * INTERRUPT_BYTES[1 if (state.e == 1) else 0]
        case _:
            ret = None

    return ret


def _flags_changed(mask:int|None) -> Effects:
    """
    Work out what a rep or sep writes.

    Args:
        mask: its bits, or None where they are not known

    Returns:
        the effects: each flag its mask names, or all of them
    """
    writes:set[str] = set(FLAGS)

    if (mask is not None):
        writes = set()

        for bit, flag in enumerate(reversed(FLAGS)):
            if ((mask & (1 << bit)) != 0):
                writes.add(flag)

    ret:Effects = Effects(frozenset(), frozenset(writes), False, False, 0)

    return ret
