"""
Operands for assembly instructions of the MIPS I instruction set, and the
fields they fill. See docs/design.md, "How a MIPS I instruction is put
together".
"""

import enum
import functools
from enum import (
    Enum,
    IntEnum,
)
from typing import Any

from glorp.address import Address
from glorp.isa.mips_i.context.context import Context
from glorp.isa.mips_i.context.register import (
    GENERAL_FILE,
    REGISTERS,
    Register,
)
from glorp.lexparse.ast import (
    ASTNode,
    ASTNumber,
    ASTReference,
    ASTRegister,
    Part,
)

WORD_BYTES:int = 4
"""
How long an instruction or a word is, in bytes.
"""

WORD_MASK:int = 0xFFFFFFFF
"""
All of a 32 bit value.
"""

HALF_BITS:int = 16
"""
How many bits an address's low part has, and its high part.
"""

HALF_MASK:int = 0xFFFF
"""
All of one half of an address.
"""

REGION_MASK:int = 0xF0000000
"""
The bits of a jump's target that come from its delay slot's address.
"""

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


class Extension(Enum):
    """
    How the processor widens a constant, which says how it is written.
    """

    ZERO = "zero extended, so written unsigned"
    SIGN = "sign extended, so written signed"


class AddressForm(Enum):
    """
    How an address is packed into its field.
    """

    RELATIVE = "a count of words from the delay slot"
    REGION = "a word in the delay slot's 256 MB region"


