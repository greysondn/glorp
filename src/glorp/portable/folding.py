"""
Works out, while building, what follows from values that are known then.

A local given a number holds it until it is given something else, so what is
made of it is a number too: it is put in, worked out, and kept on to the next.
An `if` whose condition is then known is only the block that runs, and a local
that nothing reads any more is not given its number at all.

It is done on a checked body, for every processor. Nothing that reads or
writes memory or calls anything is left out or moved: only the body's own
locals are followed, which nothing else can change.
"""

import copy
from collections.abc import Callable
from typing import Any

from glorp.lexparse.ast import (
    ASTAssignment,
    ASTBinaryOperation,
    ASTFunctionCall,
    ASTIf,
    ASTLabel,
    ASTNode,
    ASTNumber,
    ASTReference,
    ASTReturn,
    ASTUnaryOperation,
    ASTWhile,
    COMPARISONS,
    Operator,
)
from glorp.portable import integers

Known = dict[str, int]
"""
The locals whose value is known at a point, and each one's.
"""

WORKED_OUT:dict[Operator, Callable[[int, int], int]] = {
    Operator.ADD:      lambda left, right:left + right,
    Operator.SUBTRACT: lambda left, right:left - right,
    Operator.BIT_OR:   lambda left, right:left | right,
    Operator.BIT_XOR:  lambda left, right:left ^ right,
    Operator.BIT_AND:  lambda left, right:left & right,
}
"""
What an operator on two numbers gives, before it is kept to its type.
"""

COMPARED:dict[Operator, Callable[[int, int], bool]] = {
    Operator.EQUAL:         lambda left, right:left == right,
    Operator.NOT_EQUAL:     lambda left, right:left != right,
    Operator.LESS:          lambda left, right:left < right,
    Operator.LESS_EQUAL:    lambda left, right:left <= right,
    Operator.GREATER:       lambda left, right:left > right,
    Operator.GREATER_EQUAL: lambda left, right:left >= right,
}
"""
Whether a comparison of two numbers holds.
"""


def wrapped(value:int, type_:str) -> int:
    """
    Keep a number to what a type holds, as the processor does.

    Args:
        value: the number
        type_: the integer type

    Returns:
        what is left of it, with the type's sign
    """
    count:int = integers.bits(type_)
    ret:int = value & ((1 << count) - 1)

    if ((integers.is_signed(type_)) and (ret >> (count - 1))):
        ret -= 1 << count

    return ret

def shifted(operator:Operator, value:int, count:int, type_:str) -> int:
    """
    Shift a number as if one bit at a time, however far.

    Args:
        operator: which way
        value: the number, with the type's sign
        count: how far, which is unsigned
        type_: its type

    Returns:
        the result
    """
    # Past the width, nothing but the sign is left, or nothing.
    far:int = min(count, integers.bits(type_))
    ret:int = 0

    if (operator == Operator.SHIFT_LEFT):
        ret = wrapped(value << far, type_)
    else:
        ret = wrapped(value >> far, type_)

    return ret

def divided(left:int, right:int, type_:str) -> tuple[int, int]:
    """
    Divide as the built loops do, rounding toward zero.

    Args:
        left: the dividend
        right: the divisor, which is not zero
        type_: their type

    Returns:
        the quotient and what is left over
    """
    quotient:int = abs(left) // abs(right)

    if ((left < 0) != (right < 0)):
        quotient = -quotient

    ret:tuple[int, int] = (
        wrapped(quotient, type_),
        wrapped(left - (quotient * right), type_),
    )

    return ret


