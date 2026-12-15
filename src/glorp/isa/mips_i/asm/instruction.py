"""
Instructions of the MIPS I instruction set: one occurrence of a definition.

It has two pairs of inverses: decode and encode go to and from the word,
and lift and lower to and from the tree.
"""

import functools

from glorp.address import Address
from glorp.isa.mips_i.asm.definition import (
    Definition,
    Trait,
    UNNAMED_REGISTERS,
    role_of,
)
from glorp.isa.mips_i.asm.operand import (
    AddressOperand,
    Operand,
)
from glorp.isa.mips_i.context.context import Context
from glorp.lexparse.ast import (
    ASTInstruction,
    ASTNode,
    ASTNumber,
    ASTOperand,
)


class Instruction:
    """
    One instruction, and the base of any that behaves differently.
    """

    def __init__(
        self,
        definition:Definition,
        operands:dict[str, Operand],
    ) -> None:
        """
        Make an instruction.

        Args:
            definition: what it is
            operands: what fills each open field, by role. An ignored
                      field that is left out is zero.
        """
        self.definition:Definition = definition
        self.operands:dict[str, Operand] = operands

    @classmethod
    def decode(
        cls,
        definition:Definition,
        word:int,
        ctx:Context,
    ) -> "Instruction":
        """
        Read an instruction out of its word.

        Args:
            definition: what the word is
            word: the word
            ctx: the state it is decoded in

        Returns:
            the instruction
        """
        operands:dict[str, Operand] = {}
        parts:dict[str, int] = definition.split(word)

        # Each kind of operand reads its own bits.
        for role, field in definition.open.items():
            operands[role] = field.func.from_bits(
                parts[role],
                ctx,
                **field.keywords,
            )

        ret:Instruction = cls(definition, operands)

        return ret

    @classmethod
    def lower(
        cls,
        definition:Definition,
        node:ASTInstruction,
    ) -> "Instruction":
        """
        Read an instruction out of the tree.

        Args:
            definition: what the node's mnemonic is
            node: the node

        Returns:
            the instruction

        Raises:
            ValueError: when it is not written as the definition says
        """
        count:int = len(definition.syntax)

        if (len(node.operands) < count):
            raise ValueError(f"It is written {definition.usage}")

        values:dict[str, ASTNode] = _values_written(definition, node)
        operands:dict[str, Operand] = {}

        # Each kind of operand reads its own node.
        for role, value in values.items():
            field:functools.partial = definition.open[role]
            operands[role] = field.func.from_node(value, **field.keywords)

        ret:Instruction = cls(definition, operands)

        return ret

    @property
    def mnemonic(self) -> str:
        """
        What this is.

        Returns:
            the manual's name for it
        """
        ret:str = self.definition.mnemonic

        return ret

    def has(self, trait:Trait) -> bool:
        """
        Say whether it has a trait.

        Args:
            trait: the trait

        Returns:
            True when it has
        """
        ret:bool = ((self.definition.traits & trait) == trait)

        return ret

    def encode(self, ctx:Context) -> int:
        """
        Pack the fields into the word.

        Args:
            ctx: the state it is encoded in

        Returns:
            the word

        Raises:
            LookupError: when a reference is not bound
            ValueError: when a value does not fit its field
        """
        ret:int = 0

        # Each field emits itself, and its place follows from the order.
        for field in self.definition.fields:
            operand:Operand|None = None

            if (isinstance(field, Operand)):
                operand = field
            else:
                operand = self.operands.get(role_of(field))

            # Only an ignored field can have been left out.
            if (operand is None):
                operand = field(0)

            bits, width = operand.emit(ctx)
            ret = (ret << width) | bits

        return ret

    def lift(self, isa:str) -> ASTInstruction:
        """
        Write the instruction as the tree holds it.

        Args:
            isa: the instruction set's name

        Returns:
            the node, with an ignored field on the end only if it is not
            zero
        """
        nodes:list[ASTNode] = []

        # What is written, in the order it is written.
        for item in self.definition.syntax:
            if (isinstance(item, str)):
                nodes.append(self.operands[item].to_node())
            else:
                nodes.append(self._grouped(*item))

        # Nothing decoded is lost.
        for role in self.definition.ignored:
            if (role in self.operands):
                if (self.operands[role].payload != 0):
                    number:ASTNode = self.operands[role].to_node()
                    nodes.append(ASTOperand(role, [number]))

        ret:ASTInstruction = ASTInstruction(isa, self.mnemonic, nodes)

        return ret

    def register(self, role:str) -> str:
        """
        Name the register in a field.

        Args:
            role: the field's role, or an unnamed register

        Returns:
            the register's name
        """
        ret:str = role

        if (role not in UNNAMED_REGISTERS):
            ret = self.operands[role].payload.name

        return ret

    def registers_read(self) -> set[str]:
        """
        Name what it reads.

        Returns:
            the registers' names
        """
        ret:set[str] = set()

        for role in self.definition.reads:
            ret.add(self.register(role))

        return ret

    def registers_written(self) -> set[str]:
        """
        Name what it writes.

        Returns:
            the registers' names
        """
        ret:set[str] = set()

        for role in self.definition.writes:
            ret.add(self.register(role))

        return ret

    def target(self, ctx:Context) -> Address|None:
        """
        Find the address it can go to.

        Args:
            ctx: the state it is in

        Returns:
            the address, or None where the word does not say
        """
        ret:Address|None = None

        # No instruction has more than one.
        for operand in self.operands.values():
            if (isinstance(operand, AddressOperand)):
                ret = operand.target(ctx)

        return ret

    def _grouped(self, kind:str, roles:tuple[str, ...]) -> ASTOperand:
        """
        Write several fields as one operand.

        Args:
            kind: the operand's kind
            roles: the fields in it

        Returns:
            the operand
        """
        nodes:list[ASTNode] = []

        for role in roles:
            nodes.append(self.operands[role].to_node())

        ret:ASTOperand = ASTOperand(kind, nodes)

        return ret

