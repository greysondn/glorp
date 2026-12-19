"""
Tokens for the glorp lexer.
"""

from enum import Enum


class TokenType(Enum):
    """
    Every kind of token the lexer can produce.

    The first block is the Python keywords. Each is marked with how glorp
    treats it: "used" is in the language, "future" is planned, "forbidden"
    is not part of the language,
    and "debatable" has not been decided.
    """

    # used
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
    # used
    CASE = "case"
    # used
    CLASS = "class"
    # forbidden
    CONTINUE = "continue"
    # used
    DEF = "def"
    # future
    DEL = "del"
    # used
    ELIF = "elif"
    # used
    ELSE = "else"
    # forbidden
    EXCEPT = "except"
    # future
    FALSE = "False"
    # forbidden
    FINALLY = "finally"
    # used, as for (start; condition; step), with no "in"
    FOR = "for"
    # forbidden
    FROM = "from"
    # forbidden
    GLOBAL = "global"
    # used
    IF = "if"
    # forbidden
    IMPORT = "import"
    # forbidden
    IN = "in"
    # forbidden
    IS = "is"
    # forbidden
    LAMBDA = "lambda"
    # used
    MATCH = "match"
    # forbidden
    NONE = "None"
    # forbidden
    NONLOCAL = "nonlocal"
    # used
    NOT = "not"
    # used
    OR = "or"
    # used
    PASS = "pass"
    # forbidden
    RAISE = "raise"
    # used
    RETURN = "return"
    # future
    TRUE = "True"
    # forbidden
    TRY = "try"
    # used
    WHILE = "while"
    # forbidden
    WITH = "with"
    # forbidden
    YIELD = "yield"

    # Words glorp has and Python has not.
    # used
    STRUCT = "struct"
    LABEL = "label"
    GOTO = "goto"
    REPEAT = "repeat"
    UNTIL = "until"

    # Types proper. These are still Python's.
    IDENTIFIER = "identifier"
    LPAREN = "("
    RPAREN = ")"
    LBRACKET = "["
    RBRACKET = "]"
    COLON = ":"
    COMMA = ","
    SEMICOLON = ";"
    DOT = "."
    MINUS = "-"
    NUMBER = "number"
    DECIMAL = "decimal"
    PLUS = "+"
    STRING = "string"
    DOC = "doc"
    ASSIGN = "="
    ARROW = "->"
    AT = "@"
    EQUAL = "=="
    NOT_EQUAL = "!="
    LESS = "<"
    LESS_EQUAL = "<="
    GREATER = ">"
    GREATER_EQUAL = ">="
    AMPERSAND = "&"
    STAR = "*"
    SLASH = "/"
    PERCENT = "%"
    BAR = "|"
    CARET = "^"
    TILDE = "~"
    SHIFT_LEFT = "<<"
    SHIFT_RIGHT = ">>"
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
