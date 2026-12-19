"""
The 65816's registry: each opcode, by its number and by how it is written.

It is made from glorp.isa.w65816.table and has no opcodes of its own, so
that encode and decode cannot drift apart from that table or each other.
"""

import functools
from collections.abc import Collection
from enum import Enum
from typing import (
    NamedTuple,
    Optional,
)

from glorp.isa import base
from glorp.isa.m65xx import AddressMode
from glorp.isa.w65816 import table


class Takes(Enum):
    """
    What an instruction's operand is, which says how its bytes are read.
    """

    NOTHING = "nothing"
    VALUE = "a value"
    ABSOLUTE = "an address in the data bank"
    LONG = "a whole address"
    DIRECT = "an address in the direct page"
    PROGRAM = "an address in the program bank"
    BANK_ZERO = "an address in bank zero"
    RELATIVE = "an address near this one"
    STACK = "a distance from the stack pointer"
    BANKS = "two banks"


class Flow(Enum):
    """
    Where an instruction may go.
    """

    NEXT = "the instruction after it"
    BRANCH = "its target, or the instruction after it"
    JUMP = "its target"
    CALL = "its target, which comes back"
    INDIRECT = "somewhere that memory says"
    END = "back to a caller, or nowhere"


class Definition(NamedTuple):
    """
    One opcode, as data.

    Attributes:
        opcode: the opcode
        mnemonic: the manual's name
        kind: the operand's kind as source writes it, or None for none
        takes: what the operand is
        width: how many bytes it is, where no flag says
        flag: "m" or "x" where that flag says how wide it is, or None
        flow: where it may go
    """

    opcode:int
    mnemonic:str
    kind:str|None
    takes:Takes
    width:int
    flag:str|None
    flow:Flow


ACCUMULATOR:str = "a"
"""
How the accumulator is written where it is the operand: reg.a.
"""

IMMEDIATE:str = "imm"
"""
The kind of an immediate, whose width is on its end: imm8, imm16.
"""

SHAPES:dict[AddressMode, tuple[str|None, Takes]] = {
    AddressMode.IMPLIED: (None, Takes.NOTHING),
    AddressMode.ACCUMULATOR: (ACCUMULATOR, Takes.NOTHING),
    AddressMode.IMMEDIATE: (IMMEDIATE, Takes.VALUE),
    AddressMode.IMMEDIATE_BY_M: (IMMEDIATE, Takes.VALUE),
    AddressMode.IMMEDIATE_BY_X: (IMMEDIATE, Takes.VALUE),
    AddressMode.DIRECT_PAGE: ("direct", Takes.DIRECT),
    AddressMode.DIRECT_PAGE_INDEXED_BY_X: ("direct_x", Takes.DIRECT),
    AddressMode.DIRECT_PAGE_INDEXED_BY_Y: ("direct_y", Takes.DIRECT),
    AddressMode.ABSOLUTE: ("absolute", Takes.ABSOLUTE),
    AddressMode.ABSOLUTE_INDEXED_BY_X: ("absolute_x", Takes.ABSOLUTE),
    AddressMode.ABSOLUTE_INDEXED_BY_Y: ("absolute_y", Takes.ABSOLUTE),
    AddressMode.ABSOLUTE_LONG: ("long", Takes.LONG),
    AddressMode.ABSOLUTE_LONG_INDEXED_BY_X: ("long_x", Takes.LONG),
    AddressMode.ABSOLUTE_INDIRECT: ("indirect", Takes.BANK_ZERO),
    AddressMode.ABSOLUTE_INDEXED_INDIRECT_BY_X: (
        "indexed_indirect",
        Takes.PROGRAM,
    ),
    AddressMode.ABSOLUTE_INDIRECT_LONG: ("indirect_long", Takes.BANK_ZERO),
    AddressMode.DIRECT_PAGE_INDEXED_INDIRECT_BY_X: (
        "direct_indexed_indirect",
        Takes.DIRECT,
    ),
    AddressMode.DIRECT_PAGE_INDIRECT: ("direct_indirect", Takes.DIRECT),
    AddressMode.DIRECT_PAGE_INDIRECT_INDEXED_BY_Y: (
        "direct_indirect_y",
        Takes.DIRECT,
    ),
    AddressMode.DIRECT_PAGE_INDIRECT_LONG: (
        "direct_indirect_long",
        Takes.DIRECT,
    ),
    AddressMode.DIRECT_PAGE_INDIRECT_LONG_INDEXED_BY_Y: (
        "direct_indirect_long_y",
        Takes.DIRECT,
    ),
    AddressMode.RELATIVE: ("relative", Takes.RELATIVE),
    AddressMode.RELATIVE_LONG: ("relative", Takes.RELATIVE),
    AddressMode.STACK_RELATIVE: ("stack", Takes.STACK),
    AddressMode.STACK_RELATIVE_INDIRECT_INDEXED_BY_Y: (
        "stack_indirect_y",
        Takes.STACK,
    ),
    AddressMode.BLOCK_MOVE: ("block", Takes.BANKS),
}
"""
How each mode is written, and what its operand is.
"""

