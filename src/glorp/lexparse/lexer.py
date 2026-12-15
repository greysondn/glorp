"""
The glorp lexer: turns source text into a list of tokens.
"""

from .token import (
    Token,
    TokenType,
)

AVOID_TYPES:list[TokenType] = [
    TokenType.DEDENT,
    TokenType.EOF,
    TokenType.INDENT,
    TokenType.NEWLINE,
]
"""
Token types a word must never become on its own. A word spelled like one of
these ("indent", "eof" and so on) is an ordinary identifier.
"""

KEYWORDS:dict[str, TokenType] = {}
"""
Every word that is a token type of its own, by spelling. Filled just below.
"""

for _token_type in TokenType:
    if (_token_type not in AVOID_TYPES):
        KEYWORDS[_token_type.value] = _token_type


class Lexer:
    """
    Turns source text into tokens.

    Indentation is significant, as in Python: the lexer emits INDENT and
    DEDENT tokens, tabs are refused, and the stream always ends with any
    DEDENT tokens still owed and then EOF.
    """

    def __init__(self) -> None:
        """
        Make a lexer with nothing to read yet.
        """
        self.source:str = ""
        self.position:int = 0
        self.line:int = 1
        self.column:int = 1
        self.indent_stack:list[int] = [0]
        self.current_indent:int = 0
        self.pending_newline:bool = False
        self.stream:list[Token] = []

    def tokenize(self, source:str) -> list[Token]:
        """
        Turn source text into a list of tokens.

        Args:
            source: the program text

        Returns:
            the tokens, ending with EOF

        Raises:
            SyntaxError: on a character the language does not use, or a tab
            ValueError: when a dedent matches no earlier indent
        """
        # Start from a clean slate, so one lexer can be used many times.
        self._reset()
        self.source = source

        # Eat the source a symbol at a time.
        while (self.position < len(self.source)):
            # Newlines carry the indent and dedent handling.
            if (self.current_symbol == "\n"):
                self._handle_newline()

            # Eat whitespace for days.
            self._skip_whitespace()

            self._handle_symbol()

        # Staple on the dedents still owed, so the parser has less to do.
        while (len(self.indent_stack) > 1):
            self.stream.append(
                Token(
                    TokenType.DEDENT,
                    value=str(self.indent_stack[-1]),
                    line=self.line,
                    column=self.column,
                )
            )
            self.indent_stack.pop()

        # Staple on the end of file. We had to have reached it.
        self.stream.append(
            Token(
                TokenType.EOF,
                value="EOF",
                line=self.line,
                column=self.column,
            )
        )

        return self.stream

    @property
    def current_symbol(self) -> str:
        """
        The character the lexer is looking at.

        Returns:
            the character at the current position
        """
        ret:str = self.source[self.position]

        return ret

    def _reset(self) -> None:
        """
        Put every instance variable back to its starting value.
        """
        # Forget the last source and everything learned from it.
        self.source = ""
        self.position = 0
        self.line = 1
        self.column = 1
        self.indent_stack = [0]
        self.current_indent = 0
        self.pending_newline = False
        self.stream = []

    def _advance(self) -> None:
        """
        Move the file pointer forward one character.
        """
        # Do we even still have a space to go?
        if (self.position < len(self.source)):
            if (self.current_symbol == "\n"):
                # A newline starts the next line.
                self.line += 1
                self.column = 1
            else:
                # Anything else moves along the line.
                self.column += 1

        # Regardless of all that, the position moved forwards one
        # character. (Yes, we want this to go over by one, it's checked
        # elsewhere.)
        self.position += 1

    def _handle_symbol(self) -> None:
        """
        Read one token that starts at the current character.

        Raises:
            SyntaxError: on a character the language does not use
        """
        symbol:str = self.current_symbol

        # The first character says what kind of token this is.
        match symbol:
            case "(":
                self._emit_single(TokenType.LPAREN)
            case ")":
                self._emit_single(TokenType.RPAREN)
            case ":":
                self._emit_single(TokenType.COLON)
            case _:
                if ((symbol.isalpha()) or (symbol == "_")):
                    self._handle_identifier()
                else:
                    raise SyntaxError(
                        f"Unexpected character {symbol} at " +
                        f"line {self.line}, column {self.column}"
                    )

    def _emit_single(self, type_:TokenType) -> None:
        """
        Emit a token that is one character wide, then move past it.

        Args:
            type_: the token's type, whose value is its spelling
        """
        # The token's spelling is its type's value.
        self.stream.append(
            Token(
                type_,
                value=type_.value,
                line=self.line,
                column=self.column,
            )
        )
        self._advance()

    def _handle_identifier(self) -> None:
        """
        Read an identifier or keyword that starts at the current character.

        Raises:
            SyntaxError: when what was read is not a valid identifier
        """
        # Stash some helpful stuff.
        start_position:int = self.position
        start_column:int = self.column

        # Find the end of the identifier, clumsily eating potentially valid
        # symbols.
        keep_eating:bool = True

        while ((self.position < len(self.source)) and (keep_eating)):
            if (
                (self.current_symbol.isidentifier()) or
                (self.current_symbol.isdigit())
            ):
                self._advance()
            else:
                keep_eating = False

        # It should be there, so slice it out.
        word:str = self.source[start_position:self.position]

        if (not word.isidentifier()):
            raise SyntaxError(
                f"Unexpected symbol at line {self.line}, " +
                f"column {start_position}"
            )

        # A word that is a keyword gets that type, anything else is an
        # identifier.
        swp:Token = Token(
            KEYWORDS.get(word, TokenType.IDENTIFIER),
            value=word,
            line=self.line,
            column=start_column,
        )
        self.stream.append(swp)

    def _handle_newline(self) -> None:
        """
        Read a newline and the indentation after it.

        Raises:
            RuntimeError: when called while not on a newline
            SyntaxError: when the indentation uses a tab
        """
        # Only a newline may be handled here.
        if (self.current_symbol != "\n"):
            raise RuntimeError(
                "Asked to handle newline on non-newline symbol!"
            )

        # A newline that follows a blank line was already counted, so it
        # does not get a token of its own.
        if (self.pending_newline):
            self.pending_newline = False
        else:
            self.stream.append(
                Token(
                    TokenType.NEWLINE,
                    value="\n",
                    line=self.line,
                    column=self.column,
                )
            )

        # Step past the newline and count the whitespace after it.
        self._advance()
        self.current_indent = 0

        keep_eating_whitespace:bool = True

        while (keep_eating_whitespace):
            if (self.current_symbol == "\t"):
                raise SyntaxError(
                    "Tabs are not allowed! See: " +
                    f"ln {self.line}, col {self.column}"
                )
            elif (self.current_symbol == "\n"):
                # Another newline: a blank line.
                self.pending_newline = True
                self._handle_newline()
            elif (self.current_symbol == " "):
                self.current_indent += 1
                self._advance()
            else:
                # Reached the end of the line's whitespace.
                keep_eating_whitespace = False
                self._handle_indent()

    def _handle_indent(self) -> None:
        """
        Compare this line's indentation to the open ones, and emit INDENT
        or DEDENT.

        Raises:
            ValueError: when a dedent matches no earlier indent
        """
        # Further in is easy.
        if (self.current_indent > self.indent_stack[-1]):
            self.stream.append(
                Token(
                    TokenType.INDENT,
                    value=str(self.current_indent),
                    line=self.line,
                    column=1,
                )
            )
            self.indent_stack.append(self.current_indent)

        # Less in is hard.
        if (self.current_indent < self.indent_stack[-1]):
            # Pop them off until we're not less any more.
            while (self.current_indent < self.indent_stack[-1]):
                self.indent_stack.pop()

            # Now two things are possible. It can be equal: yay, a match!
            if (self.current_indent == self.indent_stack[-1]):
                self.stream.append(
                    Token(
                        TokenType.DEDENT,
                        value=str(self.current_indent),
                        line=self.line,
                        column=1,
                    )
                )
            else:
                # Or it's greater than, which matches nothing.
                raise ValueError(
                    "Dedent did not match any previous indent at " +
                    f"line {self.line}!"
                )

    def _skip_whitespace(self) -> None:
        """
        Skip spaces that are not indentation.
        """
        # Only spaces are skipped, as a tab is an error.
        while (self.current_symbol == " "):
            self._advance()
