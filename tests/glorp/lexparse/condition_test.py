"""
Tests that a condition is written in parentheses, term by term.
"""

from typing import Any

import pytest

from ... import context

glorp = context.glorp

def printed(condition:str) -> str:
    """
    Read an if of a condition and print it again.

    Args:
        condition: the condition

    Returns:
        the if's line as printed
    """
    text:str = f"def f():\n    if {condition}:\n        pass\n"
    tree:Any = glorp.lexparse.Parser().parse(
        glorp.lexparse.Lexer().tokenize(text),
        namespace="main",
        main_isa="w65816",
    )
    ret:str = glorp.lexparse.Printer().print_tree(tree).split("\n")[1].strip()

    return ret

@pytest.mark.parametrize("condition", [
    "ready",
    "is_done()",
    "(not ready)",
    "(a < 1)",
    "((a < 1) and (b < 2))",
    "((a) and (b) and (c))",
    "(((a) and (b)) or (c))",
    "(not (a < 1))",
    "((not a) and (b))",
])
def test_a_wrapped_condition_reads_and_prints_as_written(
    condition:str,
) -> None:
    """
    Checks that each of these is taken, and printed as it was.
    """
    assert printed(condition) == f"if {condition}:"

@pytest.mark.parametrize("condition", [
    "a < 1",
    "not ready",
    "(a) and (b)",
    "(a < 1) or (b < 2)",
    "(a and b)",
    "((a) and b < 2)",
    "((a) and (b) or (c))",
    "(not a < 1)",
])
def test_a_bare_condition_is_refused(condition:str) -> None:
    """
    Checks that a term without its parentheses is refused, saying how one
    is written.
    """
    with pytest.raises(ValueError, match="written in parentheses"):
        printed(condition)