PLACE_TAKES:frozenset[Takes] = frozenset((
    Takes.ABSOLUTE,
    Takes.LONG,
    Takes.DIRECT,
    Takes.PROGRAM,
    Takes.BANK_ZERO,
    Takes.RELATIVE,
))
"""
What an operand is when it names a place.
"""

FLAG_BY_MODE:dict[AddressMode, str] = {
    AddressMode.IMMEDIATE_BY_M: "m",
    AddressMode.IMMEDIATE_BY_X: "x",
}
"""
The flag that says how wide each such immediate is.
"""

SPECIAL_OPERANDS:dict[str, tuple[str, Takes]] = {
    "jmp": ("absolute", Takes.PROGRAM),
    "jsr": ("absolute", Takes.PROGRAM),
    "jsl": ("long", Takes.LONG),
    "jml": ("long", Takes.LONG),
    "pea": (IMMEDIATE, Takes.VALUE),
}
"""
Where the manual's mode does not say what the number means: jumps are in
the program bank, and pea pushes the number itself.
"""

RETURNS:frozenset[str] = frozenset(("rts", "rtl", "rti", "stp"))
"""
The mnemonics after which nothing of the function follows.
"""

JUMPS:frozenset[str] = frozenset(("jmp", "jml", "bra", "brl"))
"""
The mnemonics that always go to their target.
"""

CALLS:frozenset[str] = frozenset(("jsr", "jsl"))
"""
The mnemonics that come back.
"""

HANDED_OVER:frozenset[str] = CALLS | frozenset(("brk", "cop"))
"""
The mnemonics whose taker says where they come back to, if they do.
"""

CONDITIONAL:frozenset[str] = frozenset((
    "bcc", "bcs", "beq", "bmi", "bne", "bpl", "bvc", "bvs",
))
"""
The branches that may not be taken.
"""

INDIRECT_KINDS:frozenset[str] = frozenset((
    "indirect", "indexed_indirect", "indirect_long",
))
"""
The kinds of a jump whose target is in memory.
"""