class _Folding:
    """
    One body being worked out.
    """

    def __init__(self, checked:Any) -> None:
        """
        Get ready.

        Args:
            checked: the body, whose function is a copy that may be changed
        """
        self._checked = checked

    def block(self, body:list[ASTNode], known:Known) -> list[ASTNode]:
        """
        Work out a block.

        Args:
            body: its statements
            known: what is known before it, which is left as it is after it

        Returns:
            the statements
        """
        ret:list[ASTNode] = []

        for statement in body:
            ret.extend(self._statement(statement, known))

        return ret

    def _statement(self, node:ASTNode, known:Known) -> list[ASTNode]:
        """
        Work out one statement.

        Args:
            node: the statement
            known: what is known before it, which is changed to what is after

        Returns:
            what stands for it
        """
        ret:list[ASTNode] = [node]

        match node:
            case ASTLabel():
                # It may be come to from anywhere.
                known.clear()
            case ASTAssignment():
                node.value = self._value(node.value, known)
                self._given(node, known)
            case ASTFunctionCall():
                self._arguments(node, known)
            case ASTReturn():
                if (node.value is not None):
                    node.value = self._value(node.value, known)
            case ASTIf():
                ret = self._if(node, known)
            case ASTWhile():
                self._while(node, known)
            case _:
                # A goto leaves nothing to follow.
                pass

        return ret

    def _given(self, node:ASTAssignment, known:Known) -> None:
        """
        Note what an assignment leaves in a local.

        Args:
            node: the assignment, its value worked out
            known: what is known, which is changed
        """
        name:str = node.target.name

        if (name in self._checked.locals):
            if (isinstance(node.value, ASTNumber)):
                known[name] = wrapped(
                    node.value.value, self._checked.locals[name],
                )
            else:
                known.pop(name, None)

    def _if(self, node:ASTIf, known:Known) -> list[ASTNode]:
        """
        Work out an if.

        Args:
            node: the if
            known: what is known before it, which is changed to what is after

        Returns:
            the if, or the block that runs where that is known
        """
        ret:list[ASTNode] = [node]
        holds:bool|None = self._holds(node.condition, known)
        labelled:bool = _has_label(node)

        if ((holds is not None) and (not labelled)):
            ret = self.block(node.body if (holds) else node.otherwise, known)
        else:
            if (holds is None):
                node.condition = self._condition(node.condition, known)

            other:Known = dict(known)

            node.body = self.block(node.body, known)
            node.otherwise = self.block(node.otherwise, other)

            # Only what both ways agree on is known after.
            for name in list(known):
                if (other.get(name) != known[name]):
                    del known[name]

        return ret

    def _while(self, node:ASTWhile, known:Known) -> None:
        """
        Work out a while, knowing only what no turn of it changes.

        Args:
            node: the while
            known: what is known before it, which is changed to what is after
        """
        if (_has_label(node)):
            known.clear()

        for name in _assigned_in(node.body):
            known.pop(name, None)

        # A condition known to hold is left as written, as the loop needs one.
        if (self._holds(node.condition, known) is not True):
            node.condition = self._condition(node.condition, known)

        node.body = self.block(node.body, dict(known))

    def _condition(self, node:ASTNode, known:Known) -> ASTNode:
        """
        Put the numbers that are known into a condition.

        Args:
            node: the condition
            known: what is known

        Returns:
            it, with what is compared worked out
        """
        is_joined:bool = (
            (isinstance(node, ASTBinaryOperation)) and
            (node.operator in (Operator.AND, Operator.OR))
        )

        if (is_joined):
            node.left = self._condition(node.left, known)
            node.right = self._condition(node.right, known)
        elif (
            (isinstance(node, ASTUnaryOperation)) and
            (node.operator == Operator.NOT)
        ):
            node.operand = self._condition(node.operand, known)
        elif (
            (isinstance(node, ASTBinaryOperation)) and
            (node.operator in COMPARISONS)
        ):
            left:ASTNode = self._value(node.left, known)
            right:ASTNode = self._value(node.right, known)

            # A comparison of two numbers is nothing a processor is asked.
            if (not (
                (isinstance(left, ASTNumber)) and
                (isinstance(right, ASTNumber))
            )):
                node.left = left
                node.right = right
        else:
            # What else a condition is, is left as written.
            pass

        return node

    def _holds(self, node:ASTNode, known:Known) -> bool|None:
        """
        Say whether a condition holds, where that is known.

        Args:
            node: the condition
            known: what is known

        Returns:
            whether it does, or None where the body has to find out
        """
        ret:bool|None = None

        match node:
            case ASTUnaryOperation() if (node.operator == Operator.NOT):
                inner:bool|None = self._holds(node.operand, known)

                if (inner is not None):
                    ret = not inner
            case ASTBinaryOperation() if (
                node.operator in (Operator.AND, Operator.OR)
            ):
                left:bool|None = self._holds(node.left, known)
                right:bool|None = self._holds(node.right, known)
                settles:bool = (node.operator == Operator.OR)

                # The right side is not run where the left one settles it.
                if (left is settles):
                    ret = settles
                elif (left is not None):
                    ret = right
                else:
                    # The left side has to run.
                    pass
            case ASTBinaryOperation() if (node.operator in COMPARISONS):
                first:int|None = self._number(node.left, known)
                second:int|None = self._number(node.right, known)

                if ((first is not None) and (second is not None)):
                    ret = COMPARED[node.operator](first, second)
            case _:
                pass

        return ret

    def _number(self, node:ASTNode, known:Known) -> int|None:
        """
        Say what number an expression is, without changing it.

        Args:
            node: the expression
            known: what is known

        Returns:
            the number, or None where it is not known
        """
        worked:ASTNode = self._value(node, known, False)
        ret:int|None = None

        if (isinstance(worked, ASTNumber)):
            ret = worked.value

        return ret

    def _value(
        self,
        node:ASTNode,
        known:Known,
        kept:bool=True,
    ) -> ASTNode:
        """
        Work an expression out as far as it can be.

        Args:
            node: the expression
            known: what is known
            kept: whether what is inside it may be changed too

        Returns:
            a number where it is known, and otherwise the expression
        """
        number:int|None = None
        ret:ASTNode = node

        match node:
            case ASTReference():
                number = known.get(node.name)
            case ASTUnaryOperation():
                operand:ASTNode = self._value(node.operand, known, kept)

                if (kept):
                    node.operand = operand

                number = self._turned(node, operand)
            case ASTBinaryOperation() if (node.operator not in COMPARISONS):
                left:ASTNode = self._value(node.left, known, kept)
                right:ASTNode = self._value(node.right, known, kept)

                number = self._joined(node, left, right)

                if (kept):
                    node.left = left

                    # A count past the width is no instruction's number.
                    if (not self._is_far_shift(node, right)):
                        node.right = right
            case ASTFunctionCall():
                number = self._called(node, known, kept)
            case _:
                pass

        if (number is not None):
            type_:str = self._checked.types[node]

            ret = ASTNumber(number)
            self._checked.types[ret] = type_

        return ret

    def _is_far_shift(
        self,
        node:ASTBinaryOperation,
        count:ASTNode,
    ) -> bool:
        """
        Say whether an operation is a shift by a known count that is as much
        as its type's width.

        Args:
            node: the operation
            count: its right side, worked out

        Returns:
            whether it is
        """
        type_:str|None = self._checked.types.get(node)
        ret:bool = (
            (node.operator in (Operator.SHIFT_LEFT, Operator.SHIFT_RIGHT)) and
            (isinstance(count, ASTNumber)) and
            (type_ is not None) and
            (not (0 <= count.value < integers.bits(type_)))
        )

        return ret

    def _turned(self, node:ASTUnaryOperation, operand:ASTNode) -> int|None:
        """
        Negate a number, or turn its bits over.

        Args:
            node: the operation
            operand: what it is on

        Returns:
            the result, or None where the operand is no number
        """
        ret:int|None = None
        type_:str|None = self._checked.types.get(node)

        if ((isinstance(operand, ASTNumber)) and (type_ is not None)):
            if (node.operator == Operator.SUBTRACT):
                ret = wrapped(-operand.value, type_)
            elif (node.operator == Operator.INVERT):
                ret = wrapped(~operand.value, type_)
            else:
                # "not" belongs to a condition.
                pass

        return ret

    def _joined(
        self,
        node:ASTBinaryOperation,
        left:ASTNode,
        right:ASTNode,
    ) -> int|None:
        """
        Work out an operation on two numbers.

        Args:
            node: the operation
            left: one side
            right: the other

        Returns:
            the result, or None where it is not known
        """
        ret:int|None = None
        type_:str|None = self._checked.types.get(node)

        if (
            (isinstance(left, ASTNumber)) and
            (isinstance(right, ASTNumber)) and
            (type_ is not None)
        ):
            first:int = wrapped(left.value, type_)

            if (node.operator in WORKED_OUT):
                ret = wrapped(
                    WORKED_OUT[node.operator](first, right.value), type_,
                )
            elif (
                node.operator in (Operator.SHIFT_LEFT, Operator.SHIFT_RIGHT)
            ):
                ret = shifted(node.operator, first, right.value, type_)
            elif ((node.operator == Operator.MODULO) and (right.value != 0)):
                ret = divided(first, wrapped(right.value, type_), type_)[1]
            else:
                # It is left for the body to do.
                pass

        return ret

    def _called(
        self,
        node:ASTFunctionCall,
        known:Known,
        kept:bool,
    ) -> int|None:
        """
        Work out what is written as a call.

        Args:
            node: the call
            known: what is known
            kept: whether what is inside it may be changed

        Returns:
            the number it is, for a conversion, a product or a quotient of
            numbers, and otherwise None
        """
        ret:int|None = None
        call:dict[str, Any] = self._checked.calls[node]
        kind:str = call["kind"].name

        if (kind in ("ADDRESS_OF", "LOCAL_ADDRESS")):
            # What is named is a place, not its value.
            return ret

        given:list[ASTNode] = [
            self._value(argument, known, kept) for argument in node.arguments
        ]

        if (kept):
            node.arguments = given

        if (all(isinstance(argument, ASTNumber) for argument in given)):
            if (kind == "CONVERT"):
                ret = wrapped(given[0].value, call["type"])
            elif (kind == "MULTIPLY"):
                ret = wrapped(given[0].value * given[1].value, call["type"])
            elif ((kind == "DIVIDE") and (given[1].value != 0)):
                ret = divided(
                    wrapped(given[0].value, call["type"]),
                    wrapped(given[1].value, call["type"]),
                    call["type"],
                )[0]
            else:
                # Anything else has to run.
                pass

        return ret

    def _arguments(self, node:ASTFunctionCall, known:Known) -> None:
        """
        Work out what a call that stands by itself is given.

        Args:
            node: the call
            known: what is known
        """
        self._called(node, known, True)

