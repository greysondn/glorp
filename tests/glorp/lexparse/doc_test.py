"""
Tests for doc comments: how they lex, parse and print, and how the tree
keeps them. A doc comment is a triple quoted string, the first thing in a
module or a function.

Every name and word is invented.
"""

import pytest

from ... import context

glorp = context.glorp
lexparse = glorp.lexparse

ast = lexparse.ast
Lexer = lexparse.lexer.Lexer
TokenType = lexparse.token.TokenType

QUOTES:str = "\"\"\""
"""
Three quotes, which the tests' own text cannot hold without a backslash.
"""


def parse(source:str) -> ast.AST:
    """
    Lex and parse source whose functions are for the MIPS I.

    Args:
        source: the program text

    Returns:
        the tree
    """
    ret:ast.AST = lexparse.Parser().parse(
        Lexer().tokenize(source),
        namespace="main",
        main_isa="mips_i",
    )

    return ret


def printed(tree:ast.AST) -> str:
    """
    Print a tree.

    Args:
        tree: the tree

    Returns:
        its text
    """
    ret:str = lexparse.Printer().print_tree(tree)

    return ret


def lines(*rows:str) -> str:
    """
    Join rows into text, each with its line break.

    Args:
        rows: the lines

    Returns:
        the text
    """
    ret:str = "".join(f"{row}\n" for row in rows)

    return ret


def test_a_doc_comment_is_one_token_that_keeps_its_quotes() -> None:
    """
    It spans lines, starts where it opens, and the line after it is read
    as usual.
    """
    source:str = lines(
        f"{QUOTES}",
        "  Two lines.",
        f"{QUOTES}",
        "def a():",
        "    asm.jr(reg.ra)",
    )
    tokens:list[lexparse.token.Token] = Lexer().tokenize(source)

    assert (tokens[0].type == TokenType.DOC)
    assert (tokens[0].value == f"{QUOTES}\n  Two lines.\n{QUOTES}")
    assert (tokens[0].line == 1)
    assert (tokens[0].column == 1)
    assert (tokens[1].type == TokenType.NEWLINE)
    assert (tokens[2].type == TokenType.DEF)
    assert (tokens[2].line == 4)


def test_what_is_inside_a_doc_comment_is_only_text() -> None:
    """
    Comments, brackets, single quotes, pairs of quotes and indentation
    inside it do nothing.
    """
    body:str = "# (a \" b \"\" c\n        less\n  more"
    tokens:list[lexparse.token.Token] = Lexer().tokenize(
        f"{QUOTES}{body}{QUOTES}\n"
    )

    assert ([token.type for token in tokens] == [
        TokenType.DOC, TokenType.NEWLINE, TokenType.EOF,
    ])
    assert (tokens[0].value == f"{QUOTES}{body}{QUOTES}")


def test_a_doc_comment_never_closed_or_with_an_escape_is_refused() -> None:
    """
    Raw text has no escapes, so a backslash is an error, as it is in a
    string.
    """
    for source in (
        f"{QUOTES}open\n",
        f"{QUOTES}a \\n b{QUOTES}\n",
        f"{QUOTES}",
    ):
        with pytest.raises(SyntaxError):
            Lexer().tokenize(source)


def test_a_doc_comment_closes_at_the_first_three_quotes() -> None:
    """
    A fourth quote is not part of it, so it opens a string that is open.
    """
    with pytest.raises(SyntaxError):
        Lexer().tokenize(f"{QUOTES}a{QUOTES}\"\n")


def test_an_empty_string_is_still_a_string() -> None:
    """
    Two quotes, with space between them and a third, are strings.
    """
    tokens:list[lexparse.token.Token] = Lexer().tokenize("\"\" \"x\"\n")

    assert (
        [token.type for token in tokens][:2] ==
        [TokenType.STRING, TokenType.STRING]
    )


def test_a_function_keeps_its_doc_comment_cleaned() -> None:
    """
    The text is dedented, its blank first and last lines dropped, and the
    body is what follows.
    """
    tree:ast.AST = parse(lines(
        "def a():",
        f"    {QUOTES}",
        "    Summary.",
        "",
        "    Args:",
        "        x: a thing",
        f"    {QUOTES}",
        "    asm.jr(reg.ra)",
    ))

    assert (tree.body[0].doc == "Summary.\n\nArgs:\n    x: a thing")
    assert (len(tree.body[0].body) == 1)
    assert (tree.doc is None)


def test_any_layout_gives_the_same_doc() -> None:
    """
    One line, text on the opening line, and over-indented text all clean
    to the same thing.
    """
    layouts:list[list[str]] = [
        [f"    {QUOTES}Summary.{QUOTES}"],
        [f"    {QUOTES}Summary.", f"    {QUOTES}"],
        [f"    {QUOTES}", "          Summary.   ", f"    {QUOTES}"],
    ]

    for layout in layouts:
        tree:ast.AST = parse(lines("def a():", *layout, "    asm.jr(reg.ra)"))

        assert (tree.body[0].doc == "Summary.")


def test_a_module_keeps_its_doc_comment() -> None:
    """
    First in the file, before the imports, and the functions follow.
    """
    tree:ast.AST = parse(lines(
        f"{QUOTES}",
        "What this file is.",
        f"{QUOTES}",
        "",
        "def a():",
        "    asm.jr(reg.ra)",
    ))

    assert (tree.doc == "What this file is.")
    assert (tree.body[0].doc is None)
    assert (len(tree.body) == 1)


