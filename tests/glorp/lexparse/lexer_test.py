"""
Tests for the glorp lexer.
"""

import io
import keyword
import tokenize

import pytest

from ... import context

lexparse = context.glorp.lexparse

Lexer = lexparse.lexer.Lexer

Token = lexparse.token.Token
TokenType = lexparse.token.TokenType

def types_of(source:str) -> list[TokenType]:
    """
    Lex some source and give just the types of its tokens.

    Args:
        source: the program text

    Returns:
        the types, in order
    """
    ret:list[TokenType] = [token.type for token in Lexer().tokenize(source)]

    return ret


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
        Token(TokenType.NEWLINE, "\n"),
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

def test_the_end_of_a_file_does_not_change_its_tokens() -> None:
    """
    Checks that a last line ends the same with a newline, spaces, blank
    lines or nothing after it.
    """
    # The plain form, with nothing after the last line.
    plain:str = "def a():\n    b()"
    expected:list[TokenType] = types_of(plain)

    # Every way of ending it.
    for ending in ("\n", " ", "  \n", "\n\n", "\n    ", "\n  \n "):
        assert (types_of(plain + ending) == expected)

def test_a_file_of_nothing_but_space_is_only_the_end() -> None:
    """
    Checks that blank source lexes to EOF alone.
    """
    for source in ("", " ", "\n", "  \n\n  "):
        assert (types_of(source) == [TokenType.EOF])

def test_each_level_left_gets_its_own_dedent() -> None:
    """
    Checks that leaving two levels at once gives two DEDENT tokens, each
    holding the level it closes.
    """
    # Go two levels in, then all the way out.
    result:list[Token] = Lexer().tokenize("a\n  b\n    c\nd")
    closed:list[str] = []

    # Collect what each dedent closed.
    for token in result:
        if (token.type == TokenType.DEDENT):
            closed.append(token.value)

    assert (closed == ["4", "2"])

def test_a_dedent_to_no_open_level_is_refused() -> None:
    """
    Checks that coming out to a column nothing opened is an error.
    """
    with pytest.raises(ValueError):
        types_of("a\n    b\n  c")

def test_blank_lines_change_nothing() -> None:
    """
    Checks that blank lines, however many and however indented, add no
    tokens.
    """
    # More blank lines than Python will nest calls.
    blank:str = "\n" * 5000

    assert (
        types_of(f"\ndef a():\n{blank}  \n    b()") ==
        types_of("def a():\n    b()")
    )

def test_windows_line_endings() -> None:
    """
    Checks that CRLF source lexes as LF source does.
    """
    assert (
        types_of("def a():\r\n    b()\r\n") ==
        types_of("def a():\n    b()\n")
    )

def test_lines_join_inside_brackets() -> None:
    """
    Checks that a line break inside brackets is not layout, as in Python.
    """
    assert (
        types_of("def a():\n    b(\n\n  )\n") ==
        types_of("def a():\n    b()\n")
    )

def test_brackets_have_to_balance() -> None:
    """
    Checks that a bracket left open, or closed twice, is an error.
    """
    for source in ("a(", "a(\n", "a())"):
        with pytest.raises(SyntaxError):
            types_of(source)

def test_tokens_know_their_line() -> None:
    """
    Checks that lines are still counted across blank and joined lines.
    """
    result:list[Token] = Lexer().tokenize("a\n\nb(\n)\nc")
    lines:dict[str, int] = {}

    # Note where each name was found.
    for token in result:
        if (token.type == TokenType.IDENTIFIER):
            lines[token.value] = token.line

    assert (lines == {"a": 1, "b": 3, "c": 5})

def test_every_python_keyword_is_a_keyword() -> None:
    """
    Checks that no word Python reserves can pass as a name. "return" once
    could, and so parsed as a call to a function of that name.
    """
    for word in keyword.kwlist:
        assert (types_of(word)[0] != TokenType.IDENTIFIER)

def test_comments_change_nothing() -> None:
    """
    Checks that a comment makes no tokens, and that one on a line of its
    own neither indents nor dedents, wherever it starts.
    """
    # The same program, with comments in every place one can be.
    commented:str = (
        "# first" + "\n" +
        "def a():  # after a colon" + "\n" +
        "# out at the margin, inside the body" + "\n" +
        "        # too far in, with\ta tab and ( a bracket" + "\n" +
        "    b(  # inside brackets )" + "\n" +
        "    )" + "\n" +
        "  # at a level nothing opened" + "\n" +
        "# last, with no newline"
    )

    assert (types_of(commented) == types_of("def a():\n    b()"))

