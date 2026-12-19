"""
Lowering that both compilers do the same way: the conditions and loops of
portable code, on top of what each compiler gives for jumps and labels.
"""

from collections.abc import Callable
from typing import Protocol

from glorp.lexparse.ast import (
    ASTBinaryOperation,
    ASTNode,
    ASTDoWhile,
    ASTWhile,
    Operator,
)


class Jumper(Protocol):
    """
    What a compiler's expressions give the lowering.
    """

    def new_label(self, word:str) -> str:
        """
        Name a label that nothing else is called.

        Args:
            word: what it is for

        Returns:
            the name
        """

    def jump_if(self, node:ASTNode, label:str, holds:bool) -> None:
        """
        Jump to a label when a condition holds, or when it does not.

        Args:
            node: the condition
            label: where to
            holds: whether to jump when it holds, or when it does not
        """


class Labeller(Protocol):
    """
    What a compiler's emitter gives the lowering.
    """

    def begin(self, source:ASTNode, comment:str) -> None:
        """
        Start on a statement.

        Args:
            source: the statement
            comment: what to say of it
        """

    def jump(self, label:str) -> None:
        """
        Jump to a label.

        Args:
            label: where to
        """

    def label(self, name:str) -> None:
        """
        Write a label.

        Args:
            name: its name
        """


def jump_if_joined(
    expressions:Jumper,
    out:Labeller,
    node:ASTBinaryOperation,
    label:str,
    holds:bool,
) -> None:
    """
    Jump on an "and" or an "or", working out no more than decides it.

    Args:
        expressions: the compiler's expressions
        out: the compiler's emitter
        node: the condition
        label: where to
        holds: whether to jump when it holds, or when it does not
    """
    # A false "and" and a true "or" are decided by either side.
    decided_by:bool = (node.operator == Operator.OR)

    if (holds == decided_by):
        expressions.jump_if(node.left, label, decided_by)
        expressions.jump_if(node.right, label, decided_by)
    else:
        past:str = expressions.new_label("past")

        expressions.jump_if(node.left, past, decided_by)
        expressions.jump_if(node.right, label, holds)
        out.label(past)


def lower_while(
    expressions:Jumper,
    out:Labeller,
    block:Callable[[list[ASTNode]], object],
    first_line:str,
    node:ASTWhile,
) -> None:
    """
    Lower a while, with its test at the bottom.

    Args:
        expressions: the compiler's expressions
        out: the compiler's emitter
        block: lowers a block of statements
        first_line: the while's first line, as the source has it
        node: the while
    """
    again:str = expressions.new_label("again")
    test:str = expressions.new_label("test")

    # A repeat goes in first, and so does not jump to its test.
    if (not isinstance(node, ASTDoWhile)):
        out.jump(test)

    out.label(again)
    block(node.body)
    out.begin(node, first_line)

    if (not isinstance(node, ASTDoWhile)):
        out.label(test)
    expressions.jump_if(node.condition, again, True)