def test_a_function_of_only_a_doc_comment_has_an_empty_body() -> None:
    """
    It reads back as the same, with no pass.
    """
    source:str = lines(
        "def a():",
        f"    {QUOTES}",
        "    Does nothing.",
        f"    {QUOTES}",
    )
    tree:ast.AST = parse(source)

    assert (tree.body[0].body == [])
    assert (printed(tree) == source)


@pytest.mark.parametrize("source", [
    # Not first in the function.
    lines("def a():", "    asm.jr(reg.ra)", f"    {QUOTES}x{QUOTES}"),
    # In a block that is not a function's.
    lines("def a():", "    if 1:", f"        {QUOTES}x{QUOTES}",
          "        asm.jr(reg.ra)"),
    # Two in a function.
    lines("def a():", f"    {QUOTES}x{QUOTES}", f"    {QUOTES}y{QUOTES}"),
    # After the module's first thing.
    lines("def a():", "    asm.jr(reg.ra)", f"{QUOTES}x{QUOTES}"),
    # Two on a module.
    lines(f"{QUOTES}x{QUOTES}", f"{QUOTES}y{QUOTES}"),
    # Nothing in it.
    lines("def a():", f"    {QUOTES}   {QUOTES}", "    asm.jr(reg.ra)"),
])
def test_a_doc_comment_anywhere_else_is_refused(source:str) -> None:
    """
    It has to be the first thing in a module or a function, once, and say
    something.

    Args:
        source: the text
    """
    with pytest.raises(ValueError):
        parse(source)


def test_a_doc_comment_after_an_import_is_refused() -> None:
    """
    A module's doc comment is before everything.
    """
    with pytest.raises(ValueError, match="first thing"):
        parse(lines("import a.b", f"{QUOTES}x{QUOTES}"))


def test_the_printer_makes_one_layout() -> None:
    """
    Quotes on lines of their own, the text between at the body's indent, a
    blank line with nothing on it, and a blank line after a module's.
    """
    source:str = lines(
        f"{QUOTES}",
        "The file.",
        f"{QUOTES}",
        "",
        "def a():",
        f"    {QUOTES}",
        "    Summary.",
        "",
        "    Args:",
        "        x: a thing",
        f"    {QUOTES}",
        "    asm.jr(reg.ra)",
    )

    assert (printed(parse(source)) == source)


def test_a_one_line_doc_comment_prints_in_the_one_layout() -> None:
    """
    However it was written.
    """
    tree:ast.AST = parse(lines(
        f"{QUOTES} The file. {QUOTES}",
        "def a():",
        f"    {QUOTES}Summary.{QUOTES}",
        "    asm.jr(reg.ra)",
    ))

    assert (printed(tree) == lines(
        f"{QUOTES}",
        "The file.",
        f"{QUOTES}",
        "",
        "def a():",
        f"    {QUOTES}",
        "    Summary.",
        f"    {QUOTES}",
        "    asm.jr(reg.ra)",
    ))


def test_printing_is_stable() -> None:
    """
    What is printed reads back to the same tree, and prints the same.
    """
    tree:ast.AST = parse(lines(
        f"{QUOTES}A \"quoted\" # word, (and) a \"\" pair.{QUOTES}",
        "def a():",
        f"    {QUOTES}",
        "       odd",
        "         indent",
        "",
        "",
        "       more",
        f"    {QUOTES}",
        "    asm.jr(reg.ra)",
        "def b():",
        "    asm.jr(reg.ra)",
    ))
    first:str = printed(tree)
    again:ast.AST = parse(first)

    assert (printed(again) == first)
    assert (again.doc == tree.doc)
    assert (again.body[0].doc == "odd\n  indent\n\n\nmore")
    assert (again.body[1].doc is None)
    assert ("  \n" not in first)


def test_a_tree_built_without_text_prints_and_reads_back() -> None:
    """
    A doc comment set on nodes is what the text then says.
    """
    tree:ast.AST = ast.AST()
    function:ast.ASTFunctionDef = ast.ASTFunctionDef("a", "main", "mips_i")
    function.add_node(ast.ASTInstruction("mips_i", "jr", [
        ast.ASTRegister("ra"),
    ]))
    function.set_doc("   Summary.\n\n   More.")
    tree.set_doc("File.")
    tree.add_node(function)

    again:ast.AST = parse(printed(tree))

    assert (again.doc == "File.")
    assert (again.body[0].doc == "Summary.\n\nMore.")


def test_a_doc_comment_is_not_part_of_what_a_function_means() -> None:
    """
    Two functions that differ only in their docs mean the same, and so do
    two modules.
    """
    plain:ast.AST = parse(lines("def a():", "    asm.jr(reg.ra)"))
    documented:ast.AST = parse(lines(
        f"{QUOTES}x{QUOTES}",
        "def a():",
        f"    {QUOTES}y{QUOTES}",
        "    asm.jr(reg.ra)",
    ))

    assert (plain.meaning() == documented.meaning())
    assert (plain.body[0].meaning() == documented.body[0].meaning())


def test_a_doc_that_would_not_read_back_is_refused() -> None:
    """
    Nothing, three quotes together, a backslash, a character the lexer
    refuses.
    """
    function:ast.ASTFunctionDef = ast.ASTFunctionDef("a", "main", "mips_i")

    for text in ("", "   \n  ", f"a{QUOTES}b", "a\\b", "a\0b", "a\rb"):
        with pytest.raises(ValueError):
            function.set_doc(text)

    function.set_doc("fine")
    function.set_doc(None)

    assert (function.doc is None)
