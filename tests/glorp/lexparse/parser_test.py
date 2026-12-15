"""
Tests for the glorp parser.
"""

from ... import context

lexparse = context.glorp.lexparse

Lexer = lexparse.lexer.Lexer

ast = lexparse.ast
Token = lexparse.token.Token
TokenType = lexparse.token.TokenType
Parser = lexparse.parser.Parser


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
