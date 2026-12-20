"""
What each SPC700 instruction reads and writes: registers, flags, memory and the
stack. It is data, as docs/internals/processor-contract.md asks, and is worked
out from the opcode table: each operand as the manual writes it says what it
touches, and each mnemonic says which operands it reads and which it writes.

Registers are a, x, y and sp (the stack pointer). Flags are p.n, p.v, p.p
(which page is the direct page), p.b, p.h, p.i, p.z and p.c. Memory is
what an operand names, and leaves the stack out, as for the 65816.

A mov into memory reads it first on the processor, which matters only to a
register that a read changes; it is not counted here.
"""

from typing import NamedTuple

from glorp.contract import Effects
from glorp.isa.spc700.table import (
    Definition,
    Flow,
)

FLAGS:tuple[str, ...] = (
    "p.n", "p.v", "p.p", "p.b", "p.h", "p.i", "p.z", "p.c",
)
"""
The status word's flags, from bit 7 down: what push psw and pop psw touch.
"""

NZ:str = "p.n p.z"
"""
What a result sets.
"""

NZC:str = "p.n p.z p.c"
"""
What a compare or a shift sets.
"""

ARITHMETIC_FLAGS:str = "p.n p.v p.h p.z p.c"
"""
What an add or a subtract sets.
"""

REGISTERS:dict[str, frozenset[str]] = {
    "a": frozenset(("a",)),
    "x": frozenset(("x",)),
    "y": frozenset(("y",)),
    "sp": frozenset(("sp",)),
    "ya": frozenset(("y", "a")),
    "psw": frozenset(FLAGS),
    "c": frozenset(("p.c",)),
}
"""
What each operand that is a register is.
"""

PLACES:dict[str, frozenset[str]] = {
    "d": frozenset(("p.p",)),
    "d+x": frozenset(("p.p", "x")),
    "d+y": frozenset(("p.p", "y")),
    "!a": frozenset(),
    "!a+x": frozenset(("x",)),
    "!a+y": frozenset(("y",)),
    "(x)": frozenset(("p.p", "x")),
    "(y)": frozenset(("p.p", "y")),
    "(x)+": frozenset(("p.p", "x")),
    "[d+x]": frozenset(("p.p", "x")),
    "[d]+y": frozenset(("p.p", "y")),
    "d.n": frozenset(("p.p",)),
    "m.b": frozenset(),
    "/m.b": frozenset(),
    "[!a+x]": frozenset(("x",)),
}
"""
Each operand that names memory, and what it reads to find the place.
"""

THROUGH_POINTERS:frozenset[str] = frozenset(("[d+x]", "[d]+y", "[!a+x]"))
"""
The operands that read memory for the address, whatever is done there.
"""

BITS:frozenset[str] = frozenset(("d.n", "m.b"))
"""
The operands of one bit, which are read to write the byte back.
"""

TARGETS:frozenset[str] = frozenset(("jmp", "call"))
"""
The mnemonics whose !a is where they go, not memory read.
"""


class Use(NamedTuple):
    """
    What one mnemonic does with its operands.

    Attributes:
        first: what it does to its first operand: "r", "w", "rw" or ""
        rest: what it does to the others: "r" or ""
        reads: what else it reads
        writes: what else it writes
        stack: bytes pushed, pulled as negative
        reads_memory: whether it reads memory no operand names (a vector)
    """

    first:str
    rest:str
    reads:frozenset[str]
    writes:frozenset[str]
    stack:int
    reads_memory:bool


def _use(
    first:str,
    rest:str="",
    reads:str="",
    writes:str="",
    stack:int=0,
    reads_memory:bool=False,
) -> Use:
    """
    Write a use briefly.

    Args:
        first: what it does to its first operand
        rest: what it does to the others
        reads: what else it reads, by name, space between
        writes: what else it writes
        stack: what it does to the stack
        reads_memory: whether it reads a vector

    Returns:
        the use
    """
    ret:Use = Use(
        first,
        rest,
        frozenset(reads.split()),
        frozenset(writes.split()),
        stack,
        reads_memory,
    )

    return ret


ALL_FLAGS:str = " ".join(FLAGS)
"""
Every flag, as a use writes them.
"""

