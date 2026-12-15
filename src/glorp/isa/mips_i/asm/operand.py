"""
Operands for assembly instructions of the MIPS I instruction set.
"""

import enum
import functools
from enum import IntEnum
from typing import Any

from glorp.isa.mips_i.context.context import Context
from glorp.isa.mips_i.context.register import Register

Bits = tuple[int, int]
"""
tuple[value:int, width_in_bits:int]
"""


@enum.unique
class OpCode(IntEnum):
    """
    The primary operation codes: the top 6 bits of an instruction.

    A coprocessor's moves, branches and commands all share its COPn code.
    The fields below pick which is meant (see CoprocessorCode).
    """

    SPECIAL = 0b000000
    REGIMM = 0b000001

    ADDI = 0b001000
    ADDIU = 0b001001
    ANDI = 0b001100
    BEQ = 0b000100
    BGTZ = 0b000111
    BLEZ = 0b000110
    BNE = 0b000101
    COP0 = 0b010000
    COP1 = 0b010001
    COP2 = 0b010010
    COP3 = 0b010011
    J = 0b000010
    JAL = 0b000011
    LB = 0b100000
    LBU = 0b100100
    LH = 0b100001
    LHU = 0b100101
    LUI = 0b001111
    LW = 0b100011
    # We didn't skip zero, it's invalid for LWC.
    LWC1 = 0b110001
    LWC2 = 0b110010
    LWC3 = 0b110011
    LWL = 0b100010
    LWR = 0b100110
    ORI = 0b001101
    SB = 0b101000
    SH = 0b101001
    SLTI = 0b001010
    SLTIU = 0b001011
    SW = 0b101011
    SWC1 = 0b111001
    SWC2 = 0b111010
    SWC3 = 0b111011
    SWL = 0b101010
    SWR = 0b101110
    XORI = 0b001110


@enum.unique
class SpecialCode(IntEnum):
    """
    The function codes of the SPECIAL group: the bottom 6 bits of an
    instruction whose primary code is SPECIAL.
    """

    ADD = 0b100000
    ADDU = 0b100001
    AND = 0b100100
    BREAK = 0b001101
    DIV = 0b011010
    DIVU = 0b011011
    JALR = 0b001001
    JR = 0b001000
    MFHI = 0b010000
    MFLO = 0b010010
    MTHI = 0b010001
    MTLO = 0b010011
    MULT = 0b011000
    MULTU = 0b011001
    NOR = 0b100111
    OR = 0b100101
    SLL = 0b000000
    SLLV = 0b000100
    SLT = 0b101010
    SLTU = 0b101011
    SRA = 0b000011
    SRAV = 0b000111
    SRL = 0b000010
    SRLV = 0b000110
    SUB = 0b100010
    SUBU = 0b100011
    SYSCALL = 0b001100
    XOR = 0b100110


@enum.unique
class RegimmCode(IntEnum):
    """
    The codes of the REGIMM group: the 5 bits in the rt field of an
    instruction whose primary code is REGIMM.
    """

    BGEZ = 0b00001
    BGEZAL = 0b10001
    BLTZ = 0b00000
    BLTZAL = 0b10000


@enum.unique
class CoprocessorCode(IntEnum):
    """
    The codes of a coprocessor group: the 5 bits in the rs field, when the
    co bit at the top of that field is clear.
    """

    MF = 0b00000
    CF = 0b00010
    MT = 0b00100
    CT = 0b00110
    BC = 0b01000


class Operand:
    """
    An assembly operand for the MIPS I instruction set.
    """

    def __init__(
        self,
        payload:Any,
        role:str,
        doc:str,
        width:int,
    ) -> None:
        """
        Make an operand.

        Args:
            payload: the underlying data payload
            role: what role this is playing on the operation: the arg
            doc: documentation for this operand
            width: how wide this operand is, in bits
        """
        self.payload:Any = payload
        self.role:str = role
        self.doc:str = doc
        self.width:int = width

    def emit(self, ctx:Context) -> Bits:
        """
        Emit the bits out of this object.

        Args:
            ctx: the state the instruction is emitted in

        Returns:
            the operand's value and its width in bits

        Raises:
            NotImplementedError: always, for now
        """
        raise NotImplementedError()


