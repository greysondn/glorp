"""
Raising a decoded function to portable code: the fragments a processor does
a sum or a copy of variables with, written as the statement they are. Load
a variable, clear the carry, add a number and store it is `x = x + 1`.

It is not a reading of the bytes back: the compiler makes the smallest form
of a statement, and the fragment is a hand's, so lowering what is raised does
not give the same bytes. It is the same meaning, and a function is raised
only when all of it is in the fragments, as assembly is not to be mixed into
a portable body.

The fragments are the same on each processor that works through an
accumulator, said in tokens, and each processor says what its instructions
are in them (`Vocabulary`):

- a load, the carry cleared or set (before or after it), the add or subtract
  that carries, and a store: `R = P + Q`, `R = P - Q`;
- a load, an operation that has no carry, and a store: `R = P & Q`, `|`, `^`,
  and a shift by one, `R = P << 1`;
- a load, one or more steps of the accumulator, and a store: `R = P + 3`;
- a step of memory: `P = P + 1`, `P = P - 1`;
- a load and a store: `R = P`, and of a number, `R = n`;
- what a processor says is no work, such as setting a width, which the
  compiler does for itself, and the return that ends the function.

Anything else, a label, a branch or a call, is not one, and the function is
left as it is.
"""

from collections.abc import Sequence
from typing import (
    NamedTuple,
    Protocol,
)

from glorp.lexparse.ast import (
    ASTAssignment,
    ASTBinaryOperation,
    ASTNode,
    ASTNumber,
    Operator,
)

LOAD:str = "load"
"""
Reads a variable or a number into the accumulator.
"""

STORE:str = "store"
"""
Writes the accumulator to a variable.
"""

OPERATION:str = "operation"
"""
Works the accumulator with something, where nothing else has to be done
first: an operation with no carry, or one that the decoder has joined to the
carry it needed.
"""

CLEAR:str = "clear"
"""
Clears the carry.
"""

SET:str = "set"
"""
Sets the carry.
"""

ADD_CARRY:str = "add with carry"
"""
Adds with the carry in.
"""

SUBTRACT_CARRY:str = "subtract with carry"
"""
Subtracts with the carry in.
"""

STEP:str = "step"
"""
Adds one to or takes one from the accumulator.
"""

STEP_MEMORY:str = "step memory"
"""
Adds one to or takes one from memory.
"""

LONGEST:int = 8
"""
The most statements a fragment is: a load, up to six steps and a store.
"""


class Token(NamedTuple):
    """
    What one statement is, as far as the fragments go.

    Attributes:
        kind: which of the kinds above
        operator: what a step, operation or carrying instruction does
        written: the operand of a load, store, operation or step of memory
    """

    kind:str
    operator:Operator|None=None
    written:ASTNode|None=None


class Vocabulary(Protocol):
    """
    What one processor says its instructions are.
    """

    def token(self, node:ASTNode) -> Token|None:
        """
        Say what a statement is.

        Args:
            node: the statement

        Returns:
            its token, or None where it is none of them
        """
        ...

    def is_no_work(self, node:ASTNode, is_last:bool) -> bool:
        """
        Say whether a statement is no work: a width that is set, which what
        is raised will set for itself, or the return that ends the function.
        It may note what it says, such as the width, for what follows.

        Args:
            node: the statement
            is_last: whether it is the last of the function

        Returns:
            True when it is
        """
        ...

    def variable(self, written:ASTNode) -> ASTNode|None:
        """
        Read an operand as a variable of the right width.

        Args:
            written: the operand

        Returns:
            a reference to it, or None where it is not one, or is the wrong
            width or one that is not known
        """
        ...

    def value(self, written:ASTNode) -> ASTNode|None:
        """
        Read an operand as something that is worked with: a variable of the
        right width, or a number.

        Args:
            written: the operand

        Returns:
            the reference or number, or None
        """
        ...


Raised = tuple[ASTNode|None, int]
"""
A statement, or None for what is no work, and how many statements it was.
"""

CARRYING:tuple[tuple[tuple[str, ...], Operator], ...] = (
    ((CLEAR, LOAD, ADD_CARRY, STORE), Operator.ADD),
    ((LOAD, CLEAR, ADD_CARRY, STORE), Operator.ADD),
    ((SET, LOAD, SUBTRACT_CARRY, STORE), Operator.SUBTRACT),
    ((LOAD, SET, SUBTRACT_CARRY, STORE), Operator.SUBTRACT),
)
"""
The shapes of a sum that carries, in each order it is written, and what it
does. The add needs the carry clear and the subtract needs it set.
"""