class Registry:
    """
    One back end's opcodes, which is its own to add to.
    """

    def __init__(self) -> None:
        """
        Make an empty registry.
        """
        self._by_opcode:dict[int, Definition] = {}
        self._by_shape:dict[tuple[str, str|None], Definition] = {}
        self.mnemonics:set[str] = set()

    def copy(self) -> "Registry":
        """
        Make a registry of the same opcodes, to add to apart from this one.

        Returns:
            the new registry
        """
        ret:Registry = Registry()

        ret._by_opcode = dict(self._by_opcode)
        ret._by_shape = dict(self._by_shape)
        ret.mnemonics = set(self.mnemonics)

        return ret

    def add(self, definition:Definition) -> None:
        """
        Register an opcode.

        Args:
            definition: the opcode

        Raises:
            ValueError: when it, or how it is written, is there already
        """
        shape:tuple[str, str|None] = (definition.mnemonic, definition.kind)

        if (
            (definition.opcode in self._by_opcode) or
            (shape in self._by_shape)
        ):
            raise ValueError(
                f"w65816 has {definition.opcode:#04x} or " +
                f"{definition.mnemonic} {definition.kind} already"
            )

        self._by_opcode[definition.opcode] = definition
        self._by_shape[shape] = definition
        self.mnemonics.add(definition.mnemonic)

    def find(self, opcode:int) -> Definition|None:
        """
        Find what a byte is.

        Args:
            opcode: the byte

        Returns:
            its definition, or None
        """
        ret:Definition|None = self._by_opcode.get(opcode)

        return ret

    def named(self, mnemonic:str, kind:str|None) -> Definition:
        """
        Find what an instruction as written is.

        Args:
            mnemonic: the manual's name
            kind: its operand's kind, or None

        Returns:
            its definition

        Raises:
            LookupError: when none is registered, saying what is
        """
        shape:tuple[str, str|None] = (mnemonic, kind)

        if (shape not in self._by_shape):
            known:list[str] = []

            for name, written in self._by_shape:
                if (name == mnemonic):
                    known.append(written or "no operand")

            raise LookupError(
                f"w65816 has nothing registered for {mnemonic} with " +
                f"{kind or 'no operand'}. It has: " +
                (", ".join(known) or "no such mnemonic")
            )

        ret:Definition = self._by_shape[shape]

        return ret


def make_registry(opcodes:Optional[Collection[int]]=None) -> Registry:
    """
    Make a registry of the table, or of some of its opcodes.

    Args:
        opcodes: the opcodes to take, or None for all; the 6502 takes its
                 own, which mean the same on the 65816

    Returns:
        the registry, which is the caller's to add to
    """
    ret:Registry = Registry()

    if (opcodes is None):
        ret = _whole_table().copy()
    else:
        for operation in table.ISA.operations:
            if (operation["opcode"] in opcodes):
                ret.add(_defined(operation))

    return ret

@functools.cache
def _whole_table() -> Registry:
    """
    Make the registry of the whole table, once, as a back end is made often
    and its definitions never change. It is only ever copied.

    Returns:
        the registry
    """
    ret:Registry = Registry()

    for operation in table.ISA.operations:
        ret.add(_defined(operation))

    return ret

def _defined(operation:base.Operation) -> Definition:
    """
    Make one row of the table a definition.

    Args:
        operation: the row

    Returns:
        the definition
    """
    mnemonic:str = operation["mnemonic"]
    mode:AddressMode = operation["mode"]
    kind, takes = SHAPES[mode]

    if (
        (mnemonic in SPECIAL_OPERANDS) and
        (kind not in INDIRECT_KINDS)
    ):
        kind, takes = SPECIAL_OPERANDS[mnemonic]

    ret:Definition = Definition(
        opcode=operation["opcode"],
        mnemonic=mnemonic,
        kind=kind,
        takes=takes,
        width=operation["length"] - 1,
        flag=FLAG_BY_MODE.get(mode),
        flow=_flow_of(mnemonic, kind),
    )

    return ret

def _flow_of(mnemonic:str, kind:str|None) -> Flow:
    """
    Say where an instruction may go.

    Args:
        mnemonic: its name
        kind: its operand's kind

    Returns:
        the flow
    """
    ret:Flow = Flow.NEXT

    if (mnemonic in CALLS):
        ret = Flow.CALL
    elif ((mnemonic in JUMPS) and (kind in INDIRECT_KINDS)):
        ret = Flow.INDIRECT
    elif (mnemonic in JUMPS):
        ret = Flow.JUMP
    elif (mnemonic in CONDITIONAL):
        ret = Flow.BRANCH
    elif (mnemonic in RETURNS):
        ret = Flow.END
    else:
        # All others go on to what is after them.
        ret = Flow.NEXT

    return ret


def make_places() -> dict[str, tuple[int, ...]]:
    """
    List each operand kind that names a place: its one value does.

    Returns:
        the kinds, each with the place of its value
    """
    ret:dict[str, tuple[int, ...]] = {}

    for kind, takes in [*SHAPES.values(), *SPECIAL_OPERANDS.values()]:
        if ((kind is not None) and (takes in PLACE_TAKES)):
            ret[kind] = (0,)

    return ret
