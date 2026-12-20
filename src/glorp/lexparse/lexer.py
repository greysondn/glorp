"""
The glorp lexer: turns source text into a list of tokens.
"""

import re
import unicodedata

from .position import locate
from .token import (
    Token,
    TokenType,
)

AVOID_TYPES:list[TokenType] = [
    TokenType.DEDENT,
    TokenType.EOF,
    TokenType.INDENT,
    TokenType.NEWLINE,
    TokenType.NUMBER,
    TokenType.DECIMAL,
    TokenType.STRING,
    TokenType.DOC,
]
"""
Token types a word must never become on its own. A word spelled like one of
these ("indent", "eof" and so on) is an ordinary identifier.
"""

NOTHING_ON_LINE:list[str] = [
    "\n",
    "#",
]
"""
Characters that, first on a line, mean the line holds nothing.
"""

WHOLE_NUMBER:re.Pattern[str] = re.compile(
    r"""
    0 (_?0)*                # zero
    | [1-9] (_?[0-9])*      # decimal, which has no leading zero
    | 0[xX] (_?[0-9a-fA-F])+
    | 0[bB] (_?[01])+
    | 0[oO] (_?[0-7])+
    """,
    re.VERBOSE,
)
"""
Every spelling Python allows for a whole number, and no other.
"""

DECIMAL_NUMBER:re.Pattern[str] = re.compile(
    r"(0|[1-9](_?[0-9])*)\.[0-9](_?[0-9])*"
)
"""
A number with a fraction, as 1.5: digits on both sides of the dot. It is
for constants of fixed-point types, worked out exactly.
"""

DOT_CANNOT_PRECEDE:str = "0123456789"
"""
Characters that would make a dot part of a float. Dots may follow each
other, as a relative import starts with them; an ellipsis is three dots
that nothing but an import takes.
"""

DEEPEST_BRACKETS:int = 100
"""
How deep brackets may nest. The parser and the printer go a few calls
deeper for each level, and Python's own stack is about a thousand calls.
"""

NAME_FORM:str = "NFKC"
"""
The Unicode normal form Python reads names in.
"""

DOC_QUOTES:str = "\"\"\""
"""
What opens and closes a doc comment.
"""

REFUSED_SYMBOLS:list[str] = [
    "\r",
    "\0",
]
"""
Characters that may be nowhere in the source.
"""

STRING_STOPS:list[str] = [
    "\"",
    "\\",
    "\n",
]
"""
Characters that a string's contents cannot run past.
"""

OPERATOR_STARTS:str = "+-=!<>&|^~:*/%"
"""
Characters that an operator can start with.
"""

LONGEST_OPERATOR:int = 3
"""
How long the longest operator is, refused ones counted.
"""