def _nodes_in(node:Any) -> list[ASTNode]:
    """
    List every node there is, all the way down.

    Args:
        node: a node, a list of them, or a plain value

    Returns:
        the nodes
    """
    ret:list[ASTNode] = []

    if (isinstance(node, ASTNode)):
        ret.append(node)

        for attribute in type(node).MEANING:
            ret.extend(_nodes_in(getattr(node, attribute)))
    elif (isinstance(node, (list, tuple))):
        for each in node:
            ret.extend(_nodes_in(each))

    return ret

def _has_label(node:ASTNode) -> bool:
    """
    Say whether a statement has a label anywhere in it.

    Args:
        node: the statement

    Returns:
        whether it has
    """
    ret:bool = any(isinstance(each, ASTLabel) for each in _nodes_in(node))

    return ret

def _assigned_in(body:list[ASTNode]) -> set[str]:
    """
    List the names a block assigns, all the way down.

    Args:
        body: the block

    Returns:
        the names
    """
    ret:set[str] = {
        node.target.name
        for node in _nodes_in(body) if (isinstance(node, ASTAssignment))
    }

    return ret

def _unread(body:list[ASTNode], local:Any) -> set[str]:
    """
    Find the locals that are given only numbers and never read.

    Args:
        body: the body
        local: the locals' names

    Returns:
        their names
    """
    targets:set[int] = set()
    other:set[str] = set()

    for node in _nodes_in(body):
        if (isinstance(node, ASTAssignment)):
            targets.add(id(node.target))

            if (not isinstance(node.value, ASTNumber)):
                other.add(node.target.name)

    read:set[str] = {
        node.name for node in _nodes_in(body)
        if ((isinstance(node, ASTReference)) and (id(node) not in targets))
    }
    ret:set[str] = set(local) - read - other

    return ret

