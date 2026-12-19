"""
Tests of for, repeat and until, and match and case: they read, print and run
on the trace as they mean.

Every variable and number here is made up.
"""

from typing import Any

import pytest

from glorp import lexparse
from glorp.lexparse import ast
from glorp.lexparse.lexer import Lexer

from . import w65816_lowering_test as lowering

BYTE:int = 0x7E1234
"""
Where the made-up byte is.
"""

WORD:int = 0x7E3FFF
"""
Where the made-up word is, over the end of a page.
"""


def parse(body:str) -> list[ast.ASTNode]:
    """
    Read a body as a function's.

    Args:
        body: the statements, each line indented four

    Returns:
        the function's statements
    """
    tree:ast.AST = lexparse.Parser().parse(
        Lexer().tokenize(f"def tried():\n{body}"),
        namespace="main",
    )
    ret:list[ast.ASTNode] = tree.body[0].body

    return ret


def run(body:str, byte:int=0, word:int=0) -> tuple[int, int]:
    """
    Lower a body, run it, and read what it left.

    Args:
        body: the statements, each line indented four
        byte: what the byte holds before
        word: what the word holds before

    Returns:
        the byte and the word as they are after
    """
    machine:Any = lowering.lowered(f"def tried():\n{body}", "jsl")
    code:bytes = lowering.built(machine)
    memory:dict[int, int] = {
        BYTE: byte,
        WORD: word & 0xFF,
        WORD + 1: word >> 8,
    }
    trace, _ = lowering.ran(code, [0, 0, 0], memory, 0, True, 1)
    ret:tuple[int, int] = (trace.peek(BYTE, 1), trace.peek(WORD, 2))

    return ret


def test_a_for_is_its_start_then_a_while_ending_in_its_step() -> None:
    statements:list[ast.ASTNode] = parse(
        "    for (seen_u8 = 0; (seen_u8 < 3); seen_u8 = seen_u8 + 1):\n"
        "        seen_u16 = seen_u16 + 2\n",
    )

    assert [type(node) for node in statements] == [
        ast.ASTAssignment,
        ast.ASTWhile,
    ]
    assert len(statements[1].body) == 2


def test_a_for_runs_its_block_once_for_each_turn() -> None:
    after:tuple[int, int] = run(
        "    for (seen_u8 = 0; (seen_u8 < 5); seen_u8 = seen_u8 + 1):\n"
        "        seen_u16 = seen_u16 + 3\n",
    )

    assert after == (5, 15)


def test_a_for_with_a_false_condition_never_runs_its_block() -> None:
    after:tuple[int, int] = run(
        "    for (seen_u8 = 9; (seen_u8 < 5); seen_u8 = seen_u8 + 1):\n"
        "        seen_u16 = seen_u16 + 3\n",
    )

    assert after == (9, 0)


def test_a_for_may_leave_out_its_start_and_its_step() -> None:
    after:tuple[int, int] = run(
        "    for (; (seen_u8 < 4);):\n"
        "        seen_u8 = seen_u8 + 1\n",
        byte=1,
    )

    assert after == (4, 0)


def test_a_repeat_runs_its_block_before_it_tests() -> None:
    after:tuple[int, int] = run(
        "    repeat:\n"
        "        seen_u16 = seen_u16 + 1\n"
        "    until (seen_u8 == 0)\n",
    )

    assert after == (0, 1)


def test_a_repeat_goes_round_until_its_condition_holds() -> None:
    after:tuple[int, int] = run(
        "    repeat:\n"
        "        seen_u8 = seen_u8 + 1\n"
        "        seen_u16 = seen_u16 + 10\n"
        "    until (seen_u8 == 4)\n",
    )

    assert after == (4, 40)


def test_a_repeat_prints_as_it_is_written() -> None:
    tree:ast.AST = lexparse.Parser().parse(
        Lexer().tokenize(
            "def tried():\n"
            "    repeat:\n"
            "        seen_u8 = seen_u8 + 1\n"
            "    until (seen_u8 == 4)\n"
        ),
        namespace="main",
    )
    text:str = lexparse.Printer().print_tree(tree)

    assert "    repeat:\n" in text
    assert "    until (seen_u8 == 4)\n" in text


def test_a_repeat_wants_its_until_in_parentheses() -> None:
    with pytest.raises(ValueError, match="parenthes"):
        parse(
            "    repeat:\n"
            "        seen_u8 = seen_u8 + 1\n"
            "    until seen_u8 == 4\n",
        )


def test_an_until_with_no_repeat_is_refused() -> None:
    with pytest.raises(ValueError, match="no repeat"):
        parse("    until (seen_u8 == 4)\n")


MATCHED:str = (
    "    match (seen_u8):\n"
    "        case 1, 2:\n"
    "            seen_u16 = 100\n"
    "        case 5:\n"
    "            seen_u16 = 200\n"
    "        case _:\n"
    "            seen_u16 = 300\n"
)
"""
A match of a byte with two cases and the one for anything.
"""


@pytest.mark.parametrize("byte, word", [
    (1, 100),
    (2, 100),
    (5, 200),
    (0, 300),
    (6, 300),
])
def test_a_match_does_the_first_case_that_holds(byte:int, word:int) -> None:
    assert run(MATCHED, byte=byte) == (byte, word)


def test_a_match_is_an_if_with_an_elif_for_each_case() -> None:
    statements:list[ast.ASTNode] = parse(MATCHED)

    assert len(statements) == 1
    assert isinstance(statements[0], ast.ASTIf)
    assert isinstance(statements[0].otherwise[0], ast.ASTIf)
    assert len(statements[0].otherwise[0].otherwise) == 1


def test_a_match_with_no_default_does_nothing_where_no_case_holds() -> None:
    after:tuple[int, int] = run(
        "    match (seen_u8):\n"
        "        case 3:\n"
        "            seen_u16 = 7\n",
        byte=4,
        word=9,
    )

    assert after == (4, 9)


def test_a_match_on_a_call_is_refused() -> None:
    with pytest.raises(ValueError, match="variable first"):
        parse(
            "    match (other()):\n"
            "        case 1:\n"
            "            seen_u8 = 1\n",
        )


def test_the_default_case_has_to_be_last() -> None:
    with pytest.raises(ValueError, match="last"):
        parse(
            "    match (seen_u8):\n"
            "        case _:\n"
            "            seen_u8 = 1\n"
            "        case 2:\n"
            "            seen_u8 = 2\n",
        )


def test_a_match_of_nothing_but_the_default_is_refused() -> None:
    with pytest.raises(ValueError, match="before any case"):
        parse(
            "    match (seen_u8):\n"
            "        case _:\n"
            "            seen_u8 = 1\n",
        )


def test_a_case_with_no_match_is_refused() -> None:
    with pytest.raises(ValueError, match="no match"):
        parse("    case 1:\n        pass\n")


def test_a_for_may_declare_its_own_counter() -> None:
    after:tuple[int, int] = run(
        "    for (count:UInt8 = 0; (count < 4); count = count + 1):\n"
        "        seen_u16 = seen_u16 + 5\n",
    )

    assert after == (0, 20)


def test_loops_and_matches_nest() -> None:
    after:tuple[int, int] = run(
        "    for (seen_u8 = 0; (seen_u8 < 6); seen_u8 = seen_u8 + 1):\n"
        "        match (seen_u8):\n"
        "            case 1, 3:\n"
        "                seen_u16 = seen_u16 + 1\n"
        "            case _:\n"
        "                seen_u16 = seen_u16 + 10\n",
    )

    assert after == (6, 42)
