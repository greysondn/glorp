"""
Tests for the glorp parser.
"""

import pytest

from ... import context

lexparse = context.glorp.lexparse

Lexer = lexparse.lexer.Lexer

ast = lexparse.ast
Token = lexparse.token.Token
TokenType = lexparse.token.TokenType
Parser = lexparse.parser.Parser

def parse(source:str) -> ast.AST:
    """
    Lex and parse some source.

    Args:
        source: the program text

    Returns:
        the tree
    """
    ret:ast.AST = Parser().parse(Lexer().tokenize(source))

    return ret

def outline(tree:ast.AST) -> dict[str, list[str]]:
    """
    Boil a tree down to what each definition calls.

    Args:
        tree: the tree

    Returns:
        the names called, by the name of the definition that calls them
    """
    ret:dict[str, list[str]] = {}

    # Every node at the top is a definition, and every node in one a call.
    for definition in tree.body:
        ret[definition.name] = [call.name for call in definition.body]

    return ret


def test_bare_minimum_parser() -> None:
    """
    Checks that a one-line function with one call parses to a single
    definition holding a single call.
    """
    # Build a source file.
    source:str = (
        "def main():" + "\n" +
        "    init()"
    )

    # Lex it.
    lexer:Lexer = Lexer()
    tokens:list[Token] = lexer.tokenize(source)

    # Parse it.
    parser:Parser = Parser()
    tree:ast.AST = parser.parse(tokens)

    # The tree should hold the one definition, and it the one call.
    assert (len(tree.body) == 1)
    assert (isinstance(tree.body[0], ast.ASTFunctionDef))
    assert (tree.body[0].name == "main")
    assert (len(tree.body[0].body) == 1)
    assert (isinstance(tree.body[0].body[0], ast.ASTFunctionCall))
    assert (tree.body[0].body[0].name == "init")

def test_a_file_may_end_in_a_newline_or_space() -> None:
    """
    Checks that what follows the last line does not matter.
    """
    for ending in ("", "\n", " ", "\n\n", "\r\n"):
        tree:ast.AST = parse("def a():\n    b()" + ending)

        assert (outline(tree) == {"a": ["b"]})

def test_a_body_holds_many_calls() -> None:
    """
    Checks that calls on lines of their own are all kept, in order.
    """
    tree:ast.AST = parse("def a():\n    b()\n\n    c()\n    b()\n")

    assert (outline(tree) == {"a": ["b", "c", "b"]})

def test_a_file_holds_many_definitions() -> None:
    """
    Checks that definitions follow each other, with or without blank lines
    and whatever each one's indent.
    """
    tree:ast.AST = parse(
        "def a():\n    x()\n" +
        "def b():\n  y()\n" +
        "\n" +
        "def c():\n        z()"
    )

    assert (outline(tree) == {"a": ["x"], "b": ["y"], "c": ["z"]})

def test_two_calls_on_one_line_are_refused() -> None:
    """
    Checks that a call has to end its line, as it does in Python.
    """
    with pytest.raises(ValueError):
        parse("def a():\n    b() c()")

def test_a_dedent_that_does_not_match_is_refused() -> None:
    """
    Checks that a wrong dedent in the tokens is an error. The parser used to
    wait on one for ever.
    """
    # The lexer cannot make this stream, so build it by hand.
    tokens:list[Token] = [
        Token(TokenType.DEF, "def"),
        Token(TokenType.IDENTIFIER, "a"),
        Token(TokenType.LPAREN, "("),
        Token(TokenType.RPAREN, ")"),
        Token(TokenType.COLON, ":"),
        Token(TokenType.NEWLINE, "\n"),
        Token(TokenType.INDENT, "4"),
        Token(TokenType.DEDENT, "2"),
        Token(TokenType.EOF, "EOF"),
    ]

    with pytest.raises(ValueError):
        Parser().parse(tokens)
