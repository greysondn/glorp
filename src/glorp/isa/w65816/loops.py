"""
The loops a hand writes to multiply and to divide on the 65816, which has
no instruction for either, read back as the operator.

Both are the shift-and-add and shift-and-take-away of the textbooks, over
named variables, with the number of turns in X. What each leaves behind is
worked out here and written as statements, so that what is raised does as
the instructions did and no more:

    multiply (a turn for each bit of the multiplier)
        lda n / lsr a / sta n / bcc skip       the multiplier's low bit
        lda r / clc / adc m / sta r            added to the product
        skip: lda m / asl a / sta m            the multiplicand moves up
        dex / bne again

    is `r = m * n`, if `r` was made 0 just before, else `r = r + m * n`,
    and the multiplicand and multiplier are shifted away: `m = 0` and
    `n = 0`, as there is a turn for each bit of them.

    divide (a turn for each bit of the dividend), the remainder made 0 first
        lda d / asl a / sta d                  the dividend's top bit out
        lda q / rol a / sta q                  and into the remainder
        bcs take / lda q / cmp v / bcc next    a bit out is more than any v
        take: lda q / sec / sbc v / sta q
        lda d / ora #1 / sta d                 a bit of the quotient
        next: dex / bne again

    is `q = d % v` and then `d = d / v`, for unsigned variables. A divisor of
    0 gives all ones and the dividend, as the compiler's own loop does.

The turns have to be the bits of the variables. A loop that is anything else,
that shares a variable between two parts, or that has another way into or
out of it, is not read, and is left as the instructions.
"""

import copy
from collections.abc import (
    Callable,
    Mapping,
    Sequence,
)
from typing import Any

from glorp import raising
from glorp.isa.w65816.raising import immediate_of
from glorp.lexparse.ast import (
    ASTAssignment,
    ASTBinaryOperation,
    ASTBranch,
    ASTCompareBranch,
    ASTInstruction,
    ASTLabel,
    ASTNode,
    ASTNumber,
    ASTReference,
    ASTRegister,
    Operator,
)
from glorp.raising import Token

Raised = tuple[list[ASTNode], int]
"""
What a loop is: statements, and how many of the machine's they were.
"""

Step = tuple[Callable[..., int|None], tuple[Any, ...]]
"""
One thing a loop is made of: how to read it at a place, and what it is told.
"""

COMPARE_LESS:str = "<"
"""
How a compare and branch on the carry clear reads.
"""


