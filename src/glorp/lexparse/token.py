"""
Tokens for the glorp lexer.
"""

from enum import Enum


class TokenType(Enum):
    """
    Every kind of token the lexer can produce.

    The first block is the Python keywords. Each is marked with how glorp
    treats it: "future" is planned, "forbidden" is not part of the language,
    and "debatable" has not been decided.
    """

    # future
    AND = "and"
    # forbidden
    AS = "as"
    # forbidden
    ASSERT = "assert"
    # forbidden
    ASYNC = "async"
    # forbidden
    AWAIT = "await"
    # forbidden
    BREAK = "break"
    # forbidden
    CASE = "case"
    # forbidden
    CLASS = "class"
    # forbidden
    CONTINUE = "continue"
    # future
    DEF = "def"
    # future
    DEL = "del"
    # future
    ELIF = "elif"
    # future
    ELSE = "else"
    # forbidden
    EXCEPT = "except"
    # future
    FALSE = "False"
    # forbidden
    FINALLY = "finally"
    # debatable, would require "in"
    FOR = "for"
    # forbidden
    FROM = "from"
    # forbidden
    GLOBAL = "global"
    # future
    IF = "if"
    # forbidden
    IMPORT = "import"
    # forbidden
    IN = "in"
    # forbidden
    IS = "is"
    # forbidden
    LAMBDA = "lambda"
    # forbidden
    MATCH = "match"
    # forbidden
    NONE = "None"
    # forbidden
    NONLOCAL = "nonlocal"
    # future
    NOT = "not"
    # future
    OR = "or"
    # future
    PASS = "pass"
    # forbidden
    RAISE = "raise"
    # future
    RETURN = "return"
    # future
    TRUE = "True"
    # forbidden
    TRY = "try"
    # future
    WHILE = "while"
    # forbidden
    WITH = "with"
    # forbidden
    YIELD = "yield"

    # Types proper. These are still Python's.
    IDENTIFIER = "identifier"
    LPAREN = "("
    RPAREN = ")"
    COLON = ":"
    COMMA = ","
    DOT = "."
    MINUS = "-"
    NUMBER = "number"
    PLUS = "+"
    STRING = "string"
    INDENT = "indent"
    DEDENT = "dedent"
    EOF = "eof"
    NEWLINE = "\n"

    # There are more planned, this is all for now though.


class Token:
    """
    A single token in this lexer.
    """

    def __init__(
        self,
        type_:TokenType,
        value:str="",
        line:int=-1,
        column:int=-1,
    ) -> None:
        """
        Make a token.

        Args:
            type_: what kind of token this is
            value: the source text the token was read from
            line: the line the token starts on, counting from 1
            column: the column the token starts at, counting from 1
        """
        self.type:TokenType = type_
        self.value:str = value
        self.line:int = line
        self.column:int = column

    def __repr__(self) -> str:
        """
        Show the token for debugging.

        Returns:
            the token's type, value and position as text
        """
        ret:str = (
            f"Token({self.type.value}: {self.value} at " +
            f"{self.line}:{self.column})"
        )

        return ret
