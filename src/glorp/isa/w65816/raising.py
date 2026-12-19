"""
Raising a decoded 65816 function to portable code: the fragments the
processor does a sum or a copy of variables with, written as the statement
they are. `lda a`, `clc`, `adc #1`, `sta a` is `a = a + 1`.

It is not a reading of the bytes back: the compiler makes the smallest form
of a statement, and this is a hand's, so lowering what is raised does not
give the same bytes. It is the same meaning, and a function is raised only
when all of it is in the fragments below, as assembly is not to be mixed
into a portable body. A fragment has to be of named variables as wide as the
accumulator is where it is, which `sep` and `rep` of the function say.

The fragments are:

- `lda P`, `clc` or `sec` (before or after it), `adc` or `sbc Q`, `sta R`:
  `R = P + Q`, `R = P - Q`;
- `lda P`, `and`, `ora` or `eor Q`, `sta R`: `R = P & Q`, `|` and `^`;
- `lda P`, `inc a` or `dec a` once or more, `sta R`: `R = P + 3`;
- `inc P` and `dec P`: `P = P + 1`, `P = P - 1`;
- `lda P` or `lda #n`, then `sta R`: `R = P`, `R = n`;
- `sep` and `rep` of the accumulator and index widths, which say what a
  fragment is the width of and are left out, as the compiler sets its own;
- `rts` or `rtl` at the end, which is the end of the function.

Anything else, a label, a branch or a call, is not one, and the function is
left as it is.
"""

from collections.abc import (
    Mapping,
    Sequence,
)

from glorp.isa.w65816 import state as states
from glorp.isa.w65816.definitions import IMMEDIATE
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
    Part,
)

OPERATORS:dict[str, Operator] = {
    "adc": Operator.ADD,
    "sbc": Operator.SUBTRACT,
    "and": Operator.BIT_AND,
    "ora": Operator.BIT_OR,
    "eor": Operator.BIT_XOR,
}
"""
What each instruction that works A with an operand does.
"""

SIGNS:dict[str, Operator] = {
    "+": Operator.ADD,
    "-": Operator.SUBTRACT,
    "&": Operator.BIT_AND,
    "|": Operator.BIT_OR,
    "^": Operator.BIT_XOR,
}
"""
What each operation of the accumulator does, as the decoder writes it once
it has read the carry and the instruction as one statement.
"""

SUM_SHAPES:tuple[tuple[str, ...], ...] = (
    ("clc", "lda", "adc", "sta"),
    ("lda", "clc", "adc", "sta"),
    ("sec", "lda", "sbc", "sta"),
    ("lda", "sec", "sbc", "sta"),
    ("lda", "and", "sta"),
    ("lda", "ora", "sta"),
    ("lda", "eor", "sta"),
    ("lda", "+", "sta"),
    ("lda", "-", "sta"),
    ("lda", "&", "sta"),
    ("lda", "|", "sta"),
    ("lda", "^", "sta"),
)
"""
The statements of a sum of two things, in each order they are written. A
sign is the decoder's one statement for the carry and the instruction.
"""

WIDTH_BITS:int = states.M_BIT | states.X_BIT
"""
The status bits that a `sep` or `rep` of a raised function may touch.
"""

STEPS:dict[str, Operator] = {"inc": Operator.ADD, "dec": Operator.SUBTRACT}
"""
What one `inc` or `dec` does.
"""

PLACES:tuple[str, ...] = ("absolute", "long")
"""
The kinds of operand that are a variable.
"""

LONGEST:int = 8
"""
The most statements a fragment is: a load, up to six steps and a store.
"""

BYTE_BITS:int = 8
"""
Bits in a byte.
"""

Raised = tuple[ASTNode, int]
"""
A statement, and how many instructions it is.
"""