class Raiser:
    """
    Raises one function, once.
    """

    def __init__(self, vocabulary:Vocabulary) -> None:
        """
        Get ready.

        Args:
            vocabulary: what the processor's instructions are
        """
        self._words:Vocabulary = vocabulary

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
        Read what is at a place.

        Args:
            body: the statements
            number: where

        Returns:
            what it is and how many statements, or None where it is no
            fragment
        """
        ret:Raised|None = None
        node:ASTNode = body[number]

        if (self._words.is_no_work(node, number == len(body) - 1)):
            ret = (None, 1)
        else:
            tokens:list[Token] = []

            for each in body[number:number + LONGEST]:
                token:Token|None = self._words.token(each)

                if (token is None):
                    break

                tokens.append(token)

            for matcher in (
                self._summed,
                self._stepped,
                self._in_memory,
                self._copied,
            ):
                if (ret is None):
                    ret = matcher(tokens)

        return ret

    def _summed(self, tokens:list[Token]) -> Raised|None:
        """
        Read a load, an operation and a store, or a sum that carries.

        Args:
            tokens: the next statements

        Returns:
            the statement, or None
        """
        ret:Raised|None = None
        kinds:tuple[str, ...] = tuple(token.kind for token in tokens)

        if (kinds[:3] == (LOAD, OPERATION, STORE)):
            ret = self._sum(
                tokens[0],
                tokens[1].operator,
                tokens[1].written,
                tokens[2],
                3,
            )

        for shape, operator in CARRYING:
            if (ret is None and kinds[:len(shape)] == shape):
                held:list[Token] = tokens[:len(shape)]
                ret = self._sum(
                    held[shape.index(LOAD)],
                    operator,
                    held[shape.index(ADD_CARRY if (
                        operator == Operator.ADD
                    ) else SUBTRACT_CARRY)].written,
                    held[shape.index(STORE)],
                    len(shape),
                )

        return ret

    def _sum(
        self,
        load:Token,
        operator:Operator|None,
        written:ASTNode|None,
        store:Token,
        used:int,
    ) -> Raised|None:
        """
        Write `into = left operator right` where each is a variable or a
        number the processor can hold.

        Args:
            load: what is loaded
            operator: what is done
            written: the operand of the operation
            store: what is stored
            used: how many statements it was

        Returns:
            the statement, or None
        """
        ret:Raised|None = None
        left:ASTNode|None = self._words.variable(load.written)
        right:ASTNode|None = self._words.value(written)
        into:ASTNode|None = self._words.variable(store.written)

        if ((None not in (left, right, into)) and (operator is not None)):
            ret = (
                ASTAssignment(
                    into,
                    ASTBinaryOperation(operator, left, right),
                ),
                used,
            )

        return ret

    def _stepped(self, tokens:list[Token]) -> Raised|None:
        """
        Read a load, steps of the accumulator, and a store.

        Args:
            tokens: the next statements

        Returns:
            the statement, or None
        """
        ret:Raised|None = None
        count:int = 1

        if ((len(tokens) > 2) and (tokens[0].kind == LOAD)):
            while (
                (count < len(tokens)) and
                (tokens[count].kind == STEP) and
                (tokens[count].operator == tokens[1].operator)
            ):
                count += 1

            if ((count > 1) and (count < len(tokens)) and
                    (tokens[count].kind == STORE)):
                ret = self._stepped_to(tokens, count)

        return ret

    def _stepped_to(self, tokens:list[Token], count:int) -> Raised|None:
        """
        Write the sum a run of steps is.

        Args:
            tokens: the statements, a load, the steps and a store
            count: where the store is

        Returns:
            the statement, or None
        """
        ret:Raised|None = None
        left:ASTNode|None = self._words.variable(tokens[0].written)
        into:ASTNode|None = self._words.variable(tokens[count].written)

        if ((left is not None) and (into is not None)):
            ret = (
                ASTAssignment(into, ASTBinaryOperation(
                    tokens[1].operator,
                    left,
                    ASTNumber(count - 1),
                )),
                count + 1,
            )

        return ret

    def _in_memory(self, tokens:list[Token]) -> Raised|None:
        """
        Read a step of memory.

        Args:
            tokens: the next statements

        Returns:
            the statement, or None
        """
        ret:Raised|None = None

        if ((len(tokens) > 0) and (tokens[0].kind == STEP_MEMORY)):
            place:ASTNode|None = self._words.variable(tokens[0].written)

            if (place is not None):
                ret = (
                    ASTAssignment(place, ASTBinaryOperation(
                        tokens[0].operator,
                        _again(place),
                        ASTNumber(1),
                    )),
                    1,
                )

        return ret

    def _copied(self, tokens:list[Token]) -> Raised|None:
        """
        Read a load and a store of a variable or a number.

        Args:
            tokens: the next statements

        Returns:
            the statement, or None
        """
        ret:Raised|None = None

        if (
            (len(tokens) > 1) and
            ([tokens[0].kind, tokens[1].kind] == [LOAD, STORE])
        ):
            value:ASTNode|None = self._words.value(tokens[0].written)
            into:ASTNode|None = self._words.variable(tokens[1].written)

            if ((value is not None) and (into is not None)):
                ret = (ASTAssignment(into, value), 2)

        return ret


def _again(place:ASTNode) -> ASTNode:
    """
    Write a variable that is named a second time.

    Args:
        place: a reference

    Returns:
        another of the same
    """
    ret:ASTNode = type(place)(place.name)

    return ret
