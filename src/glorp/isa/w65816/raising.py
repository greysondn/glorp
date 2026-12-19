"""
What the 65816's instructions are, as the fragments of `glorp.raising` say
them: `lda`, `clc`, `adc #1` and `sta` of the same variable is `x = x + 1`.
The 6502 is this with one width, and has its own vocabulary on this.

A fragment has to be of named variables as wide as the accumulator is where
it is, which `sep` and `rep` of the function say, and those are left out, as
the compiler sets its own. `rts` or `rtl` has to be the last statement.
"""

from collections.abc import Mapping

from glorp import raising
from glorp.isa.w65816 import state as states
from glorp.isa.w65816.definitions import IMMEDIATE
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
What each operation of the accumulator does, as the decoder writes it once
it has read the carry and the instruction as one statement.
"""

BY_MNEMONIC:dict[str, tuple[str, Operator|None]] = {
    "lda": (raising.LOAD, None),
    "sta": (raising.STORE, None),
    "clc": (raising.CLEAR, None),
    "sec": (raising.SET, None),
    "adc": (raising.ADD_CARRY, Operator.ADD),
    "sbc": (raising.SUBTRACT_CARRY, Operator.SUBTRACT),
    "and": (raising.OPERATION, Operator.BIT_AND),
    "ora": (raising.OPERATION, Operator.BIT_OR),
    "eor": (raising.OPERATION, Operator.BIT_XOR),
    "pha": (raising.PUSH, None),
    "pla": (raising.PULL, None),
}
"""
What each instruction that works through the accumulator is.
"""

WITH_NO_OPERAND:tuple[str, ...] = ("clc", "sec", "pha", "pla")
"""
The instructions of those that are written with nothing to work on.
"""

STEPS:dict[str, Operator] = {"inc": Operator.ADD, "dec": Operator.SUBTRACT}
"""
What one `inc` or `dec` does.
"""

PLACES:tuple[str, ...] = ("absolute", "long", "direct")
"""
The kinds of operand that are a variable.
"""

WIDTH_BITS:int = states.M_BIT | states.X_BIT
"""
The status bits that a `sep` or `rep` of a raised function may touch.
"""

BYTE_BITS:int = 8
"""
Bits in a byte.
"""


class IndexVocabulary:
    """
    The accumulator instructions the 65816 and the 6502 share, with a
    byte for a width.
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
        Say how many bits the accumulator is, where it is.

        Returns:
            the bits, or None where they are not known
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
        written:ASTNode|None = None

        if (len(node.operands) == 1):
            written = node.operands[0]

        if ((node.mnemonic in BY_MNEMONIC) and (
            (node.mnemonic in WITH_NO_OPERAND) or (written is not None)
        )):
            kind, operator = BY_MNEMONIC[node.mnemonic]
            ret = Token(kind, operator, written)
        elif ((node.mnemonic in STEPS) and (written is not None)):
            if (isinstance(written, ASTRegister)):
                ret = Token(raising.STEP, STEPS[node.mnemonic])
            else:
                ret = Token(
                    raising.STEP_MEMORY,
                    STEPS[node.mnemonic],
                    written,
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
            (node.mnemonic in ("rts", "rtl"))
        )

        return ret

    def variable(self, written:ASTNode|None) -> ASTNode|None:
        """
        Read an operand as a variable as wide as the accumulator.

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
                self.bits(),
                self._widths,
                self._arrays,
            )

        return ret

    def value(self, written:ASTNode|None) -> ASTNode|None:
        """
        Read an operand as a number, or a variable as wide as the
        accumulator.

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
            (written.kind == IMMEDIATE) and
            (len(written.values) == 1) and
            (isinstance(written.values[0], ASTNumber))
        ):
            ret = written.values[0]
        else:
            ret = self.variable(written)

        return ret


class Vocabulary(IndexVocabulary):
    """
    The 65816's instructions, whose accumulator is a byte or a word as `m`
    says.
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
        super().__init__(widths, arrays)
        self._m:int|None = None

    def bits(self) -> int|None:
        """
        Say how many bits the accumulator is, where it is.

        Returns:
            the bits, or None where `m` is not known
        """
        ret:int|None = None

        if (self._m is not None):
            ret = BYTE_BITS * (2 - self._m)

        return ret

    def width_state(self) -> int|None:
        """
        Say what width is noted, which a block must not change.

        Returns:
            the m flag as last set, or None when it is not known
        """
        return self._m

    def is_no_work(self, node:ASTNode, is_last:bool) -> bool:
        """
        Say whether a statement is no work: a `sep` or `rep` of the widths,
        which is noted, or the return that ends the function.

        Args:
            node: the statement
            is_last: whether it is the last of the function

        Returns:
            True when it is
        """
        ret:bool = super().is_no_work(node, is_last)

        if (isinstance(node, ASTInstruction) and (
            node.mnemonic in ("sep", "rep")
        )):
            mask:int|None = immediate_of(
                node.operands[0] if node.operands else None,
            )
            ret = ((mask is not None) and ((mask & ~WIDTH_BITS) == 0))

            if (ret and (mask & states.M_BIT)):
                self._m = 1 if (node.mnemonic == "sep") else 0

        return ret


def immediate_of(operand:ASTNode|None) -> int|None:
    """
    Read an immediate operand as its number.

    Args:
        operand: the operand

    Returns:
        the number, or None where it is no immediate of one number
    """
    ret:int|None = None

    if (
        (isinstance(operand, ASTOperand)) and
        (operand.kind == IMMEDIATE) and
        (len(operand.values) == 1) and
        (isinstance(operand.values[0], ASTNumber))
    ):
        ret = operand.values[0].value

    return ret