def test_a_lone_carriage_return_is_refused() -> None:
    """
    Checks that a CR with no LF is an error, even in a comment. Python ends
    a line at one, so skipping it would hide code.
    """
    with pytest.raises(SyntaxError):
        types_of("def a():\n    b()  # comment\r    c()")

def spellings_by_python(source:str) -> list[str]:
    """
    Lex some source with Python's own tokenizer, keeping what glorp keeps.

    Args:
        source: the program text

    Returns:
        each token's spelling, or the name of its type for layout
    """
    ret:list[str] = []

    # Comments and breaks inside brackets are not tokens to glorp.
    for token in tokenize.generate_tokens(io.StringIO(source).readline):
        match token.type:
            case tokenize.NEWLINE | tokenize.INDENT | tokenize.DEDENT:
                ret.append(tokenize.tok_name[token.type])
            case tokenize.ENDMARKER:
                ret.append("EOF")
            case tokenize.COMMENT | tokenize.NL:
                pass
            case _:
                ret.append(token.string)

    return ret

def spellings_by_glorp(source:str) -> list[str]:
    """
    Lex some source with glorp, in the same shape as spellings_by_python.

    Args:
        source: the program text

    Returns:
        each token's spelling, or the name of its type for layout
    """
    ret:list[str] = []

    # Layout has no spelling worth comparing, so it goes by name.
    for token in Lexer().tokenize(source):
        match token.type:
            case (
                TokenType.NEWLINE |
                TokenType.INDENT |
                TokenType.DEDENT |
                TokenType.EOF
            ):
                ret.append(token.type.name)
            case _:
                ret.append(token.value)

    return ret

def test_mips_step_2_text_lexes_as_python_lexes_it() -> None:
    """
    Checks that machine level MIPS text, as docs/internals/tree-and-passes.md
    writes it, gives the tokens Python gives.
    """
    source:str = (
        "def count_up():" + "\n" +
        "    asm.lui(reg.t0, carried_high(game.counter))" + "\n" +
        "    asm.lw(reg.t1, offset(low(game.counter), reg.t0))" + "\n" +
        "    asm.sll(reg.zero, reg.zero, 0)" + "\n" +
        "    asm.addiu(reg.sp, reg.sp, -24)  # make a frame" + "\n" +
        "    asm.jr(reg.ra)" + "\n" +
        "    asm.sw(" + "\n" +
        "        reg.t1," + "\n" +
        "        offset(low(game.counter), reg.t0)," + "\n" +
        "    )" + "\n"
    )

    assert (spellings_by_glorp(source) == spellings_by_python(source))

def test_65816_step_2_text_lexes_as_python_lexes_it() -> None:
    """
    Checks that machine level 65816 text, as docs/internals/tree-and-passes.md
    writes it, gives the tokens Python gives.
    """
    source:str = (
        "def wait_for_pad():" + "\n" +
        "    asm.sep(imm8(0x20))" + "\n" +
        "    label wait" + "\n" +
        "    asm.lda(absolute(hardware.hvbjoy))" + "\n" +
        "    asm.and_(imm8(0b0000_0001))" + "\n" +
        "    asm.bne(relative(\"wait\"))" + "\n" +
        "    asm.rts()" + "\n"
    )

    assert (spellings_by_glorp(source) == spellings_by_python(source))

def test_whole_numbers() -> None:
    """
    Checks every way of writing a whole number, and that each keeps its
    spelling, so that printing can give back the base it was written in.
    """
    for source in ("0", "00", "24", "1_000", "0x7E", "0X7e", "0b10", "0o17"):
        result:list[Token] = Lexer().tokenize(source)

        assert (result[0].type == TokenType.NUMBER)
        assert (result[0].value == source)