def _without(body:list[ASTNode], names:set[str]) -> list[ASTNode]:
    """
    Leave out the assignments to some locals, all the way down.

    Args:
        body: a block
        names: the locals

    Returns:
        the block
    """
    ret:list[ASTNode] = []

    for node in body:
        if (
            (isinstance(node, ASTAssignment)) and
            (node.target.name in names)
        ):
            continue

        if (isinstance(node, ASTIf)):
            node.body = _without(node.body, names)
            node.otherwise = _without(node.otherwise, names)
        elif (isinstance(node, ASTWhile)):
            node.body = _without(node.body, names)
        else:
            # It holds no other statement.
            pass

        ret.append(node)

    return ret

def fold(checked:Any) -> None:
    """
    Work out a checked body as far as what is known when building allows.

    Args:
        checked: the body and what was found out about it, which is given a
                 worked out copy of its function
    """
    memo:dict[int, Any] = {}
    function:ASTNode = copy.deepcopy(checked.function, memo)

    for name in ("types", "calls", "variables"):
        setattr(checked, name, {
            **getattr(checked, name),
            **{
                memo[id(node)]: found
                for node, found in getattr(checked, name).items()
                if (id(node) in memo)
            },
        })

    checked.function = function
    function.body = _Folding(checked).block(function.body, {})
    function.body = _without(
        function.body, _unread(function.body, checked.locals),
    )
