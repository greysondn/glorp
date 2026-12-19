"""
Raising a decoded MIPS I function to portable statements by following what
its registers hold.

MIPS I reaches memory through a register that holds an address, but the
address is a number built where it is used (`lui` and then `ori` or `addiu`),
so it is known when it is read: a load or a store from a register that holds a
number is of the variable at that address. What is read goes on in registers,
which hold a number, a variable's value, or one operation of those, until it
is stored: `x = x + 1` is a load, an add and a store, whatever registers
they are in.

A function is raised whole or not at all. It has to be straight-line (a
branch or a label is not read here yet), every load and store has to reach a
variable of the width it is, the value stored has to be one operation of
variables and numbers, and it ends in `jr ra` and its delay slot, which
is a nop. What the registers hold at the end is lost, as what the accumulator
holds is on the other processors.
"""

from collections.abc import (
    Mapping,
    Sequence,
)
from typing import NamedTuple

from glorp.lexparse.ast import (
    ASTAssignment,
    ASTBinaryOperation,
    ASTInstruction,
    ASTNode,
    ASTNumber,
    ASTOperand,
    ASTReference,
    ASTRegister,
    ASTRegisterOperation,
    Operator,
)

WORD_BITS:int = 32
"""
How wide a register is.
"""

ADDRESS_MASK:int = 0x1FFFFFFF
"""
What an address is, whichever of its mirrors the program writes: the top
three bits choose a mirror of the same memory.
"""

LOADS:dict[str, int] = {"lbu": 8, "lhu": 16, "lw": 32}
"""
The loads that read a variable, with its bits. The loads that extend the
sign are left out, as a variable has no sign here to say which.
"""

STORES:dict[str, int] = {"sb": 8, "sh": 16, "sw": 32}
"""
The stores, with the bits each writes.
"""

OPERATORS:dict[str, Operator] = {
    "+": Operator.ADD,
    "-": Operator.SUBTRACT,
    "&": Operator.BIT_AND,
    "|": Operator.BIT_OR,
    "^": Operator.BIT_XOR,
    "<<": Operator.SHIFT_LEFT,
    ">>": Operator.SHIFT_RIGHT,
}
"""
How an operation of a register reads, as the operator it is.
"""

CLOSED:frozenset[str] = frozenset(("+", "-", "&", "|", "^", "<<"))
"""
The operations whose low bits depend only on the low bits of what they work
on, so that working a narrow variable in a wide register and storing it back
is the same as working it at its own width.
"""


class Held(NamedTuple):
    """
    What a register holds.

    Attributes:
        number: its value, where it is a number, else None
        written: the variable's reference, or the operation of variables and
                 numbers, where it is one, else None
        bits: how wide the variables in it are, where there are any
    """

    number:int|None=None
    written:ASTNode|None=None
    bits:int=WORD_BITS