class Loops:
    """
    Reads the multiply and divide loops of one function.
    """

    def __init__(
        self,
        words:Any,
        body:Sequence[ASTNode],
        jumps:Mapping[str, list[int]],
        labels:Mapping[str, int],
        unsigned:frozenset[str]|None,
    ) -> None:
        """
        Get ready.

        Args:
            words: the processor's instructions
            body: the function's statements
            jumps: where each label is jumped to from
            labels: where each label is
            unsigned: the variables that are known to have no sign, or None
                      where none is known
        """
        self._words:Any = words
        self._body:Sequence[ASTNode] = body
        self._jumps:Mapping[str, list[int]] = jumps
        self._labels:Mapping[str, int] = labels
        self._unsigned:frozenset[str] = unsigned or frozenset()
        self._end:int = len(body)

    def shape(self, at:int, end:int) -> Raised|None:
        """
        Read a loop that starts at a place.

        Args:
            at: where
            end: one past the last statement of the block

        Returns:
            what it is, or None where none starts there
        """
        self._end = end
        ret:Raised|None = self._multiplied(at)

        if (ret is None):
            ret = self._divided(at)

        return ret

    def _multiplied(self, at:int) -> Raised|None:
        """
        Read a multiplication, with the product made 0 before it or not.

        Args:
            at: where

        Returns:
            what it is, or None
        """
        ret:Raised|None = None
        zeroed:dict[str, Any]|None = self._match(at, [
            (self._load_number, (0,)),
            (self._store, ("r",)),
        ])
        start:int = at

        if (zeroed is not None):
            start = zeroed["at"]

        found:dict[str, Any]|None = self._match(start, [
            (self._count, ()),
            (self._mark, ("again",)),
            (self._load, ("n",)),
            (self._operate, (Operator.SHIFT_RIGHT, 1)),
            (self._store, ("n",)),
            (self._branch, ("not flags.carry", "skip")),
            (self._load, ("r",)),
            (self._operate, (Operator.ADD, "m")),
            (self._store, ("r",)),
            (self._mark, ("skip",)),
            (self._load, ("m",)),
            (self._operate, (Operator.SHIFT_LEFT, 1)),
            (self._store, ("m",)),
            (self._instruction, ("dex",)),
            (self._branch, ("not flags.zero", "again")),
        ])

        if ((found is not None) and (not self._is_loop(found, (
            "again", "skip",
        ), ("r", "m", "n")))):
            found = None

        if ((found is not None) and (zeroed is not None) and (
            not _same(zeroed["r"], found["r"])
        )):
            found = None

        if (found is not None):
            statements:list[ASTNode] = [_assign(
                found["r"],
                _times(found["m"], found["n"])
                if (zeroed is not None)
                else _plus(found["r"], _times(found["m"], found["n"])),
            )]

            statements.append(_assign(found["m"], ASTNumber(0)))
            statements.append(_assign(found["n"], ASTNumber(0)))
            ret = (statements, found["at"] - at)

        return ret

    def _divided(self, at:int) -> Raised|None:
        """
        Read a division, with the remainder made 0 before it.

        Args:
            at: where

        Returns:
            what it is, or None
        """
        ret:Raised|None = None
        found:dict[str, Any]|None = self._match(at, [
            (self._load_number, (0,)),
            (self._store, ("q",)),
            (self._count, ()),
            (self._mark, ("again",)),
            (self._load, ("d",)),
            (self._operate, (Operator.SHIFT_LEFT, 1)),
            (self._store, ("d",)),
            (self._load, ("q",)),
            (self._rotate, ()),
            (self._store, ("q",)),
            (self._branch, ("flags.carry", "take")),
            (self._load, ("q",)),
            (self._compare, ("v", COMPARE_LESS, "next")),
            (self._mark, ("take",)),
            (self._load, ("q",)),
            (self._operate, (Operator.SUBTRACT, "v")),
            (self._store, ("q",)),
            (self._load, ("d",)),
            (self._operate, (Operator.BIT_OR, 1)),
            (self._store, ("d",)),
            (self._mark, ("next",)),
            (self._instruction, ("dex",)),
            (self._branch, ("not flags.zero", "again")),
        ])

        if ((found is not None) and (self._is_loop(found, (
            "again", "take", "next",
        ), ("q", "d", "v"))) and (all(
            (found[key].name in self._unsigned) for key in ("q", "d", "v")
        ))):
            ret = ([
                _assign(found["q"], _quotient(
                    Operator.MODULO, found["d"], found["v"],
                )),
                _assign(found["d"], _quotient(
                    Operator.DIVIDE, found["d"], found["v"],
                )),
            ], found["at"] - at)

        return ret

    def _match(
        self,
        at:int,
        steps:list[Step],
    ) -> dict[str, Any]|None:
        """
        Read steps one after another.

        Args:
            at: where the first is
            steps: each, as how to read it and what it is told

        Returns:
            what was found, by the keys the steps give, and where it ends as
            "at"; or None where a step is not there
        """
        found:dict[str, Any] = {}
        place:int|None = at

        for step, told in steps:
            if (place is not None):
                place = step(place, found, *told)

        ret:dict[str, Any]|None = None

        if (place is not None):
            found["at"] = place
            ret = found

        return ret

    def _is_loop(
        self,
        found:dict[str, Any],
        labels:tuple[str, ...],
        variables:tuple[str, ...],
    ) -> bool:
        """
        Say whether what was read is a loop of its own: each label is jumped
        to once, by the jump that was read, the variables are all different,
        the count is as many as they have bits, and it is all in the block.

        Args:
            found: what was read
            labels: the labels of it
            variables: the keys of its variables

        Returns:
            True when it is
        """
        names:list[str] = [
            found[key].name for key in variables
            if (isinstance(found[key], ASTReference))
        ]
        ret:bool = (
            (found["at"] <= self._end) and
            (len(names) == len(variables) == len(set(names))) and
            (found["count"] == self._words.bits())
        )

        for key in labels:
            ret = (ret) and (
                self._jumps.get(found[key]) == [found[key + "@"]]
            )

        return ret

    def _token(self, at:int, kind:str) -> Token|None:
        """
        Read the statement at a place as a token of a kind.

        Args:
            at: where
            kind: the kind it has to be

        Returns:
            the token, or None where it is not
        """
        ret:Token|None = None

        if (at < self._end):
            found:Token|None = self._words.token(self._body[at])

            if ((found is not None) and (found.kind == kind)):
                ret = found

        return ret

    def _variable(
        self,
        at:int,
        found:dict[str, Any],
        key:str,
        kind:str,
    ) -> int|None:
        """
        Read a statement that names a variable, which is the one this key
        already is if it is.

        Args:
            at: where
            found: what has been found
            key: what to call the variable
            kind: the kind of statement

        Returns:
            where the next is, or None
        """
        ret:int|None = None
        token:Token|None = self._token(at, kind)
        variable:ASTNode|None = None

        if (token is not None):
            variable = self._words.variable(token.written)

        if (variable is not None):
            if (key not in found):
                found[key] = variable
                ret = at + 1
            elif (_same(found[key], variable)):
                ret = at + 1

        return ret

    def _load(self, at:int, found:dict[str, Any], key:str) -> int|None:
        """
        Read a load of a variable.
        """
        return self._variable(at, found, key, raising.LOAD)

    def _store(self, at:int, found:dict[str, Any], key:str) -> int|None:
        """
        Read a store to a variable.
        """
        return self._variable(at, found, key, raising.STORE)

    def _load_number(
        self,
        at:int,
        found:dict[str, Any],
        number:int,
    ) -> int|None:
        """
        Read a load of a number.
        """
        ret:int|None = None
        token:Token|None = self._token(at, raising.LOAD)

        if (token is not None):
            value:ASTNode|None = self._words.value(token.written)

            if ((isinstance(value, ASTNumber)) and (value.value == number)):
                ret = at + 1

        return ret

    def _operate(
        self,
        at:int,
        found:dict[str, Any],
        operator:Operator,
        by:int|str,
    ) -> int|None:
        """
        Read a step of the accumulator that does an operation with a number
        or a variable.

        Args:
            at: where
            found: what has been found
            operator: what it does
            by: the number it is done with, or the key of the variable
        """
        ret:int|None = None
        token:Token|None = self._token(at, raising.OPERATION)

        if ((token is not None) and (token.operator == operator)):
            if (isinstance(by, int)):
                value:ASTNode|None = self._words.value(token.written)

                if ((isinstance(value, ASTNumber)) and (value.value == by)):
                    ret = at + 1
            else:
                ret = self._variable(at, found, by, raising.OPERATION)

        return ret

    def _count(self, at:int, found:dict[str, Any]) -> int|None:
        """
        Read a load of X with the number of turns.
        """
        ret:int|None = None
        node:ASTNode|None = self._body[at] if (at < self._end) else None

        if ((isinstance(node, ASTInstruction)) and (node.mnemonic == "ldx")):
            count:int|None = immediate_of(
                node.operands[0] if node.operands else None,
            )

            if (count is not None):
                found["count"] = count
                ret = at + 1

        return ret

    def _instruction(
        self,
        at:int,
        found:dict[str, Any],
        mnemonic:str,
    ) -> int|None:
        """
        Read an instruction of no operand.
        """
        ret:int|None = None
        node:ASTNode|None = self._body[at] if (at < self._end) else None

        if ((isinstance(node, ASTInstruction)) and (
            (node.mnemonic == mnemonic) and (len(node.operands) == 0)
        )):
            ret = at + 1

        return ret

    def _rotate(self, at:int, found:dict[str, Any]) -> int|None:
        """
        Read a rotate of A to the left through the carry.
        """
        ret:int|None = None
        node:ASTNode|None = self._body[at] if (at < self._end) else None

        if ((isinstance(node, ASTInstruction)) and (
            (node.mnemonic == "rol") and (len(node.operands) == 1) and
            (isinstance(node.operands[0], ASTRegister)) and
            (node.operands[0].name == "a")
        )):
            ret = at + 1

        return ret

    def _mark(self, at:int, found:dict[str, Any], key:str) -> int|None:
        """
        Read a label, which a jump to it has already been read for or is to
        be.
        """
        ret:int|None = None
        node:ASTNode|None = self._body[at] if (at < self._end) else None

        if (isinstance(node, ASTLabel)):
            if (key not in found):
                found[key] = node.name
                ret = at + 1
            elif (found[key] == node.name):
                ret = at + 1

        return ret

    def _branch(
        self,
        at:int,
        found:dict[str, Any],
        condition:str,
        key:str,
    ) -> int|None:
        """
        Read a branch on a flag to a label.

        Args:
            at: where
            found: what has been found
            condition: what it tests
            key: what to call its label
        """
        ret:int|None = None
        node:ASTNode|None = self._body[at] if (at < self._end) else None

        if ((isinstance(node, ASTBranch)) and (node.condition == condition)):
            ret = self._goes_to(at, found, key, node)

        return ret

    def _compare(
        self,
        at:int,
        found:dict[str, Any],
        key:str,
        operator:str,
        label:str,
    ) -> int|None:
        """
        Read a compare of A with a variable and a branch on it.

        Args:
            at: where
            found: what has been found
            key: what to call the variable
            operator: the comparison, as the decoder writes it
            label: what to call the label it goes to
        """
        ret:int|None = None
        node:ASTNode|None = self._body[at] if (at < self._end) else None

        if ((isinstance(node, ASTCompareBranch)) and (
            (node.register == "a") and (node.operator == operator)
        )):
            variable:ASTNode|None = self._words.variable(node.operand)

            if ((variable is not None) and (
                (key not in found) or (_same(found[key], variable))
            )):
                found[key] = variable
                ret = self._goes_to(at, found, label, node)

        return ret

    def _goes_to(
        self,
        at:int,
        found:dict[str, Any],
        key:str,
        node:ASTNode,
    ) -> int|None:
        """
        Note where a jump is and the label it goes to, which is the one this
        key is where it is already.

        Args:
            at: where the jump is
            found: what has been found
            key: what to call the label
            node: the jump

        Returns:
            where the next is, or None where it goes to another label
        """
        ret:int|None = None
        name:str = node.target.name

        if (key not in found):
            found[key] = name
            found[key + "@"] = at
            ret = at + 1
        elif (found[key] == name):
            found[key + "@"] = at
            ret = at + 1

        return ret