def test_what_is_not_a_number_is_refused() -> None:
    """
    Checks that malformed numbers, and floats Python has that glorp has
    not, are errors, and are never split into tokens that are each fine
    alone.
    """
    for source in (
        "012", "0x", "12ab", "1__0", "1_", "1.", ".5", "1.5e3", "0x1.5",
        "01.5", "1._5", "1.5_", "1.5.5",
    ):
        with pytest.raises(SyntaxError):
            types_of(source)

def test_numbers_with_a_fraction() -> None:
    """
    Checks that a number with digits each side of its dot is one token,
    keeping its spelling.
    """
    for source in ("1.5", "0.25", "1_000.000_1"):
        result:list[Token] = Lexer().tokenize(source)

        assert (result[0].type == TokenType.DECIMAL)
        assert (result[0].value == source)

def test_a_string_keeps_its_source_text() -> None:
    """
    Checks that a string is one token, quotes included, and that what looks
    like a comment or bracket inside one is only text.
    """
    result:list[Token] = Lexer().tokenize("\"a # (b\"")

    assert (result[0].type == TokenType.STRING)
    assert (result[0].value == "\"a # (b\"")

def test_strings_glorp_does_not_have_are_refused() -> None:
    """
    Checks that open strings, escapes and prefixes are errors, where they
    could have been misread as simpler tokens.
    """
    # Open, open across a line, an escape, a prefix.
    cases:list[str] = [
        "\"open",
        "\"open\nnext\"",
        "\"a\\n\"",
        "f\"text\"",
    ]

    for source in cases:
        with pytest.raises(SyntaxError):
            types_of(source)

def test_words_spelled_like_token_types_are_identifiers() -> None:
    """
    Checks that "number" and "string" are names, though token types are
    called that.
    """
    for word in ("number", "string", "identifier"):
        assert (types_of(word)[0] == TokenType.IDENTIFIER)

def test_dots_in_a_row_are_dots() -> None:
    """
    Checks that dots in a row are each a dot, as a relative import starts
    with them, and that a dot before a digit, a float, is still refused.
    """
    assert types_of("...")[0:3] == [TokenType.DOT] * 3

    with pytest.raises(SyntaxError, match="Floats"):
        types_of("a.5")

def test_a_bad_name_reports_its_column() -> None:
    """
    Checks that a bad name is reported at its column, and not at its
    position in the whole source.
    """
    # U+037A is a letter that cannot start a name.
    with pytest.raises(SyntaxError, match="line 2, column 3"):
        types_of("a\nb \u037a")

def test_a_null_is_refused() -> None:
    """
    Checks that a NUL is an error even in a comment or string, as it is to
    Python.
    """
    for source in ("# a\x00b", "\"a\x00b\""):
        with pytest.raises(SyntaxError):
            types_of(source)

def test_names_python_would_respell_are_refused() -> None:
    """
    Checks that a name which is not in NFKC is an error, as Python would
    read it as another name.
    """
    # A ligature, a fullwidth keyword, a micro sign, a split accent.
    for source in ("\ufb01ll", "\uff44ef", "\u00b5", "cafe\u0301"):
        with pytest.raises(SyntaxError):
            types_of(source)

    assert (types_of("caf\u00e9")[0] == TokenType.IDENTIFIER)

def test_plus_is_a_token() -> None:
    """
    Checks that "+" lexes, as an addend is written with it.
    """
    assert (types_of("a + 4")[1] == TokenType.PLUS)

def test_brackets_nest_only_so_far() -> None:
    """
    Checks that nesting has a limit, so that whatever walks a tree one call
    per level cannot run out of stack.
    """
    deepest:int = lexparse.lexer.DEEPEST_BRACKETS

    assert (len(types_of(("(" * deepest) + (")" * deepest))) > 0)

    with pytest.raises(SyntaxError):
        types_of(("(" * (deepest + 1)) + (")" * (deepest + 1)))

def test_star_and_slash_are_tokens_between_values() -> None:
    """
    Checks that "*" and "/" lex, as a product and a quotient are written
    with them, and that Python's other spellings of them, which glorp has
    not, are refused whole.
    """
    assert (types_of("a * b")[1] == TokenType.STAR)
    assert (types_of("a / b")[1] == TokenType.SLASH)

    for source in ("a // b", "a /= b", "a //= b", "a *= b", "a ** b"):
        with pytest.raises(SyntaxError, match="is not in the language"):
            types_of(source)
