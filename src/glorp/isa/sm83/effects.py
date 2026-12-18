"""
What each SM83 instruction reads and writes: registers, flags, memory and
the stack. It is worked out from an opcode's mnemonic and the operands the
manual writes, which is how the table holds them.

Registers are a, b, c, d, e, h, l and sp. A pair is its two halves (hl is h
and l), so that a write to l and a read of hl meet. The flags are f.z, f.n,
f.h and f.c. The interrupt master enable is ime. Memory is what an operand
names, and leaves the stack out. A flag an instruction leaves as it was is
neither read nor written.

Reading memory through a register pair reads the pair, and so does writing.
"""

from glorp.contract import Effects

FLAGS:tuple[str, ...] = ("f.z", "f.n", "f.h", "f.c")
"""
The flags, from bit 7 down: what push af and pop af touch.
"""

ALL_FLAGS:frozenset[str] = frozenset(FLAGS)
"""
Every flag.
"""

REGISTERS:dict[str, frozenset[str]] = {
    "a": frozenset(("a",)),
    "b": frozenset(("b",)),
    "c": frozenset(("c",)),
    "d": frozenset(("d",)),
    "e": frozenset(("e",)),
    "h": frozenset(("h",)),
    "l": frozenset(("l",)),
    "bc": frozenset(("b", "c")),
    "de": frozenset(("d", "e")),
    "hl": frozenset(("h", "l")),
    "sp": frozenset(("sp",)),
    "af": frozenset(("a",)) | ALL_FLAGS,
}
"""
What each operand that is a register is.
"""

ADDRESS_REGISTERS:dict[str, frozenset[str]] = {
    "(hl)": REGISTERS["hl"],
    "(hl+)": REGISTERS["hl"],
    "(hl-)": REGISTERS["hl"],
    "(bc)": REGISTERS["bc"],
    "(de)": REGISTERS["de"],
    "(c)": REGISTERS["c"],
}
"""
Each operand that is memory at an address held in registers, and which.
"""

STEPPED:frozenset[str] = frozenset(("(hl+)", "(hl-)"))
"""
The operands that change the pair they address by.
"""

CONDITION_FLAGS:dict[str, frozenset[str]] = {
    "nz": frozenset(("f.z",)),
    "z": frozenset(("f.z",)),
    "nc": frozenset(("f.c",)),
    "c": frozenset(("f.c",)),
}
"""
The flag each condition looks at.
"""

ALL_BUT_CARRY:frozenset[str] = frozenset(("f.z", "f.n", "f.h"))
"""
What inc and dec on a byte set: all but the carry.
"""

NO_CARRY_IN:frozenset[str] = frozenset((
    "add", "sub", "and", "xor", "or", "cp",
))
"""
The accumulator operations that do not read the carry.
"""

CARRY_IN:frozenset[str] = frozenset(("adc", "sbc"))
"""
The accumulator operations that read the carry.
"""

SHIFTS_NO_CARRY_IN:frozenset[str] = frozenset((
    "rlc", "rrc", "sla", "sra", "srl", "swap",
))
"""
The CB shifts that do not read the carry.
"""

SHIFTS_CARRY_IN:frozenset[str] = frozenset(("rl", "rr"))
"""
The CB shifts that read the carry.
"""

ACCUMULATOR_ROTATES:dict[str, bool] = {
    "rlca": False,
    "rrca": False,
    "rla": True,
    "rra": True,
}
"""
The rotates of the accumulator alone, and whether each reads the carry.
"""

CALL_STACK:int = 2
"""
How many bytes a call, a rst or a push puts on the stack.
"""


class _Touched:
    """
    What an instruction is found to touch, as it is worked out.
    """

    def __init__(self) -> None:
        """
        Start touching nothing.
        """
        self.reads:set[str] = set()
        self.writes:set[str] = set()
        self.reads_memory:bool = False
        self.writes_memory:bool = False
        self.stack:int|None = 0

    def finish(self) -> Effects:
        """
        Freeze what was found.

        Returns:
            the effects
        """
        ret:Effects = Effects(
            frozenset(self.reads),
            frozenset(self.writes),
            self.reads_memory,
            self.writes_memory,
            self.stack,
        )

        return ret


