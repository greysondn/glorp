"""
What lowering writes MIPS I with: machine level nodes, and their no-ops.
"""

from glorp.isa.mips_i import registry
from glorp.isa.mips_i.asm.definition import (
    Flow,
    Trait,
    HI,
    LO,
)
from glorp.isa.mips_i.asm.instruction import Instruction
from glorp.isa.mips_i.frame import ZERO
from glorp.lexparse.ast import (
    ASTInstruction,
    ASTLabel,
    ASTLabelReference,
    ASTNode,
    ASTNumber,
    ASTOperand,
    ASTReference,
    ASTRegister,
    ORIGIN,
    Part,
)

LOWERED_FROM:str = "lowered_from"
"""
The annotation that holds the portable node an instruction came from.
"""

OFFSET:str = "offset"
"""
The kind of an operand that is a place in memory.
"""

WORD_MASK:int = 0xFFFFFFFF
"""
All of a word.
"""

SIGN_BIT:int = 0x80000000
"""
A word's top bit.
"""

HALF_MASK:int = 0xFFFF
"""
All of an immediate.
"""

HALF_BITS:int = 16
"""
How many bits an immediate is.
"""

SIGNED_HALF_END:int = 0x8000
"""
One past the largest signed immediate.
"""


class Emitter:
    """
    One run of lowered statements, as it is written.
    """

    def __init__(self, isa:str) -> None:
        """
        Make an empty run.

        Args:
            isa: the isa its instructions state
        """
        self.isa:str = isa
        self.nodes:list[ASTNode] = []
        self._source:ASTNode|None = None
        self._comment:str|None = None

    def begin(self, source:ASTNode, comment:str) -> None:
        """
        Start on a statement.

        Args:
            source: what is being lowered
            comment: what to print over its first instruction
        """
        self._source = source
        self._comment = comment

    def op(self, mnemonic:str, *operands:ASTNode|int|str) -> None:
        """
        Write one instruction.

        Args:
            mnemonic: the manual's name
            operands: nodes, numbers, and registers by their names
        """
        written:list[ASTNode] = []

        for operand in operands:
            written.append(_node_of(operand))

        node:ASTInstruction = ASTInstruction(self.isa, mnemonic, written)
        node.annotations[LOWERED_FROM] = self._source

        if (self._comment is not None):
            node.annotations[ORIGIN] = self._comment
            self._comment = None

        self.nodes.append(node)

    def no_op(self) -> None:
        """
        Write a no-op.
        """
        self.op("sll", ZERO, ZERO, 0)

    def take(self, node:ASTInstruction) -> None:
        """
        Pass a person's instruction through as it is.

        Args:
            node: the instruction
        """
        self._comment = None
        self.nodes.append(node)

    def label(self, name:str) -> None:
        """
        Put a label here.

        Args:
            name: the label
        """
        self.nodes.append(ASTLabel(name))

    def jump(self, label:str) -> None:
        """
        Go to a label, filling the slot with a no-op.

        It is a branch, so that it is the same wherever the body is.

        Args:
            label: the label
        """
        self.branch("beq", ZERO, ZERO, label)

    def branch(self, mnemonic:str, left:str, right:str, label:str) -> None:
        """
        Branch on two registers, filling the slot with a no-op.

        Args:
            mnemonic: beq or bne
            left: one register
            right: the other
            label: where to
        """
        self.op(mnemonic, left, right, ASTLabelReference(label))
        self.no_op()

    def move(self, into:str, held:str) -> None:
        """
        Copy a register, unless it is there already.

        Args:
            into: where to
            held: where from
        """
        if (into != held):
            self.op("addu", into, held, ZERO)

    def constant(self, into:str, value:int) -> None:
        """
        Put a number in a register, in as few instructions as it takes.

        Args:
            into: the register
            value: the number, whose low 32 bits are taken
        """
        bits:int = value & WORD_MASK

        if (bits == 0):
            self.move(into, ZERO)
        elif (is_signed_half(bits)):
            self.op("addiu", into, ZERO, as_signed(bits))
        elif (bits <= HALF_MASK):
            self.op("ori", into, ZERO, bits)
        else:
            self.op("lui", into, bits >> HALF_BITS)

            if ((bits & HALF_MASK) != 0):
                self.op("ori", into, into, bits & HALF_MASK)

def place(offset:ASTNode|int, base:str) -> ASTOperand:
    """
    Make an operand that is a place in memory.

    Args:
        offset: how far from the register
        base: the register

    Returns:
        the operand
    """
    ret:ASTOperand = ASTOperand(OFFSET, [_node_of(offset), _node_of(base)])

    return ret