class RegisterOperand(Operand):
    """
    A MIPS I register used as an instruction operand.
    """

    def __init__(
        self,
        payload:Register,
        role:str,
        doc:str,
        width:int,
    ) -> None:
        """
        Make an operand.

        Args:
            payload: the register
            role: what role this is playing on the operation: the arg
            doc: documentation for this operand
            width: how wide this operand is, in bits
        """
        super().__init__(payload, role, doc, width)

    def emit(self, ctx:Context) -> Bits:
        """
        Emit the bits out of this object.

        Args:
            ctx: the state the instruction is emitted in

        Returns:
            the operand's value and its width in bits

        Raises:
            NotImplementedError: always, for now
        """
        raise NotImplementedError()


class ConstantOperand(Operand):
    """
    A constant used as an instruction operand.
    """

    def __init__(
        self,
        payload:int,
        role:str,
        doc:str,
        width:int,
    ) -> None:
        """
        Make an operand.

        Args:
            payload: the constant
            role: what role this is playing on the operation: the arg
            doc: documentation for this operand
            width: how wide this operand is, in bits
        """
        super().__init__(payload, role, doc, width)

    def emit(self, ctx:Context) -> Bits:
        """
        Emit the bits out of this object.

        Args:
            ctx: the state the instruction is emitted in

        Returns:
            the operand's value and its width in bits

        Raises:
            NotImplementedError: always, for now
        """
        raise NotImplementedError()


class AddressOperand(Operand):
    """
    An address used as an instruction operand.
    """

    def __init__(
        self,
        payload:int,
        role:str,
        doc:str,
        width:int,
    ) -> None:
        """
        Make an operand.

        Args:
            payload: the address
            role: what role this is playing on the operation: the arg
            doc: documentation for this operand
            width: how wide this operand is, in bits
        """
        super().__init__(payload, role, doc, width)

    def emit(self, ctx:Context) -> Bits:
        """
        Emit the bits out of this object.

        Args:
            ctx: the state the instruction is emitted in

        Returns:
            the operand's value and its width in bits

        Raises:
            NotImplementedError: always, for now
        """
        raise NotImplementedError()


OpOperand = functools.partial(
    ConstantOperand,
    role="op",
    doc="operation code",
    width=6,
)
"""
operation code
"""

RdOperand = functools.partial(
    RegisterOperand,
    role="rd",
    doc="CPU register which receives the result (register destination)",
    width=5,
)
"""
CPU register which receives the result (register destination)
"""

RsOperand = functools.partial(
    RegisterOperand,
    role="rs",
    doc="CPU register used as operand (register specifier)",
    width=5,
)
"""
CPU register used as operand (register specifier)
"""

RtOperand = functools.partial(
    RegisterOperand,
    role="rt",
    doc=(
        "CPU register used as operand (register target - " +
        "source/destination) or branch condition"
    ),
    width=5,
)
"""
CPU register used as operand (register target - source/destination) or
branch condition
"""

ImmOperand = functools.partial(
    ConstantOperand,
    role="imm",
    doc=(
        "16-bit immediate constant - immediate value, branch " +
        "displacement or address displacement"
    ),
    width=16,
)
"""
16-bit immediate constant - immediate value, branch displacement or address
displacement
"""

TargetOperand = functools.partial(
    AddressOperand,
    role="target",
    doc="jump target address",
    width=26,
)
"""
jump target address
"""

ShamtOperand = functools.partial(
    ConstantOperand,
    role="shamt",
    doc="shift amount",
    width=5,
)
"""
shift amount
"""

FunctOperand = functools.partial(
    ConstantOperand,
    role="funct",
    doc="function field",
    width=6,
)
"""
function field
"""