def _values_written(
    definition:Definition,
    node:ASTInstruction,
) -> dict[str, ASTNode]:
    """
    Match what was written to the fields it fills.

    Args:
        definition: what the node's mnemonic is
        node: the node, with at least as many operands as the syntax

    Returns:
        each value, by its field's role

    Raises:
        ValueError: when it is not written as the definition says
    """
    ret:dict[str, ASTNode] = {}
    count:int = len(definition.syntax)

    # The operands a person always writes come first.
    for item, written in zip(definition.syntax, node.operands[:count]):
        if (isinstance(item, str)):
            ret[item] = written
        else:
            kind, roles = item

            if (not _is_grouped(written, kind, len(roles))):
                raise ValueError(f"It is written {definition.usage}")

            ret.update(zip(roles, written.values))

    # Anything after them is an ignored field, named, with its bits.
    for extra in node.operands[count:]:
        is_ignored_field:bool = False

        if (isinstance(extra, ASTOperand)):
            if (
                (extra.kind in definition.ignored) and
                (extra.kind not in ret) and
                (extra.width is None) and
                (len(extra.values) == 1)
            ):
                is_ignored_field = isinstance(extra.values[0], ASTNumber)

        if (not is_ignored_field):
            raise ValueError(
                f"It is written {definition.usage}, and only an ignored " +
                f"field may follow: {', '.join(definition.ignored)}"
            )

        ret[extra.kind] = extra.values[0]

    return ret

def _is_grouped(node:ASTNode, kind:str, count:int) -> bool:
    """
    Say whether a node is an operand of a kind that holds so many values.

    Args:
        node: the node
        kind: the kind
        count: how many values

    Returns:
        True when it is
    """
    ret:bool = False

    if (isinstance(node, ASTOperand)):
        ret = (
            (node.kind == kind) and
            (node.width is None) and
            (len(node.values) == count)
        )

    return ret