class Raising:
    """
    Raises one function, once.
    """

    def __init__(
        self,
        widths:Mapping[str, int],
        places:Mapping[int, str],
    ) -> None:
        """
        Get ready.

        Args:
            widths: the bits of each variable, by its name in source
            places: each variable's name by its address, with the mirror of
                    the address taken off
        """
        self._widths:Mapping[str, int] = widths
        self._places:Mapping[int, str] = places
        self._held:dict[str, Held] = {"zero": Held(0)}
        self._loaded:str|None = None

    def raised(self, body:Sequence[ASTNode]) -> list[ASTNode]|None:
        """
        Raise a body.

        Args:
            body: the statements

        Returns:
            the statements they are, or None where any is not read
        """
        ret:list[ASTNode]|None = []
        last:int = self._end(body)
        number:int = 0

        if (last < 0):
            ret = None

        while ((ret is not None) and (number < last)):
            node:ASTNode = body[number]
            found:tuple[bool, ASTNode|None] = (False, None)

            # What a load gives is not there for the next instruction.
            if ((self._loaded is None) or (
                self._loaded not in _registers_of(node)
            )):
                found = self._statement(node)

            if (not found[0]):
                ret = None
            elif (found[1] is not None):
                ret.append(found[1])

            self._loaded = _loads_into(node)
            number += 1

        return ret

    def _end(self, body:Sequence[ASTNode]) -> int:
        """
        Find where the body's work ends: before `jr ra` and its nop.

        Args:
            body: the statements

        Returns:
            the index of the `jr`, or -1 where it does not end so
        """
        ret:int = -1

        if (
            (len(body) >= 2) and
            (_is(body[-2], "jr", ["ra"])) and
            (_is(body[-1], "sll", ["zero", "zero"]))
        ):
            ret = len(body) - 2

        return ret

    def _statement(self, node:ASTNode) -> tuple[bool, ASTNode|None]:
        """
        Follow one statement.

        Args:
            node: the statement

        Returns:
            whether it was read, and the statement it is where it stores
        """
        ret:tuple[bool, ASTNode|None] = (False, None)

        if (_is(node, "sll", ["zero", "zero"])):
            ret = (True, None)
        elif (isinstance(node, ASTRegisterOperation)):
            ret = (self._operate(node), None)
        elif (isinstance(node, ASTInstruction)):
            if (node.mnemonic == "lui"):
                ret = (self._lui(node), None)
            elif (node.mnemonic in LOADS):
                ret = (self._load(node), None)
            elif (node.mnemonic in STORES):
                ret = self._store(node)

        return ret

    def _lui(self, node:ASTInstruction) -> bool:
        """
        Follow a load of the top half of a register.

        Args:
            node: the instruction

        Returns:
            whether it was read
        """
        ret:bool = (
            (len(node.operands) == 2) and
            (isinstance(node.operands[0], ASTRegister)) and
            (isinstance(node.operands[1], ASTNumber))
        )

        if (ret):
            value:int = (node.operands[1].value << 16) & (2**WORD_BITS - 1)
            self._set(node.operands[0].name, Held(value))

        return ret

    def _set(self, register:str, held:Held) -> None:
        """
        Note what a register holds. `zero` holds zero whatever is put in.

        Args:
            register: its name
            held: what it holds
        """
        if (register != "zero"):
            self._held[register] = held

    def _operate(self, node:ASTRegisterOperation) -> bool:
        """
        Follow an operation of a register.

        Args:
            node: the operation

        Returns:
            whether it was read
        """
        left:Held|None = self._held.get(node.source)
        right:Held|None = self._operand(node.operand)
        ret:bool = False
        made:Held|None = None

        if ((left is not None) and (right is not None)):
            made = self._worked(node.operator, left, right)

        if (made is not None):
            ret = True
            self._set(node.register, made)
        elif (node.register != "zero"):
            # What cannot be worked is not known, and may not be stored.
            self._held.pop(node.register, None)
            ret = True

        return ret

    def _operand(self, operand:ASTNode) -> Held|None:
        """
        Read an operation's second operand.

        Args:
            operand: a number or a register

        Returns:
            what it is, or None where a register holds nothing known
        """
        ret:Held|None = None

        if (isinstance(operand, ASTNumber)):
            ret = Held(operand.value)
        elif (isinstance(operand, ASTRegister)):
            ret = self._held.get(operand.name)

        return ret

    def _worked(
        self,
        operator:str,
        left:Held,
        right:Held,
    ) -> Held|None:
        """
        Work two values with an operator: two numbers are a number, and a
        variable with a number or a variable is one operation.

        Args:
            operator: +, -, &, |, ^, << or >>
            left: the first
            right: the second

        Returns:
            what it is, or None where it is more than one operation, or
            works a narrow variable in a way that is not the same at its own
            width
        """
        ret:Held|None = None

        if ((left.number is not None) and (right.number is not None)):
            ret = Held(_folded(operator, left.number, right.number))
        elif (
            (left.written is not None) and
            (isinstance(left.written, ASTReference)) and
            ((right.number is not None) or (
                isinstance(right.written, ASTReference)
            )) and
            (left.bits == right.bits or right.number is not None) and
            ((operator in CLOSED) or (left.bits == WORD_BITS))
        ):
            second:ASTNode = (
                ASTNumber(_fitted(operator, right.number, left.bits))
                if (right.number is not None)
                else right.written
            )
            ret = Held(
                None,
                ASTBinaryOperation(OPERATORS[operator], left.written, second),
                left.bits,
            )

        return ret

    def _place(self, node:ASTInstruction) -> tuple[str, int]|None:
        """
        Find the variable a load or a store reaches: its second operand is an
        offset from a register that holds a number.

        Args:
            node: the instruction

        Returns:
            the variable's name and bits, or None where it reaches none or
            one of another width
        """
        ret:tuple[str, int]|None = None
        operand:ASTNode|None = (
            node.operands[1] if (len(node.operands) == 2) else None
        )

        if (
            (isinstance(operand, ASTOperand)) and
            (operand.kind == "offset") and
            (len(operand.values) == 2) and
            (isinstance(operand.values[0], ASTNumber)) and
            (isinstance(operand.values[1], ASTRegister))
        ):
            base:Held|None = self._held.get(operand.values[1].name)
            width:int = (LOADS | STORES)[node.mnemonic]

            if ((base is not None) and (base.number is not None)):
                where:int = (base.number + operand.values[0].value)
                name:str|None = self._places.get(where & ADDRESS_MASK)

                if ((name is not None) and (self._widths.get(name) == width)):
                    ret = (name, width)

        return ret

    def _load(self, node:ASTInstruction) -> bool:
        """
        Follow a load of a variable into a register.

        Args:
            node: the instruction

        Returns:
            whether it was read
        """
        place:tuple[str, int]|None = self._place(node)
        ret:bool = (
            (place is not None) and
            (isinstance(node.operands[0], ASTRegister))
        )

        if (ret):
            self._set(
                node.operands[0].name,
                Held(None, ASTReference(place[0]), place[1]),
            )

        return ret

    def _store(self, node:ASTInstruction) -> tuple[bool, ASTNode|None]:
        """
        Follow a store of a register to a variable.

        Args:
            node: the instruction

        Returns:
            whether it was read, and the assignment it is
        """
        place:tuple[str, int]|None = self._place(node)
        held:Held|None = None
        ret:tuple[bool, ASTNode|None] = (False, None)

        if ((place is not None) and (isinstance(node.operands[0], ASTRegister))):
            held = self._held.get(node.operands[0].name)

        if ((held is not None) and (place is not None)):
            value:ASTNode|None = held.written

            if (held.number is not None):
                value = ASTNumber(held.number & (2**place[1] - 1))

            if ((value is not None) and (
                (held.number is not None) or (held.bits == place[1])
            )):
                ret = (True, ASTAssignment(ASTReference(place[0]), value))

        return ret


