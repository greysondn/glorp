"""
Tests for the glorp lexer.
"""

from ... import context

lexparse = context.glorp.lexparse

Lexer = lexparse.lexer.Lexer

Token = lexparse.token.Token
TokenType = lexparse.token.TokenType


def test_bare_minimum_lexer() -> None:
    """
    Checks that a one-line function with one call lexes to the tokens a
    parser needs, including the owed dedent and the end of file.
    """
    # Build a source file.
    source:str = (
        "def main():" + "\n" +
        "    init()"
    )

    # Build the expected token list.
    expected:list[Token] = [
        Token(TokenType.DEF, "def"),
        Token(TokenType.IDENTIFIER, "main"),
        Token(TokenType.LPAREN, "("),
        Token(TokenType.RPAREN, ")"),
        Token(TokenType.COLON, ":"),
        Token(TokenType.NEWLINE, "\n"),
        Token(TokenType.INDENT, "4"),
        Token(TokenType.IDENTIFIER, "init"),
        Token(TokenType.LPAREN, "("),
        Token(TokenType.RPAREN, ")"),
        Token(TokenType.DEDENT, "4"),
        Token(TokenType.EOF, "EOF"),
    ]

    # Lex it.
    lexer:Lexer = Lexer()
    result:list[Token] = lexer.tokenize(source)

    # Compare against the expected tokens.
    assert (len(result) == len(expected))

    for i in range(len(result)):
        assert (result[i].type == expected[i].type)
        assert (result[i].value == expected[i].value)


def test_word_spelled_like_a_layout_token_is_an_identifier() -> None:
    """
    Checks that a word such as "indent" is an identifier, and cannot be
    mistaken for the layout tokens the lexer makes itself.
    """
    lexer:Lexer = Lexer()
    result:list[Token] = lexer.tokenize("indent")

    assert (result[0].type == TokenType.IDENTIFIER)
    assert (result[0].value == "indent")