class Raiser:
    """
    Raises one function, once.
    """

    def __init__(self, widths:Mapping[str, int]) -> None:
        """
        Get ready.

        Args:
            widths: the bits of each variable, by the name that source
                    writes it with
        """
        self._widths:Mapping[str, int] = widths
        self._m:int|None = None

    def raised(self, body:Sequence[ASTNode]) -> list[ASTNode]|None:
        """
        Raise a body.

        Args:
            body: the statements

        Returns:
            the statements they are, or None where any is not in a fragment
        """
        ret:list[ASTNode]|None = []
        number:int = 0

        while ((ret is not None) and (number < len(body))):
            found:Raised|None = self._next(body, number)

            if (found is None):
                ret = None
            else:
                if (found[0] is not None):
                    ret.append(found[0])

                number += found[1]

        return ret

    def _next(self, body:Sequence[ASTNode], number:int) -> Raised|None:
        """
        Read what is at a place: a width, the end, or a fragment.

        Args:
            body: the statements
            number: where

        Returns:
            what it is and how many statements, with None for a width or
            the end, which is no statement; or None where it is no fragment
        """
        node:ASTNode = body[number]
        ret:Raised|None = None

        if (not isinstance(node, ASTInstruction)):
            pass
        elif (node.mnemonic in ("sep", "rep")):
            if (self._take_width(node)):
                ret = (None, 1)
        elif (node.mnemonic in ("rts", "rtl")):
            # Only the end of the function is a return.
            if (number == len(body) - 1):
                ret = (None, 1)
        elif (self._m is not None):
            window:Sequence[ASTNode] = body[number:number + LONGEST]

            for matcher in (self._summed, self._stepped, self._copied):
                if (ret is None):
                    ret = matcher(window)

        return ret

    def _take_width(self, node:ASTInstruction) -> bool:
        """
        Take what a sep or rep says of the widths.

        Args:
            node: the instruction

        Returns:
            whether it says only the widths
        """
        mask:int|None = _immediate(node.operands[0] if node.operands else None)
        ret:bool = ((mask is not None) and ((mask & ~WIDTH_BITS) == 0))

        if (ret and (mask & states.M_BIT)):
            self._m = 1 if (node.mnemonic == "sep") else 0

        return ret

    def _summed(self, window:Sequence[ASTNode]) -> Raised|None:
        """
        Read a sum of two things stored in a third.

        Args:
            window: the next statements

        Returns:
            the statement, or None
        """
        ret:Raised|None = None
        words:tuple[str, ...] = tuple(_mnemonics(window))

        for shape in SUM_SHAPES:
            if (ret is None and words[:len(shape)] == shape):
                held:Sequence[ASTNode] = window[:len(shape)]
                work:ASTNode = held[
                    [(word in OPERATORS or word in SIGNS) for word in shape]
                    .index(True)
                ]
                left:ASTNode|None = self._operand(
                    held[shape.index("lda")],
                    False,
                )
                right:ASTNode|None = self._operand(work, True)
                into:ASTNode|None = self._operand(
                    held[shape.index("sta")],
                    False,
                )

                if (None not in (left, right, into)):
                    ret = (
                        _assign(into, _operator_of(work), left, right),
                        len(shape),
                    )

        return ret

    def _stepped(self, window:Sequence[ASTNode]) -> Raised|None:
        """
        Read `lda`, some `inc a` or `dec a`, and `sta`; or an `inc` or a
        `dec` of memory.

        Args:
            window: the next statements

        Returns:
            the statement, or None
        """
        ret:Raised|None = None
        words:list[str] = _mnemonics(window)

        if ((len(words) > 0) and (words[0] in STEPS)):
            place:ASTNode|None = self._operand(window[0], False)

            if (place is not None):
                ret = (_assign(place, STEPS[words[0]], place, ASTNumber(1)), 1)
        elif ((len(words) > 2) and (words[0] == "lda")):
            ret = self._stepped_a(window, words)

        return ret

    def _stepped_a(
        self,
        window:Sequence[ASTNode],
        words:list[str],
    ) -> Raised|None:
        """
        Read `lda`, steps of A, and `sta`.

        Args:
            window: the next statements
            words: their mnemonics

        Returns:
            the statement, or None
        """
        ret:Raised|None = None
        count:int = 1

        while ((count < len(words)) and (words[count] == words[1])):
            count += 1

        if (
            (words[1] in STEPS) and
            (count < len(words)) and
            (words[count] == "sta") and
            (all(_is_accumulator(node) for node in window[1:count]))
        ):
            left:ASTNode|None = self._operand(window[0], False)
            into:ASTNode|None = self._operand(window[count], False)

            if ((left is not None) and (into is not None)):
                ret = (
                    _assign(
                        into,
                        STEPS[words[1]],
                        left,
                        ASTNumber(count - 1),
                    ),
                    count + 1,
                )

        return ret

    def _copied(self, window:Sequence[ASTNode]) -> Raised|None:
        """
        Read `lda` of a variable or a number, and `sta`.

        Args:
            window: the next statements

        Returns:
            the statement, or None
        """
        ret:Raised|None = None
        words:list[str] = _mnemonics(window)

        if (words[:2] == ["lda", "sta"]):
            value:ASTNode|None = self._operand(window[0], True)
            into:ASTNode|None = self._operand(window[1], False)

            if ((value is not None) and (into is not None)):
                ret = (ASTAssignment(into, value), 2)

        return ret

    def _operand(self, node:ASTNode, is_value:bool) -> ASTNode|None:
        """
        Read the operand of an instruction as what portable code writes: a
        variable as wide as A, or where a value is wanted a number.

        Args:
            node: the instruction
            is_value: whether a number may be there

        Returns:
            a reference or a number, or None
        """
        ret:ASTNode|None = None
        written:ASTNode|None = None

        if (isinstance(node, ASTInstruction) and len(node.operands) == 1):
            written = node.operands[0]
        elif (isinstance(node, ASTRegisterOperation)):
            written = node.operand

        if (isinstance(written, ASTNumber)):
            written = ASTOperand(IMMEDIATE, [written])

        number:int|None = _immediate(written)

        if (is_value and number is not None):
            ret = ASTNumber(number)
        elif (
            (isinstance(written, ASTOperand)) and
            (written.kind in PLACES) and
            (len(written.values) == 1) and
            (isinstance(written.values[0], ASTReference)) and
            (written.values[0].addend == 0) and
            (written.values[0].part == Part.ALL) and
            (self._is_wide_as_a(written.values[0].name))
        ):
            ret = ASTReference(written.values[0].name)

        return ret

    def _is_wide_as_a(self, name:str) -> bool:
        """
        Say whether a variable is as many bits as A is.

        Args:
            name: the variable

        Returns:
            True when it is
        """
        wanted:int = BYTE_BITS * (2 - (self._m or 0))
        ret:bool = (self._widths.get(name) == wanted)

        return ret