USES:dict[str, Use] = {
    "mov": _use("w", "r"),
    "movw": _use("w", "r"),
    "or": _use("rw", "r", "", NZ),
    "and": _use("rw", "r", "", NZ),
    "eor": _use("rw", "r", "", NZ),
    "cmp": _use("r", "r", "", NZC),
    "adc": _use("rw", "r", "p.c", ARITHMETIC_FLAGS),
    "sbc": _use("rw", "r", "p.c", ARITHMETIC_FLAGS),
    "or1": _use("rw", "r"),
    "and1": _use("rw", "r"),
    "eor1": _use("rw", "r"),
    "mov1": _use("w", "r"),
    "not1": _use("rw"),
    "set1": _use("w"),
    "clr1": _use("w"),
    "decw": _use("rw", "", "", NZ),
    "incw": _use("rw", "", "", NZ),
    "cmpw": _use("r", "r", "", NZC),
    "addw": _use("rw", "r", "", ARITHMETIC_FLAGS),
    "subw": _use("rw", "r", "", ARITHMETIC_FLAGS),
    "asl": _use("rw", "", "", NZC),
    "lsr": _use("rw", "", "", NZC),
    "rol": _use("rw", "", "p.c", NZC),
    "ror": _use("rw", "", "p.c", NZC),
    "inc": _use("rw", "", "", NZ),
    "dec": _use("rw", "", "", NZ),
    "xcn": _use("rw", "", "", NZ),
    "push": _use("r", "", "sp", "sp", 1),
    "pop": _use("w", "", "sp", "sp", -1),
    "tset1": _use("rw", "", "a", NZ),
    "tclr1": _use("rw", "", "a", NZ),
    "cbne": _use("r", "", "a"),
    "dbnz": _use("rw"),
    "div": _use("rw", "r", "", "p.n p.v p.h p.z"),
    "mul": _use("rw", "", "", NZ),
    "das": _use("rw", "", "p.c p.h", NZC),
    "daa": _use("rw", "", "p.c p.h", NZC),
    "bpl": _use("", "", "p.n"),
    "bmi": _use("", "", "p.n"),
    "bvc": _use("", "", "p.v"),
    "bvs": _use("", "", "p.v"),
    "bcc": _use("", "", "p.c"),
    "bcs": _use("", "", "p.c"),
    "bne": _use("", "", "p.z"),
    "beq": _use("", "", "p.z"),
    "bbs": _use("r"),
    "bbc": _use("r"),
    "bra": _use(""),
    "jmp": _use("r"),
    "call": _use("", "", "sp", "sp", 2),
    "pcall": _use("", "", "sp", "sp", 2),
    "tcall": _use("", "", "sp", "sp", 2, True),
    "brk": _use("", "", ALL_FLAGS + " sp", "p.b p.i sp", 3, True),
    "ret": _use("", "", "sp", "sp", -2),
    "reti": _use("", "", "sp", ALL_FLAGS + " sp", -3),
    "nop": _use(""),
    "sleep": _use(""),
    "stop": _use(""),
    "clrp": _use("", "", "", "p.p"),
    "setp": _use("", "", "", "p.p"),
    "clrc": _use("", "", "", "p.c"),
    "setc": _use("", "", "", "p.c"),
    "ei": _use("", "", "", "p.i"),
    "di": _use("", "", "", "p.i"),
    "clrv": _use("", "", "", "p.v p.h"),
    "notc": _use("", "", "p.c", "p.c"),
}
"""
Each mnemonic's use of its operands.
"""

LOADED:frozenset[str] = frozenset(("a", "x", "y", "ya"))
"""
The registers a mov or a movw sets n and z by, when it writes them.
"""


class _Touched:
    """
    What an instruction has been found to touch so far.
    """

    def __init__(self) -> None:
        """
        Start with nothing.
        """
        self.reads:set[str] = set()
        self.writes:set[str] = set()
        self.reads_memory:bool = False
        self.writes_memory:bool = False

    def operand(self, operand:str, doing:str, is_target:bool) -> None:
        """
        Note what is done to one operand.

        Args:
            operand: as the manual writes it
            doing: "r", "w", "rw" or ""
            is_target: whether a whole address is where it goes
        """
        is_read:bool = ("r" in doing)
        is_written:bool = ("w" in doing)

        if (operand in REGISTERS):
            if (is_read):
                self.reads |= REGISTERS[operand]

            if (is_written):
                self.writes |= REGISTERS[operand]
        elif ((operand in PLACES) and (not is_target)):
            self.reads |= PLACES[operand]

            # A bit is written by writing its byte back.
            if ((is_written) and (operand in BITS)):
                is_read = True

            if ((is_read) or (operand in THROUGH_POINTERS)):
                self.reads_memory = True

            if ((is_written) and (operand != "[!a+x]")):
                self.writes_memory = True

            if (operand == "(x)+"):
                self.writes.add("x")


def effects_of(definition:Definition) -> Effects:
    """
    Work out what one opcode reads and writes.

    Args:
        definition: the opcode

    Returns:
        its effects
    """
    use:Use = USES[definition.mnemonic]
    touched:_Touched = _Touched()
    is_target:bool = (
        (definition.mnemonic in TARGETS) and
        (definition.flow != Flow.INDIRECT)
    )

    for index, operand in enumerate(definition.operands):
        doing:str = use.rest

        if (index == 0):
            doing = use.first

        touched.operand(operand, doing, is_target)

    touched.reads |= use.reads
    touched.writes |= use.writes

    # A move sets n and z only when it loads a register.
    if (
        (definition.mnemonic in ("mov", "movw")) and
        (definition.operands[0] in LOADED)
    ):
        touched.writes |= set(NZ.split())

    ret:Effects = Effects(
        frozenset(touched.reads),
        frozenset(touched.writes),
        (touched.reads_memory) or (use.reads_memory),
        touched.writes_memory,
        use.stack,
    )

    return ret