def effects_of(mnemonic:str, operands:list[str]) -> Effects:
    """
    Say what an instruction reads and writes.

    Args:
        mnemonic: its name
        operands: each operand as the manual writes it

    Returns:
        its effects
    """
    touched:_Touched = _Touched()

    if (mnemonic in ("ld", "ldh")):
        _load(touched, operands)
    elif (mnemonic in ("inc", "dec")):
        _step(touched, mnemonic, operands[0])
    elif (mnemonic in NO_CARRY_IN | CARRY_IN):
        _accumulate(touched, mnemonic, operands)
    elif (mnemonic in ACCUMULATOR_ROTATES):
        touched.reads.add("a")
        touched.writes.add("a")
        touched.writes |= ALL_FLAGS

        if (ACCUMULATOR_ROTATES[mnemonic]):
            touched.reads.add("f.c")
    elif ((len(operands) > 0) and (mnemonic in _cb_names())):
        _prefixed(touched, mnemonic, operands)
    elif (mnemonic in ("push", "pop")):
        _stacked(touched, mnemonic, operands[0])
    elif (mnemonic in ("jp", "jr", "call", "ret", "reti", "rst")):
        _flow(touched, mnemonic, operands)
    else:
        _odd(touched, mnemonic)

    ret:Effects = touched.finish()

    return ret


def _cb_names() -> frozenset[str]:
    """
    Name every mnemonic of the CB page.

    Returns:
        them
    """
    ret:frozenset[str] = (
        SHIFTS_NO_CARRY_IN | SHIFTS_CARRY_IN |
        frozenset(("bit", "res", "set"))
    )

    return ret


def _read_operand(touched:_Touched, operand:str) -> None:
    """
    Add what reading an operand touches.

    Args:
        touched: what is found so far
        operand: the operand as the manual writes it
    """
    if (operand in REGISTERS):
        touched.reads |= REGISTERS[operand]
    elif (operand in ADDRESS_REGISTERS):
        touched.reads |= ADDRESS_REGISTERS[operand]
        touched.reads_memory = True

        if (operand in STEPPED):
            touched.writes |= ADDRESS_REGISTERS[operand]
    elif (operand in ("(a16)", "(a8)")):
        touched.reads_memory = True


def _write_operand(touched:_Touched, operand:str) -> None:
    """
    Add what writing an operand touches.

    Args:
        touched: what is found so far
        operand: the operand as the manual writes it
    """
    if (operand in REGISTERS):
        touched.writes |= REGISTERS[operand]
    elif (operand in ADDRESS_REGISTERS):
        touched.reads |= ADDRESS_REGISTERS[operand]
        touched.writes_memory = True

        if (operand in STEPPED):
            touched.writes |= ADDRESS_REGISTERS[operand]
    elif (operand in ("(a16)", "(a8)")):
        touched.writes_memory = True


def _load(touched:_Touched, operands:list[str]) -> None:
    """
    Work out a load.

    Args:
        touched: what is found so far
        operands: the operands as the manual writes them
    """
    destination:str = operands[0]
    source:str = operands[1]

    if (source == "sp+e8"):
        touched.reads.add("sp")
        touched.writes |= REGISTERS["hl"] | ALL_FLAGS
    else:
        _read_operand(touched, source)
        _write_operand(touched, destination)


def _step(touched:_Touched, mnemonic:str, operand:str) -> None:
    """
    Work out inc and dec, on a byte or on a pair.

    Args:
        touched: what is found so far
        mnemonic: inc or dec
        operand: what it steps
    """
    _read_operand(touched, operand)
    _write_operand(touched, operand)

    if (operand not in ("bc", "de", "hl", "sp")):
        touched.writes |= ALL_BUT_CARRY