def _registers_of(node:ASTNode) -> set[str]:
    """
    List the registers a statement names.

    Args:
        node: the statement

    Returns:
        their names
    """
    ret:set[str] = set()

    if (isinstance(node, ASTRegisterOperation)):
        ret.add(node.source)

        if (isinstance(node.operand, ASTRegister)):
            ret.add(node.operand.name)
    elif (isinstance(node, ASTInstruction)):
        for operand in node.operands:
            if (isinstance(operand, ASTRegister)):
                ret.add(operand.name)
            elif (isinstance(operand, ASTOperand)):
                ret.update(
                    value.name for value in operand.values
                    if (isinstance(value, ASTRegister))
                )

    return ret


def _loads_into(node:ASTNode) -> str|None:
    """
    Say which register a statement loads from memory.

    Args:
        node: the statement

    Returns:
        its name, or None where it is no load
    """
    ret:str|None = None

    if (
        (isinstance(node, ASTInstruction)) and
        (node.mnemonic in LOADS) and
        (len(node.operands) > 0) and
        (isinstance(node.operands[0], ASTRegister))
    ):
        ret = node.operands[0].name

    return ret


def _is(node:ASTNode, mnemonic:str, registers:list[str]) -> bool:
    """
    Say whether a statement is an instruction on registers.

    Args:
        node: the statement
        mnemonic: the instruction's name
        registers: the first registers it names

    Returns:
        True when it is that, with those registers first
    """
    ret:bool = (
        (isinstance(node, ASTInstruction)) and
        (node.mnemonic == mnemonic) and
        (len(node.operands) >= len(registers)) and
        (all(
            (isinstance(operand, ASTRegister)) and (operand.name == name)
            for operand, name in zip(node.operands, registers)
        ))
    )

    return ret


def _folded(operator:str, left:int, right:int) -> int:
    """
    Work two numbers as a register does.

    Args:
        operator: +, -, &, |, ^, << or >>
        left: the first
        right: the second

    Returns:
        the number, as 32 bits
    """
    mask:int = 2**WORD_BITS - 1
    found:dict[str, int] = {
        "+": left + right,
        "-": left - right,
        "&": left & right,
        "|": left | right,
        "^": left ^ right,
        "<<": left << right,
        ">>": (left & mask) >> right,
    }

    return found[operator] & mask


def _fitted(operator:str, number:int, bits:int) -> int:
    """
    Fit a number to a variable's width, as storing the result would: all but
    the low bits are lost, but for a shift's amount.

    Args:
        operator: the operator it works with
        number: the number
        bits: the variable's width

    Returns:
        the number a statement of that width means
    """
    ret:int = number

    if (operator not in ("<<", ">>")):
        ret = number & (2**bits - 1)

    return ret