def _assign(
    into:ASTNode,
    operator:Operator,
    left:ASTNode,
    right:ASTNode,
) -> ASTAssignment:
    """
    Write `into = left operator right`.

    Args:
        into: the variable
        operator: what is done
        left: the first
        right: the second

    Returns:
        the assignment
    """
    ret:ASTAssignment = ASTAssignment(
        into,
        ASTBinaryOperation(operator, left, right),
    )

    return ret


def _operator_of(node:ASTNode) -> Operator:
    """
    Say what an operation of the accumulator does.

    Args:
        node: an instruction or the decoder's statement for one

    Returns:
        the operator
    """
    ret:Operator = SIGNS.get(
        getattr(node, "operator", ""),
        OPERATORS.get(getattr(node, "mnemonic", ""), Operator.ADD),
    )

    return ret


def _mnemonics(window:Sequence[ASTNode]) -> list[str]:
    """
    List the mnemonics of the instructions that start some statements.

    Args:
        window: the statements

    Returns:
        the mnemonics, up to the first that is no instruction
    """
    ret:list[str] = []

    for node in window:
        if (isinstance(node, ASTRegisterOperation)):
            ret.append(node.operator)
        elif (isinstance(node, ASTInstruction)):
            ret.append(node.mnemonic)
        else:
            break

    return ret


def _is_accumulator(node:ASTNode) -> bool:
    """
    Say whether an instruction works on A itself.

    Args:
        node: the statement

    Returns:
        True when its one operand is A
    """
    ret:bool = (
        (isinstance(node, ASTInstruction)) and
        (len(node.operands) == 1) and
        (isinstance(node.operands[0], ASTRegister)) and
        (node.operands[0].name == "a")
    )

    return ret


def _immediate(operand:ASTNode|None) -> int|None:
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