def _accumulate(
    touched:_Touched,
    mnemonic:str,
    operands:list[str],
) -> None:
    """
    Work out the accumulator operations, and add on a pair or sp.

    Args:
        touched: what is found so far
        mnemonic: the operation
        operands: its operands
    """
    first:str = operands[0]
    other:str = operands[1]

    if (first == "hl"):
        # add hl,rr: the zero flag is left as it was.
        touched.reads |= REGISTERS["hl"] | REGISTERS[other]
        touched.writes |= REGISTERS["hl"] | {"f.n", "f.h", "f.c"}
    elif (first == "sp"):
        touched.reads.add("sp")
        touched.writes.add("sp")
        touched.writes |= ALL_FLAGS
    else:
        touched.reads.add("a")
        _read_operand(touched, other)
        touched.writes |= ALL_FLAGS

        if (mnemonic != "cp"):
            touched.writes.add("a")

        if (mnemonic in CARRY_IN):
            touched.reads.add("f.c")


def _prefixed(
    touched:_Touched,
    mnemonic:str,
    operands:list[str],
) -> None:
    """
    Work out the CB page: shifts, rotates, bit, res and set.

    Args:
        touched: what is found so far
        mnemonic: the operation
        operands: its operands, a bit number first for bit, res and set
    """
    target:str = operands[-1]

    _read_operand(touched, target)

    if (mnemonic == "bit"):
        touched.writes |= ALL_BUT_CARRY
    else:
        _write_operand(touched, target)

        if (mnemonic in SHIFTS_NO_CARRY_IN | SHIFTS_CARRY_IN):
            touched.writes |= ALL_FLAGS

        if (mnemonic in SHIFTS_CARRY_IN):
            touched.reads.add("f.c")


def _stacked(touched:_Touched, mnemonic:str, operand:str) -> None:
    """
    Work out push and pop.

    Args:
        touched: what is found so far
        mnemonic: push or pop
        operand: the pair
    """
    if (mnemonic == "push"):
        touched.reads |= REGISTERS[operand]
        touched.stack = CALL_STACK
    else:
        touched.writes |= REGISTERS[operand]
        touched.stack = -CALL_STACK


def _flow(touched:_Touched, mnemonic:str, operands:list[str]) -> None:
    """
    Work out the jumps, calls and returns.

    Args:
        touched: what is found so far
        mnemonic: the instruction
        operands: its operands
    """
    condition:str|None = None

    if ((len(operands) > 0) and (operands[0] in CONDITION_FLAGS)):
        condition = operands[0]
        touched.reads |= CONDITION_FLAGS[condition]

    if ((mnemonic == "jp") and (operands == ["hl"])):
        touched.reads |= REGISTERS["hl"]

    # A conditional call or return moves the stack only if it is taken.
    if (condition is not None):
        if (mnemonic in ("call", "rst", "ret", "reti")):
            touched.stack = None
    elif (mnemonic in ("call", "rst")):
        touched.stack = CALL_STACK
    elif (mnemonic in ("ret", "reti")):
        touched.stack = -CALL_STACK

    if (mnemonic == "reti"):
        touched.writes.add("ime")


def _odd(touched:_Touched, mnemonic:str) -> None:
    """
    Work out what follows no pattern.

    Args:
        touched: what is found so far
        mnemonic: the instruction
    """
    if (mnemonic == "daa"):
        touched.reads |= {"a", "f.n", "f.h", "f.c"}
        touched.writes |= {"a", "f.z", "f.h", "f.c"}
    elif (mnemonic == "cpl"):
        touched.reads.add("a")
        touched.writes |= {"a", "f.n", "f.h"}
    elif (mnemonic == "scf"):
        touched.writes |= {"f.n", "f.h", "f.c"}
    elif (mnemonic == "ccf"):
        touched.reads.add("f.c")
        touched.writes |= {"f.n", "f.h", "f.c"}
    elif (mnemonic in ("di", "ei")):
        touched.writes.add("ime")
