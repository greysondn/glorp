"""
The registry of MIPS I's instructions: both directions from one table.

It is searched by the primary opcode, then by whatever tells that opcode's
group apart. Nothing outside this package looks inside it.
"""

from enum import IntEnum

from glorp.isa.mips_i.asm.definition import Definition
from glorp.isa.mips_i.asm.instruction import Instruction
from glorp.isa.mips_i.asm.operand import (
    CoprocessorCode,
    OpCode,
    RegimmCode,
    SpecialCode,
)

Entry = tuple[Definition, type[Instruction]]
"""
tuple[what the instruction is, the class that deals with it]
"""

OP_SHIFT:int = 26
"""
Where the primary opcode starts.
"""

RS_SHIFT:int = 21
"""
Where the rs field starts.
"""

RT_SHIFT:int = 16
"""
Where the rt field starts.
"""

CO_SHIFT:int = 25
"""
Where the bit is that makes a coprocessor's word a command.
"""

FIVE_BITS:int = 0x1F
"""
All of a register sized field.
"""

SIX_BITS:int = 0x3F
"""
All of an opcode or function field.
"""

COFUN_MASK:int = 0x1FFFFFF
"""
All of a coprocessor's command.
"""


class Registry:
    """
    The instructions one MIPS I back end knows.
    """

    def __init__(self) -> None:
        """
        Make a registry with nothing in it.
        """
        self._by_mnemonic:dict[str, Entry] = {}
        self._by_op:dict[int, list[Entry]] = {}

    def __len__(self) -> int:
        """
        Count the instructions registered.

        Returns:
            the count
        """
        ret:int = len(self._by_mnemonic)

        return ret

    def add(
        self,
        definition:Definition,
        instruction_class:type[Instruction]=Instruction,
    ) -> None:
        """
        Register an instruction, in both directions.

        Args:
            definition: what it is
            instruction_class: the class that deals with it, where it
                               behaves differently from the rest

        Raises:
            ValueError: when it is there already, or some word could be it
                        or another and neither is the more exact
        """
        if (definition.mnemonic in self._by_mnemonic):
            raise ValueError(f"{definition.mnemonic} is registered already")

        op:int = definition.match >> OP_SHIFT

        # The op is what it is searched by, so it has to be fixed.
        if (((definition.mask >> OP_SHIFT) & SIX_BITS) != SIX_BITS):
            raise ValueError(f"{definition.mnemonic} does not fix its op")

        for other, _ in self._by_op.get(op, []):
            if (_is_ambiguous(definition, other)):
                raise ValueError(
                    f"{definition.mnemonic} and {other.mnemonic} could be " +
                    "the same word"
                )

        entry:Entry = (definition, instruction_class)
        self._by_mnemonic[definition.mnemonic] = entry
        self._by_op.setdefault(op, []).append(entry)

    def named(self, mnemonic:str) -> Entry:
        """
        Find an instruction by its mnemonic.

        Args:
            mnemonic: the manual's name for it

        Returns:
            its entry

        Raises:
            LookupError: when none is registered
        """
        if (mnemonic not in self._by_mnemonic):
            raise LookupError(
                f"mips_i has no {mnemonic!r} registered: add its " +
                "definition to glorp.isa.mips_i.definitions"
            )

        ret:Entry = self._by_mnemonic[mnemonic]

        return ret

    def find(self, word:int) -> Entry|None:
        """
        Find what a word is.

        Args:
            word: the word

        Returns:
            the most exact entry it matches, or None if it matches none
        """
        ret:Entry|None = None
        best:int = -1

        # A word with a name of its own wins over the general command.
        for entry in self._by_op.get(word >> OP_SHIFT, []):
            definition:Definition = entry[0]

            if (
                ((word & definition.mask) == definition.match) and
                (definition.mask.bit_count() > best)
            ):
                ret = entry
                best = definition.mask.bit_count()

        return ret

def describe(word:int) -> str:
    """
    Say what codes a word has, so that an error says which entry to write.

    Args:
        word: the word

    Returns:
        the opcode, and the code under it if it has one, with their names
    """
    op:int = word >> OP_SHIFT
    ret:str = f"op {op:#04x}{_name_in(OpCode, op)}"
    rs:int = (word >> RS_SHIFT) & FIVE_BITS
    rt:int = (word >> RT_SHIFT) & FIVE_BITS

    # Each group keeps its sub-opcode in a field of its own.
    match op:
        case OpCode.SPECIAL:
            funct:int = word & SIX_BITS
            ret += f", funct {funct:#04x}{_name_in(SpecialCode, funct)}"
        case OpCode.REGIMM:
            ret += f", rt {rt:#04x}{_name_in(RegimmCode, rt)}"
        case OpCode.COP0 | OpCode.COP1 | OpCode.COP2 | OpCode.COP3:
            if (((word >> CO_SHIFT) & 1) == 1):
                ret += f", command {word & COFUN_MASK:#x}"
            else:
                ret += f", rs {rs:#04x}{_name_in(CoprocessorCode, rs)}"

            if (rs == CoprocessorCode.BC):
                ret += f", rt {rt:#04x}"
        case _:
            pass

    return ret

def _name_in(codes:type[IntEnum], value:int) -> str:
    """
    Find a code's name in its table.

    Args:
        codes: the table
        value: the code

    Returns:
        the name in brackets, or nothing if the table has none
    """
    ret:str = ""

    for code in codes:
        if (code == value):
            ret = f" ({code.name})"

    return ret

def _is_ambiguous(one:Definition, other:Definition) -> bool:
    """
    Say whether a word could be either of two and neither is more exact.

    Args:
        one: a definition
        other: another

    Returns:
        True when one could
    """
    shared:int = one.mask & other.mask
    overlaps:bool = ((one.match & shared) == (other.match & shared))

    # One is more exact when it fixes all the other does and then more.
    is_nested:bool = (
        (shared in (one.mask, other.mask)) and
        (one.mask != other.mask)
    )

    ret:bool = ((overlaps) and (not is_nested))

    return ret