REFUSED_OPERATORS:frozenset[str] = frozenset((
    "+=",
    "-=",
    "&=",
    "|=",
    "^=",
    "<<=",
    ">>=",
    ":=",
    "*=",
    "**",
    "**=",
    "/=",
    "//",
    "//=",
))
"""
Operators Python has and glorp has not. Each has to be seen whole, as it
would otherwise be two good tokens.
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

    Layout follows Python's rules:

    - every line that holds something ends in a NEWLINE, the last one too;
    - a line that holds nothing, or only a comment, makes no tokens and
      moves no indentation;
    - inside brackets, line breaks and indentation mean nothing;
    - each level of indentation left gets a DEDENT of its own, whose value
      is the level it closes;
    - the stream ends with any DEDENT tokens still owed, then EOF.

    Tokens are spelled as in Python, but there are fewer of them. Numbers
    are whole, and strings are double quoted, on one line and without
    escapes or prefixes. Tabs are refused as indentation.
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
        self.bracket_depth:int = 0
        self.line_has_token:bool = False
        self.stream:list[Token] = []

    def tokenize(self, source:str) -> list[Token]:
        """
        Turn source text into a list of tokens.

        Args:
            source: the program text, with LF or CRLF line endings

        Returns:
            the tokens, ending with EOF

        Raises:
            SyntaxError: on a character or token the language does not use,
                         a tab as indentation, or brackets that do not
                         balance
            ValueError: when a dedent matches no earlier indent

        Each error has source_line and source_column, as glorp.lexparse.
        position says.
        """
        # Start from a clean slate, so one lexer can be used many times.
        self._reset()

        # Whatever goes wrong, say where.
        try:
            self._read_source(source)
        except (SyntaxError, ValueError) as error:
            locate(error, self.line, self.column)
            raise

        return self.stream

    def _read_source(self, source:str) -> None:
        """
        Turn source text into tokens, on the stream.

        Args:
            source: the program text

        Raises:
            SyntaxError: as tokenize does
            ValueError: as tokenize does
        """

        # Windows ends lines in CRLF, which means just what LF does.
        self.source = source.replace("\r\n", "\n")

        # Python ends a line at a lone CR, even in a comment. Skipping one
        # would hide whatever follows it.
        if ("\r" in self.source):
            raise SyntaxError("A carriage return without a newline!")

        # Python takes no NUL anywhere, comments and strings included.
        if ("\0" in self.source):
            raise SyntaxError("A NUL in the source!")

        # The first line has indentation to read, like any other.
        self._start_line()

        # Eat the source a symbol at a time.
        while (self.position < len(self.source)):
            self._handle_symbol()

        # Staple on what is owed, so the parser has less to do.
        self._finish()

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
        self.bracket_depth = 0
        self.line_has_token = False
        self.stream = []

    def _is_at(self, symbol:str) -> bool:
        """
        Say whether the lexer is looking at a given character.

        Args:
            symbol: the character to look for

        Returns:
            True if it is the current one, False if not or at the end
        """
        # Slicing gives nothing at the end, where indexing would raise.
        ret:bool = (self.source[self.position:self.position + 1] == symbol)

        return ret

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
        Read whatever starts at the current character.

        Raises:
            SyntaxError: on a character or token the language does not use,
                         a bracket closed that was never opened, or
                         brackets nested too deep
        """
        symbol:str = self.current_symbol

        # The first character says what kind of thing this is.
        match symbol:
            case "\n":
                self._handle_newline()
            case " ":
                self._skip_whitespace()
            case "#":
                self._skip_comment()
            case "(":
                self._handle_open_bracket()
            case ")":
                self._handle_close_bracket()
            case "[":
                self._handle_open_bracket(TokenType.LBRACKET)
            case "]":
                self._handle_close_bracket(TokenType.RBRACKET)
            case ",":
                self._emit_single(TokenType.COMMA)
            case ";":
                self._emit_single(TokenType.SEMICOLON)
            case "@":
                self._emit_single(TokenType.AT)
            case ".":
                self._handle_dot()
            case "\"":
                if (self.source.startswith(DOC_QUOTES, self.position)):
                    self._handle_doc()
                else:
                    self._handle_string()
            case _:
                if ((symbol.isascii()) and (symbol.isdigit())):
                    self._handle_number()
                elif ((symbol.isalpha()) or (symbol == "_")):
                    self._handle_identifier()
                elif (symbol in OPERATOR_STARTS):
                    self._handle_operator()
                else:
                    raise SyntaxError(
                        f"Unexpected character {symbol!r} at " +
                        f"line {self.line}, column {self.column}"
                    )

    def _emit(
        self,
        type_:TokenType,
        value:str,
        column:int,
    ) -> None:
        """
        Add a token that is on the current line, and is not layout.

        Args:
            type_: the token's type
            value: the source text it was read from
            column: the column it starts at
        """
        # A line with a token on it is a line that will need a NEWLINE.
        self.stream.append(
            Token(
                type_,
                value=value,
                line=self.line,
                column=column,
            )
        )
        self.line_has_token = True

    def _emit_single(self, type_:TokenType) -> None:
        """
        Emit a token that is one character wide, then move past it.

        Args:
            type_: the token's type, whose value is its spelling
        """
        # The token's spelling is its type's value.
        self._emit(type_, type_.value, self.column)
        self._advance()

    def _handle_close_bracket(
        self,
        type_:TokenType=TokenType.RPAREN,
    ) -> None:
        """
        Read a closing bracket.

        Args:
            type_: the bracket's token type

        Raises:
            SyntaxError: when no bracket is open
        """
        # A bracket that was never opened would unbalance the line joining.
        if (self.bracket_depth == 0):
            raise SyntaxError(
                "Closed a bracket that was never opened at " +
                f"line {self.line}, column {self.column}"
            )

        # Close it.
        self._emit_single(type_)
        self.bracket_depth -= 1

    def _handle_open_bracket(
        self,
        type_:TokenType=TokenType.LPAREN,
    ) -> None:
        """
        Read an opening bracket.

        Args:
            type_: the bracket's token type

        Raises:
            SyntaxError: when it would nest too deep
        """
        # A tree as deep as this could not be walked.
        if (self.bracket_depth >= DEEPEST_BRACKETS):
            raise SyntaxError(
                f"More than {DEEPEST_BRACKETS} brackets deep at " +
                f"line {self.line}, column {self.column}"
            )

        # Open it.
        self._emit_single(type_)
        self.bracket_depth += 1

    def _handle_identifier(self) -> None:
        """
        Read an identifier or keyword that starts at the current character.

        Raises:
            SyntaxError: when what was read is not a valid identifier, is
                         not in NFKC, or is a string's prefix
        """
        # Stash some helpful stuff.
        start_position:int = self.position
        start_column:int = self.column

        # Find the end of it.
        self._skip_word()

        # It should be there, so slice it out.
        word:str = self.source[start_position:self.position]

        if (not word.isidentifier()):
            raise SyntaxError(
                f"Unexpected symbol at line {self.line}, " +
                f"column {start_column}"
            )

        # Python folds names to NFKC, so two spellings could be one name.
        if (not unicodedata.is_normalized(NAME_FORM, word)):
            raise SyntaxError(
                f"The name {word!r} is not in {NAME_FORM} at " +
                f"line {self.line}, column {start_column}"
            )

        # Touching a quote it would be a prefix, which changes what the
        # string means.
        if (self._is_at("\"")):
            raise SyntaxError(
                "A string cannot have a prefix! See: " +
                f"line {self.line}, column {start_column}"
            )

        # A word that is a keyword gets that type, anything else is an
        # identifier.
        self._emit(
            KEYWORDS.get(word, TokenType.IDENTIFIER),
            word,
            start_column,
        )

    def _handle_dot(self) -> None:
        """
        Read a dot between names.

        Raises:
            SyntaxError: when the dot would start a float
        """
        # Stash where it was, then look past it.
        start_column:int = self.column
        self._advance()

        # Python reads both of these as one token, which is not a dot.
        if (self.position < len(self.source)):
            if (self.current_symbol in DOT_CANNOT_PRECEDE):
                raise SyntaxError(
                    "Floats are not supported! See: " +
                    f"line {self.line}, column {start_column}"
                )

        # It is only a dot.
        self._emit(TokenType.DOT, TokenType.DOT.value, start_column)

    def _handle_operator(self) -> None:
        """
        Read the longest operator that starts at the current character.

        Raises:
            SyntaxError: when that is one glorp has not, or is none
        """
        start_column:int = self.column
        found:str = ""

        # Python takes the longest, so "<<" is never two of "<".
        for length in range(1, LONGEST_OPERATOR + 1):
            spelling:str = self.source[self.position:self.position + length]

            if ((spelling in KEYWORDS) or (spelling in REFUSED_OPERATORS)):
                found = spelling

        if (found in REFUSED_OPERATORS):
            raise SyntaxError(
                f"{found} is not in the language, so write it out, at " +
                f"line {self.line}, column {start_column}"
            )

        if (found == ""):
            raise SyntaxError(
                f"Unexpected character {self.current_symbol!r} at " +
                f"line {self.line}, column {start_column}"
            )

        self._emit(KEYWORDS[found], found, start_column)

        for _ in found:
            self._advance()

    def _handle_number(self) -> None:
        """
        Read a number that starts at the current character: whole, or with
        a fraction.

        Raises:
            SyntaxError: when what was read is not a number
        """
        # Stash where it starts.
        start_position:int = self.position
        start_column:int = self.column

        # Take everything touching it, so "12ab" is not two good tokens.
        self._skip_word()
        type_:TokenType = TokenType.NUMBER

        # A dot and digits make a fraction.
        if (
            (self._is_at(".")) and
            (self.position + 1 < len(self.source)) and
            (self.source[self.position + 1] in DOT_CANNOT_PRECEDE)
        ):
            self._advance()
            self._skip_word()
            type_ = TokenType.DECIMAL

        text:str = self.source[start_position:self.position]
        shape:re.Pattern[str] = WHOLE_NUMBER

        if (type_ == TokenType.DECIMAL):
            shape = DECIMAL_NUMBER

        if ((shape.fullmatch(text) is None) or (self._is_at("."))):
            raise SyntaxError(
                f"Not a number: {text!r} at " +
                f"line {self.line}, column {start_column}"
            )

        # The spelling is kept, as it says which base to print in.
        self._emit(type_, text, start_column)

    def _handle_string(self) -> None:
        """
        Read a string that starts at the current character.

        Raises:
            SyntaxError: when it is not closed on its line or has a backslash
        """
        # Stash where it starts, then step inside.
        start_position:int = self.position
        start_column:int = self.column
        self._advance()

        # Find whatever stops it.
        while (
            (self.position < len(self.source)) and
            (self.current_symbol not in STRING_STOPS)
        ):
            self._advance()

        # Only a quote may stop it.
        if (not self._is_at("\"")):
            raise SyntaxError(
                "Expected a closing quote, with no escapes before it, at " +
                f"line {self.line}, column {self.column}"
            )

        self._advance()
        text:str = self.source[start_position:self.position]

        # The quotes are source text too, so they stay.
        self._emit(TokenType.STRING, text, start_column)

    def _handle_doc(self) -> None:
        """
        Read a doc comment, which starts with three quotes at the current
        character and ends at the next three. It may span lines, as the
        text in it is raw: nothing is an escape, so a backslash is refused,
        as it is in a string.

        Raises:
            SyntaxError: when it is never closed or has a backslash
        """
        start_position:int = self.position
        start_line:int = self.line
        start_column:int = self.column

        for _ in DOC_QUOTES:
            self._advance()

        while (
            (self.position < len(self.source)) and
            (not self.source.startswith(DOC_QUOTES, self.position))
        ):
            if (self.current_symbol == "\\"):
                raise SyntaxError(
                    "Expected no escapes in a doc comment, at " +
                    f"line {self.line}, column {self.column}"
                )

            self._advance()

        if (self.position >= len(self.source)):
            raise SyntaxError(
                "A doc comment opened at " +
                f"line {start_line}, column {start_column} is never closed"
            )

        for _ in DOC_QUOTES:
            self._advance()

        # It is one token, at the line it starts on, and what follows it on
        # its last line is on a line that now holds something.
        self.stream.append(Token(
            TokenType.DOC,
            value=self.source[start_position:self.position],
            line=start_line,
            column=start_column,
        ))
        self.line_has_token = True

    def _handle_newline(self) -> None:
        """
        Read a line break.

        Raises:
            SyntaxError: when the next line is indented with a tab
            ValueError: when the next line dedents to no earlier indent
        """
        # Inside brackets a break is only space. Anywhere else it ends the
        # line, and the next one's indentation counts.
        if (self.bracket_depth > 0):
            self._advance()
        else:
            self._end_line()
            self._advance()
            self._start_line()

    def _end_line(self) -> None:
        """
        Emit the NEWLINE that ends a line, if the line held anything.
        """
        # A line that held nothing is not a line, as far as a parser cares.
        if (self.line_has_token):
            self.stream.append(
                Token(
                    TokenType.NEWLINE,
                    value="\n",
                    line=self.line,
                    column=self.column,
                )
            )
            self.line_has_token = False

    def _start_line(self) -> None:
        """
        Read the indentation that starts a line, and act on it unless the
        line turns out to hold nothing.

        Raises:
            SyntaxError: when the indentation uses a tab
            ValueError: when a dedent matches no earlier indent
        """
        # Count the spaces the line starts with.
        self.current_indent = 0

        while (
            (self.position < len(self.source)) and
            (self.current_symbol == " ")
        ):
            self.current_indent += 1
            self._advance()

        # Only a line with something on it can indent or dedent.
        if (self.position < len(self.source)):
            if (self.current_symbol == "\t"):
                raise SyntaxError(
                    "Tabs are not allowed! See: " +
                    f"ln {self.line}, col {self.column}"
                )

            if (self.current_symbol not in NOTHING_ON_LINE):
                self._handle_indent()

    def _handle_indent(self) -> None:
        """
        Compare this line's indentation to the open ones, and emit INDENT
        or a DEDENT for each level left.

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

        # Less in closes levels until it is not less any more.
        while (self.current_indent < self.indent_stack[-1]):
            self._close_level(column=1)

        # It now has to equal a level that was open, or it matches nothing.
        if (self.current_indent != self.indent_stack[-1]):
            raise ValueError(
                "Dedent did not match any previous indent at " +
                f"line {self.line}!"
            )

    def _close_level(self, column:int) -> None:
        """
        Close the innermost level of indentation with a DEDENT.

        Args:
            column: the column to report the DEDENT at
        """
        # The value is the level closed, so a body can know its own end.
        self.stream.append(
            Token(
                TokenType.DEDENT,
                value=str(self.indent_stack.pop()),
                line=self.line,
                column=column,
            )
        )

    def _finish(self) -> None:
        """
        Emit what the end of the source owes.

        Raises:
            SyntaxError: when a bracket is still open
        """
        # An open bracket means the last line never ended.
        if (self.bracket_depth > 0):
            raise SyntaxError(
                f"A bracket is still open at the end, line {self.line}"
            )

        # End the last line, then every level still open.
        self._end_line()

        while (len(self.indent_stack) > 1):
            self._close_level(column=self.column)

        # Staple on the end of file. We had to have reached it.
        self.stream.append(
            Token(
                TokenType.EOF,
                value="EOF",
                line=self.line,
                column=self.column,
            )
        )

    def _skip_comment(self) -> None:
        """
        Skip a comment, up to but not over the line break that ends it.
        """
        # The break is left, as it may have a line to end.
        while (
            (self.position < len(self.source)) and
            (self.current_symbol != "\n")
        ):
            self._advance()

    def _skip_word(self) -> None:
        """
        Skip every character that could carry on a name.
        """
        # A character can carry a name on if it is valid after a first one.
        while (
            (self.position < len(self.source)) and
            (f"_{self.current_symbol}".isidentifier())
        ):
            self._advance()

    def _skip_whitespace(self) -> None:
        """
        Skip spaces that are not indentation.
        """
        # Only spaces are skipped, as a tab is an error.
        while (
            (self.position < len(self.source)) and
            (self.current_symbol == " ")
        ):
            self._advance()

def is_name(word:str) -> bool:
    """
    Say whether a word would lex as one identifier, as it stands.

    Anything that builds a tree without text uses this, so that whatever is
    printed from the tree can be read again.

    Args:
        word: the word

    Returns:
        True if it is a name, False if it is not or is a keyword
    """
    ret:bool = (
        (word.isidentifier()) and
        ((word[:1].isalpha()) or (word[:1] == "_")) and
        (unicodedata.is_normalized(NAME_FORM, word)) and
        (KEYWORDS.get(word, TokenType.IDENTIFIER) == TokenType.IDENTIFIER)
    )

    return ret