def _same(left:ASTNode, right:ASTNode) -> bool:
    """
    Say whether two nodes name the same variable.

    Args:
        left: one
        right: the other

    Returns:
        whether they do
    """
    ret:bool = (
        (isinstance(left, ASTReference)) and
        (isinstance(right, ASTReference)) and
        (left.name == right.name) and
        (left.addend == right.addend)
    )

    return ret


def _assign(target:ASTNode, value:ASTNode) -> ASTAssignment:
    """
    Write an assignment, of copies, as a node has one place.

    Args:
        target: what is written to
        value: what it is given

    Returns:
        the statement
    """
    ret:ASTAssignment = ASTAssignment(
        copy.deepcopy(target),
        copy.deepcopy(value),
    )

    return ret


def _times(left:ASTNode, right:ASTNode) -> ASTNode:
    """
    Write a product.

    Args:
        left: the multiplicand
        right: the multiplier

    Returns:
        the product
    """
    return ASTBinaryOperation(Operator.MULTIPLY, left, right)


def _plus(left:ASTNode, right:ASTNode) -> ASTNode:
    """
    Write a sum.

    Args:
        left: one
        right: the other

    Returns:
        the sum
    """
    return ASTBinaryOperation(Operator.ADD, left, right)


def _quotient(operator:Operator, left:ASTNode, right:ASTNode) -> ASTNode:
    """
    Write a quotient or a remainder.

    Args:
        operator: which
        left: the dividend
        right: the divisor

    Returns:
        it
    """
    return ASTBinaryOperation(operator, left, right)