class Operand:
    """
    An assembly operand for the MIPS I instruction set: one field's value.

    The payload is what the field says, and the bits are how it says it.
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

    @classmethod
    def from_bits(cls, bits:int, ctx:Context, **bound:Any) -> "Operand":
        """
        Read an operand out of a field.

        Args:
            bits: what is in the field
            ctx: the state the instruction is decoded in
            bound: what the field's definition binds

        Returns:
            the operand

        Raises:
            NotImplementedError: always, as each kind has its own
        """
        raise NotImplementedError()

    @classmethod
    def from_node(cls, node:ASTNode, **bound:Any) -> "Operand":
        """
        Read an operand out of the tree.

        Args:
            node: what was written
            bound: what the field's definition binds

        Returns:
            the operand

        Raises:
            NotImplementedError: always, as each kind has its own
        """
        raise NotImplementedError()

    def emit(self, ctx:Context) -> Bits:
        """
        Emit the bits out of this object.

        Args:
            ctx: the state the instruction is emitted in

        Returns:
            the operand's value and its width in bits

        Raises:
            NotImplementedError: always, as each kind has its own
        """
        raise NotImplementedError()

    def to_node(self) -> ASTNode:
        """
        Write this operand as the tree holds it.

        Returns:
            the payload as a node
        """
        ret:ASTNode|None = None

        # What was named stays named, and anything else is a number.
        if (isinstance(self.payload, ASTReference)):
            ret = self.payload
        else:
            ret = ASTNumber(int(self.payload))

        return ret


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
        file:str=GENERAL_FILE,
    ) -> None:
        """
        Make an operand.

        Args:
            payload: the register
            role: what role this is playing on the operation: the arg
            doc: documentation for this operand
            width: how wide this operand is, in bits
            file: which set of registers the field chooses from

        Raises:
            ValueError: when the register is in another set
        """
        # The field's number would mean a different register.
        if (payload.file != file):
            raise ValueError(
                f"{role} takes a {file} register, and reg.{payload.name} " +
                "is not one"
            )

        super().__init__(payload, role, doc, width)

        self.file:str = file

    @classmethod
    def from_bits(
        cls,
        bits:int,
        ctx:Context,
        **bound:Any,
    ) -> "RegisterOperand":
        """
        Read a register out of a field.

        Args:
            bits: the register's number
            ctx: the state the instruction is decoded in
            bound: what the field's definition binds

        Returns:
            the operand
        """
        file:str = bound.get("file", GENERAL_FILE)
        ret:RegisterOperand = cls(REGISTERS.numbered(file, bits), **bound)

        return ret

    @classmethod
    def from_node(cls, node:ASTNode, **bound:Any) -> "RegisterOperand":
        """
        Read a register out of the tree.

        Args:
            node: what was written
            bound: what the field's definition binds

        Returns:
            the operand

        Raises:
            ValueError: when it is not a register that fits the field
        """
        # A number here is most likely a forgotten "reg.".
        if (not isinstance(node, ASTRegister)):
            raise ValueError(f"{bound['role']} takes a register, as reg.t0")

        ret:RegisterOperand = cls(REGISTERS.named(node.name), **bound)

        return ret

    def emit(self, ctx:Context) -> Bits:
        """
        Emit the register's number.

        Args:
            ctx: the state the instruction is emitted in

        Returns:
            the number and its width in bits
        """
        ret:Bits = (self.payload.number, self.width)

        return ret

    def to_node(self) -> ASTNode:
        """
        Write the register as the tree holds it.

        Returns:
            the register, by the name it is printed with
        """
        ret:ASTNode = ASTRegister(self.payload.name)

        return ret


class ConstantOperand(Operand):
    """
    A constant used as an instruction operand.
    """

    def __init__(
        self,
        payload:int|ASTReference,
        role:str,
        doc:str,
        width:int,
        extension:Extension=Extension.ZERO,
    ) -> None:
        """
        Make an operand.

        Args:
            payload: the constant, or a reference whose address gives it
            role: what role this is playing on the operation: the arg
            doc: documentation for this operand
            width: how wide this operand is, in bits
            extension: how the processor widens it
        """
        super().__init__(payload, role, doc, width)

        self.extension:Extension = extension

    @classmethod
    def from_bits(
        cls,
        bits:int,
        ctx:Context,
        **bound:Any,
    ) -> "ConstantOperand":
        """
        Read a constant out of a field.

        Args:
            bits: what is in the field
            ctx: the state the instruction is decoded in
            bound: what the field's definition binds

        Returns:
            the operand, signed if the processor sign extends it
        """
        value:int = bits
        extension:Extension = bound.get("extension", Extension.ZERO)

        # The top bit is the sign's only where it gets extended.
        if (extension == Extension.SIGN):
            value = _signed(bits, bound["width"])

        ret:ConstantOperand = cls(value, **bound)

        return ret

    @classmethod
    def from_node(cls, node:ASTNode, **bound:Any) -> "ConstantOperand":
        """
        Read a constant out of the tree.

        Args:
            node: what was written
            bound: what the field's definition binds

        Returns:
            the operand

        Raises:
            ValueError: when it is neither a number nor a reference
        """
        payload:int|ASTReference = _payload_of(node, bound["role"])
        ret:ConstantOperand = cls(payload, **bound)

        return ret

    def emit(self, ctx:Context) -> Bits:
        """
        Emit the constant.

        Args:
            ctx: the state the instruction is emitted in

        Returns:
            its bits and their width

        Raises:
            ValueError: when it does not fit the field
        """
        ret:Bits|None = None

        # A part of an address is raw bits, and is not judged by its sign.
        if (isinstance(self.payload, ASTReference)):
            if (self.payload.part == Part.ALL):
                address:Address = ctx.address_of(self.payload)
                ret = (self._fitted(address.offset), self.width)
            else:
                ret = (self._part(self.payload, ctx), self.width)
        else:
            ret = (self._fitted(self.payload), self.width)

        return ret

    def _fitted(self, value:int) -> int:
        """
        Turn a value into the field's bits, refusing one that does not fit.

        Args:
            value: the value as written

        Returns:
            the bits

        Raises:
            ValueError: when it does not fit
        """
        lowest:int = 0
        end:int = 1 << self.width

        # A signed field gives up half its reach to the negatives.
        if (self.extension == Extension.SIGN):
            end = end >> 1
            lowest = -end

        if ((value < lowest) or (value >= end)):
            msg:str = (
                f"{value:#x} does not fit {self.role}, which holds " +
                f"{lowest:#x} to below {end:#x} ({self.extension.value})"
            )

            # The usual slip is the raw bits of a negative number.
            if (
                (self.extension == Extension.SIGN) and
                (value >= end) and
                (value < (end << 1))
            ):
                msg += f". Those bits are written {value - (end << 1):#x}"

            raise ValueError(msg)

        ret:int = value & ((1 << self.width) - 1)

        return ret

    def _part(self, reference:ASTReference, ctx:Context) -> int:
        """
        Take one half of what a reference names.

        Args:
            reference: the reference, which says the part
            ctx: the state the instruction is emitted in

        Returns:
            the half's bits

        Raises:
            ValueError: when the field is no half, or the part is not one
                        MIPS I has
        """
        ret:int = 0
        value:int = ctx.address_of(reference).offset

        # Only a 16 bit field holds half an address.
        if (self.width != HALF_BITS):
            raise ValueError(f"{self.role} cannot hold part of an address")

        match reference.part:
            case Part.LOW:
                ret = value & HALF_MASK
            case Part.HIGH:
                ret = (value >> HALF_BITS) & HALF_MASK
            case Part.CARRIED_HIGH:
                # One more, when the low half will be read as negative.
                carried:int = value + (1 << (HALF_BITS - 1))
                ret = (carried >> HALF_BITS) & HALF_MASK
            case _:
                raise ValueError(
                    f"MIPS I addresses have no {reference.part.value} part"
                )

        return ret


class AddressOperand(Operand):
    """
    An address used as an instruction operand.

    It is always the whole address, whatever the field holds of it.
    """

    def __init__(
        self,
        payload:int|ASTReference,
        role:str,
        doc:str,
        width:int,
        form:AddressForm,
    ) -> None:
        """
        Make an operand.

        Args:
            payload: the address, or a reference to it
            role: what role this is playing on the operation: the arg
            doc: documentation for this operand
            width: how wide this operand is, in bits
            form: how the field holds the address
        """
        super().__init__(payload, role, doc, width)

        self.form:AddressForm = form

    @classmethod
    def from_bits(
        cls,
        bits:int,
        ctx:Context,
        **bound:Any,
    ) -> "AddressOperand":
        """
        Read an address out of a field.

        Args:
            bits: what is in the field
            ctx: the state the instruction is decoded in
            bound: what the field's definition binds

        Returns:
            the operand, named where the context has a name for it
        """
        target:int = 0
        slot:int = ctx.address.offset + WORD_BYTES

        # Both forms are worked out from the delay slot.
        match bound["form"]:
            case AddressForm.RELATIVE:
                words:int = _signed(bits, bound["width"])
                target = (slot + (words * WORD_BYTES)) & WORD_MASK
            case AddressForm.REGION:
                target = (slot & REGION_MASK) | (bits * WORD_BYTES)
            case _:
                raise ValueError(f"{bound['form']} is not a form of address")

        # A name is written where one is known, and else the number.
        payload:int|ASTReference = target
        named:ASTReference|None = ctx.reference_to(Address(
            ctx.address.space,
            ctx.address.bank,
            target,
        ))

        if (named is not None):
            payload = named

        ret:AddressOperand = cls(payload, **bound)

        return ret

    @classmethod
    def from_node(cls, node:ASTNode, **bound:Any) -> "AddressOperand":
        """
        Read an address out of the tree.

        Args:
            node: what was written
            bound: what the field's definition binds

        Returns:
            the operand

        Raises:
            ValueError: when it is neither a number nor a whole reference
        """
        payload:int|ASTReference = _payload_of(node, "A target")

        # Half an address is nowhere to go.
        if (isinstance(payload, ASTReference)):
            if (payload.part != Part.ALL):
                raise ValueError("A target is a whole address, not a part")

        ret:AddressOperand = cls(payload, **bound)

        return ret

    def target(self, ctx:Context) -> Address:
        """
        Find the address meant.

        Args:
            ctx: the state the instruction is in

        Returns:
            the address

        Raises:
            ValueError: when it is in another space
        """
        ret:Address|None = None

        # A bare number is in the space and bank it is used from.
        if (isinstance(self.payload, ASTReference)):
            ret = ctx.address_of(self.payload)
        else:
            ret = Address(ctx.address.space, ctx.address.bank, self.payload)

        if (ret.space != ctx.address.space):
            raise ValueError(
                f"{ret} cannot be reached from {ctx.address}: it is in " +
                "another space"
            )

        return ret

    def emit(self, ctx:Context) -> Bits:
        """
        Emit the bits that reach the address.

        Args:
            ctx: the state the instruction is emitted in

        Returns:
            the bits and their width

        Raises:
            ValueError: when it is not on a word or cannot be reached
        """
        ret:Bits|None = None
        target:Address = self.target(ctx)
        slot:int = ctx.address.offset + WORD_BYTES

        # Nothing is ever rounded or truncated to fit.
        if (
            ((target.offset % WORD_BYTES) != 0) or
            (target.offset > WORD_MASK)
        ):
            raise ValueError(f"{target} is not the address of a word")

        match self.form:
            case AddressForm.RELATIVE:
                ret = (self._relative(target.offset, slot), self.width)
            case AddressForm.REGION:
                ret = (self._region(target.offset, slot), self.width)
            case _:
                raise ValueError(f"{self.form} is not a form of address")

        return ret

    def _relative(self, target:int, slot:int) -> int:
        """
        Count the words from a delay slot to a target.

        Args:
            target: the target
            slot: the delay slot's address

        Returns:
            the count's bits

        Raises:
            ValueError: when a branch does not reach that far
        """
        distance:int = _signed((target - slot) & WORD_MASK, WORD_BYTES * 8)
        reach:int = (1 << (self.width - 1)) * WORD_BYTES

        # It is the same reach both ways, less a word going forward.
        if ((distance < -reach) or (distance >= reach)):
            raise ValueError(
                f"A branch at {slot - WORD_BYTES:#x} cannot reach " +
                f"{target:#x}: it goes {reach:#x} bytes each way"
            )

        ret:int = (distance // WORD_BYTES) & ((1 << self.width) - 1)

        return ret

    def _region(self, target:int, slot:int) -> int:
        """
        Find a target's word within a delay slot's region.

        Args:
            target: the target
            slot: the delay slot's address

        Returns:
            the word's bits

        Raises:
            ValueError: when the target is in another region
        """
        # The top four bits are the slot's and cannot be chosen.
        if ((target & REGION_MASK) != (slot & REGION_MASK)):
            raise ValueError(
                f"A jump at {slot - WORD_BYTES:#x} cannot reach " +
                f"{target:#x}, which is in another 256 MB region"
            )

        ret:int = (target & ~REGION_MASK) // WORD_BYTES

        return ret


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

SignedImmOperand = functools.partial(ImmOperand, extension=Extension.SIGN)
"""
16-bit immediate constant that the processor sign extends
"""

BranchOperand = functools.partial(
    AddressOperand,
    role="imm",
    doc="branch target address, held as a displacement in words",
    width=16,
    form=AddressForm.RELATIVE,
)
"""
branch target address, held as a displacement in words
"""

TargetOperand = functools.partial(
    AddressOperand,
    role="target",
    doc="jump target address",
    width=26,
    form=AddressForm.REGION,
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

RsCodeOperand = functools.partial(
    ConstantOperand,
    role="rs",
    doc="the rs field where it is not a register",
    width=5,
)
"""
the rs field where it is not a register: a code, or ignored
"""

RtCodeOperand = functools.partial(
    ConstantOperand,
    role="rt",
    doc="the rt field where it is not a register",
    width=5,
)
"""
the rt field where it is not a register: a code, or ignored
"""

RdCodeOperand = functools.partial(
    ConstantOperand,
    role="rd",
    doc="the rd field where it is not a register",
    width=5,
)
"""
the rd field where it is not a register: ignored
"""

CodeOperand = functools.partial(
    ConstantOperand,
    role="code",
    doc="the whole code of a syscall or break",
    width=20,
)
"""
the whole code of a syscall or break
"""

CoOperand = functools.partial(
    ConstantOperand,
    role="co",
    doc="whether the word is a coprocessor command",
    width=1,
)
"""
whether the word is a coprocessor command
"""

CofunOperand = functools.partial(
    ConstantOperand,
    role="cofun",
    doc="a coprocessor's command",
    width=25,
)
"""
a coprocessor's command
"""

def _signed(bits:int, width:int) -> int:
    """
    Read bits as a signed number.

    Args:
        bits: the bits
        width: how many there are

    Returns:
        the number
    """
    sign:int = 1 << (width - 1)
    ret:int = (bits & (sign - 1)) - (bits & sign)

    return ret

def _payload_of(node:ASTNode, what:str) -> int|ASTReference:
    """
    Take a number or a reference out of the tree.

    Args:
        node: what was written
        what: what wants it, for the error

    Returns:
        the number, or the reference itself

    Raises:
        ValueError: when it is neither
    """
    ret:int|ASTReference = 0

    # A register or an operand with a kind means nothing in these fields.
    match node:
        case ASTNumber():
            ret = node.value
        case ASTReference():
            ret = node
        case _:
            raise ValueError(
                f"{what} takes a number or a name, not " +
                f"an {type(node).__name__}"
            )

    return ret