def low(reference:ASTReference) -> ASTReference:
    """
    Make a reference to the low part of where a name is.

    Args:
        reference: the name as written

    Returns:
        the reference
    """
    ret:ASTReference = ASTReference(reference.name, part=Part.LOW)

    return ret

def carried_high(reference:ASTReference) -> ASTReference:
    """
    Make a reference to the high part that goes with a signed low one.

    Args:
        reference: the name as written

    Returns:
        the reference
    """
    ret:ASTReference = ASTReference(reference.name, part=Part.CARRIED_HIGH)

    return ret

def as_signed(value:int) -> int:
    """
    Read a number's low 32 bits as signed.

    Args:
        value: the number

    Returns:
        what those bits are, signed
    """
    ret:int = ((value & WORD_MASK) ^ SIGN_BIT) - SIGN_BIT

    return ret

def is_signed_half(value:int) -> bool:
    """
    Say whether a word's bits are what a sign extended immediate gives.

    Args:
        value: the word

    Returns:
        True when they are
    """
    signed:int = as_signed(value)
    ret:bool = (
        (signed >= -SIGNED_HALF_END) and
        (signed < SIGNED_HALF_END)
    )

    return ret

def with_waits(
    nodes:list[ASTNode],
    registered:registry.Registry,
    isa:str,
) -> list[ASTNode]:
    """
    Put a no-op after each load that what follows reads too soon.

    Only where one of the two is lowering's: asm is checked and never
    changed. Lowering puts nothing in a delay slot but a no-op and writes
    neither HI, LO nor the GTE, so a load is all it has to wait on.

    Args:
        nodes: the lowered statements, which are left as they are
        registered: the instructions known
        isa: the isa a no-op states

    Returns:
        them, with the no-ops
    """
    waits:dict[int, int] = {}
    before:list[tuple[int, ASTInstruction, Instruction]] = []

    for number, node in enumerate(nodes):
        if (isinstance(node, ASTInstruction)):
            definition, instruction_class = registered.named(node.mnemonic)
            here:Instruction = instruction_class.lower(definition, node)

            if (len(before) > 0):
                short:int = _short_of_settled(before, here)

                if (_collides(before, node, here)):
                    short = max(short, 1)

                if (short > 0):
                    waits[before[-1][0]] = short

            before.append((number, node, here))

    ret:list[ASTNode] = []

    for number, node in enumerate(nodes):
        ret.append(node)

        if (number in waits):
            # Straight after the load, so that a jump to what reads is short.
            waiting:Emitter = Emitter(isa)

            for _ in range(waits[number]):
                waiting.no_op()

            ret.extend(waiting.nodes)

    return ret

def _short_of_settled(
    before:list[tuple[int, ASTInstruction, Instruction]],
    here:Instruction,
) -> int:
    """
    Say how many instructions a multiply or divide still has to wait, as
    one too soon after a read of HI or LO spoils what was read.

    Args:
        before: the instructions ahead of it, with where they are
        here: the instruction, as the processor has it

    Returns:
        how many no-ops it needs ahead of it
    """
    ret:int = 0

    if (here.has(Trait.MULTIPLIES)):
        for distance, (_, _, earlier) in enumerate(reversed(before[-2:])):
            if ({HI, LO} & earlier.registers_read()):
                ret = max(ret, 2 - distance)

    return ret

def _collides(
    before:list[tuple[int, ASTInstruction, Instruction]],
    node:ASTInstruction,
    here:Instruction,
) -> bool:
    """
    Say whether an instruction reads a load that has not landed.

    Args:
        before: the instructions ahead of it, with where they are
        node: the instruction
        here: the same, as the processor has it

    Returns:
        True when lowering has to wait
    """
    ret:bool = False
    _, loader, loading = before[-1]

    # A load in a delay slot does not run on into what is below it.
    in_slot:bool = False

    if (len(before) > 1):
        in_slot = (before[-2][2].definition.flow != Flow.NEXT)

    if (
        (loading.has(Trait.DELAYED)) and
        (not in_slot) and
        (
            (LOWERED_FROM in loader.annotations) or
            (LOWERED_FROM in node.annotations)
        )
    ):
        register:str = loading.register("rt")
        ret = ((register != ZERO) and (register in here.registers_read()))

    return ret

def _node_of(value:ASTNode|int|str) -> ASTNode:
    """
    Make an operand's node from what it was given as.

    Args:
        value: a node, a number or a register's name

    Returns:
        the node
    """
    ret:ASTNode|None = None

    match value:
        case int():
            ret = ASTNumber(value)
        case str():
            ret = ASTRegister(value)
        case _:
            ret = value

    return ret
