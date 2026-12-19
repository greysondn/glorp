"""
What the SPC700's instructions are, as the fragments of `glorp.raising` say
them: `mov a, P`, `clrc`, `adc a, Q` and `mov R, a` is `R = P + Q`. The
accumulator is a byte, so a variable has to be eight bits, and `ret` has to
be the last statement.
"""

from collections.abc import Mapping

from glorp import (
    branches,
    raising,
)
from glorp.lexparse.ast import (
    ASTInstruction,
    ASTNode,
    ASTNumber,
    ASTOperand,
    ASTReference,
    ASTRegister,
    ASTRegisterOperation,
    Operator,
    Part,
)
from glorp.raising import Token

SIGNS:dict[str, Operator] = {
    "+": Operator.ADD,
    "-": Operator.SUBTRACT,
    "&": Operator.BIT_AND,
    "|": Operator.BIT_OR,
    "^": Operator.BIT_XOR,
    "<<": Operator.SHIFT_LEFT,
    ">>": Operator.SHIFT_RIGHT,
}
"""
What each operation of the accumulator does, as the decoder writes it.
"""

WORKED:dict[str, tuple[str, Operator]] = {
    "adc": (raising.ADD_CARRY, Operator.ADD),
    "sbc": (raising.SUBTRACT_CARRY, Operator.SUBTRACT),
    "and": (raising.OPERATION, Operator.BIT_AND),
    "or": (raising.OPERATION, Operator.BIT_OR),
    "eor": (raising.OPERATION, Operator.BIT_XOR),
}
"""
What each instruction that works the accumulator with an operand is.
"""

CARRIES:dict[str, str] = {"clrc": raising.CLEAR, "setc": raising.SET}
"""
What each instruction that sets the carry is.
"""

STEPS:dict[str, Operator] = {"inc": Operator.ADD, "dec": Operator.SUBTRACT}
"""
What one `inc` or `dec` does.
"""

PLACES:tuple[str, ...] = ("direct", "absolute")
"""
The kinds of operand that are a variable.
"""

BYTE_BITS:int = 8
"""
Bits in a byte.
"""


class Vocabulary:
    """
    The SPC700's instructions.
    """

    def __init__(
        self,
        widths:Mapping[str, int],
        arrays:Mapping[str, tuple[int, int]]|None=None,
    ) -> None:
        """
        Get ready.

        Args:
            widths: the bits of each variable, by the name that source
                    writes it with
            arrays: for each array, the bits of an element and how many
                    there are, by that name
        """
        self._widths:Mapping[str, int] = widths
        self._arrays:Mapping[str, tuple[int, int]]|None = arrays

    def bits(self) -> int|None:
        """
        Say how many bits the accumulator is.

        Returns:
            the bits: it is a byte
        """
        return BYTE_BITS

    def token(self, node:ASTNode) -> Token|None:
        """
        Say what a statement is.

        Args:
            node: the statement

        Returns:
            its token, or None
        """
        ret:Token|None = None

        if (isinstance(node, ASTRegisterOperation)):
            if ((node.register == "a") and (node.source == "a")):
                ret = Token(
                    raising.OPERATION,
                    SIGNS[node.operator],
                    node.operand,
                )
        elif (isinstance(node, ASTInstruction)):
            ret = self._instruction(node)

        return ret

    def _instruction(self, node:ASTInstruction) -> Token|None:
        """
        Say what an instruction is.

        Args:
            node: the instruction

        Returns:
            its token, or None
        """
        ret:Token|None = None
        operands:list[ASTNode] = node.operands
        works:bool = (
            (len(operands) == 2) and (branches.starts_with_a(operands))
        )

        if (node.mnemonic in CARRIES):
            ret = Token(CARRIES[node.mnemonic])
        elif ((node.mnemonic in WORKED) and works):
            kind, operator = WORKED[node.mnemonic]
            ret = Token(kind, operator, operands[1])
        elif ((node.mnemonic == "mov") and works):
            ret = Token(raising.LOAD, None, operands[1])
        elif (
            (node.mnemonic == "mov") and
            (len(operands) == 2) and
            (isinstance(operands[1], ASTRegister)) and
            (operands[1].name == "a")
        ):
            ret = Token(raising.STORE, None, operands[0])
        elif ((node.mnemonic in STEPS) and (len(operands) == 1)):
            if (branches.starts_with_a(operands)):
                ret = Token(raising.STEP, STEPS[node.mnemonic])
            else:
                ret = Token(
                    raising.STEP_MEMORY,
                    STEPS[node.mnemonic],
                    operands[0],
                )

        return ret

    def is_no_work(self, node:ASTNode, is_last:bool) -> bool:
        """
        Say whether a statement is no work: the return that ends the
        function.

        Args:
            node: the statement
            is_last: whether it is the last of the function

        Returns:
            True when it is
        """
        ret:bool = (
            (is_last) and
            (isinstance(node, ASTInstruction)) and
            (node.mnemonic == "ret")
        )

        return ret

    def variable(self, written:ASTNode|None) -> ASTNode|None:
        """
        Read an operand as a variable of a byte.

        Args:
            written: the operand

        Returns:
            a reference to it, or None
        """
        ret:ASTNode|None = None

        if (
            (isinstance(written, ASTOperand)) and
            (written.kind in PLACES) and
            (len(written.values) == 1) and
            (isinstance(written.values[0], ASTReference)) and
            (written.values[0].part == Part.ALL)
        ):
            ret = raising.variable_of(
                written.values[0],
                BYTE_BITS,
                self._widths,
                self._arrays,
            )

        return ret

    def value(self, written:ASTNode|None) -> ASTNode|None:
        """
        Read an operand as a number, or a variable of a byte.

        Args:
            written: the operand

        Returns:
            the number or a reference, or None
        """
        ret:ASTNode|None = None

        if (isinstance(written, ASTNumber)):
            ret = written
        elif (
            (isinstance(written, ASTOperand)) and
            (written.kind == "imm") and
            (len(written.values) == 1) and
            (isinstance(written.values[0], ASTNumber))
        ):
            ret = written.values[0]
        else:
            ret = self.variable(written)

        return ret
