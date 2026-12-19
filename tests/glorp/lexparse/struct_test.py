"""
Tests for structs in the language: how they lex, parse and print, and how
the tree keeps them.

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


SOURCE:str = lines(
    "@size(8)",
    "class Gizmo:",
    f"    {QUOTES}",
    "    A made up gizmo.",
    f"    {QUOTES}",
    "    spin:UInt8 = 3",
    f"    {QUOTES}",
    "    How fast.",
    f"    {QUOTES}",
    "    wobble:UFixed16F8 = 0x100",
    "    spare:Pad(2)",
    "    @reserved",
    "    gap:Pad(3)",
    "",
    "class Widget(Gizmo):",
    "    @pack_into(spare, 1)",
    "    tick:UInt8",
    "    @pack_into(spare)",
    "    tock:UInt8",
    "    extra:Int16 = -2",
)
"""
A struct with a doc comment, a pad that is reserved, and a child that packs.
"""


def test_struct_is_refused_for_class() -> None:
    """
    The old word is still a word of its own, and says what is written now.
    """
    with pytest.raises(ValueError, match="now written class"):
        parse("struct Box:\n    a:UInt8\n")


def test_a_struct_reads_with_its_fields_and_docs() -> None:
    """
    The name, the size it says, each field's type and value, and the doc
    comments of the struct and of a field.
    """
    tree:ast.AST = parse(SOURCE)
    gizmo:ast.ASTClass = tree.structs[0]
    spin:ast.ASTField = gizmo.fields[0]

    assert ([each.name for each in tree.structs] == ["Gizmo", "Widget"])
    assert (isinstance(gizmo.size, ast.ASTNumber))
    assert (gizmo.size.value == 8)
    assert (gizmo.doc == "A made up gizmo.")
    assert ([each.name for each in gizmo.fields] == [
        "spin", "wobble", "spare", "gap",
    ])
    assert (spin.type == "UInt8")
    assert (spin.doc == "How fast.")
    assert (isinstance(spin.default, ast.ASTNumber))
    assert (spin.default.value == 3)
    assert (gizmo.fields[1].doc is None)


def test_a_pad_has_a_length_and_may_be_reserved() -> None:
    """
    Pad(n) is a type with a length of its own, and @reserved is of the
    field after it.
    """
    gizmo:ast.ASTClass = parse(SOURCE).structs[0]
    spare:ast.ASTField = gizmo.fields[2]
    gap:ast.ASTField = gizmo.fields[3]

    assert (spare.type == "Pad")
    assert (isinstance(spare.length, ast.ASTNumber))
    assert (spare.length.value == 2)
    assert (not spare.reserved)
    assert (gap.reserved)


def test_a_child_names_its_parent_and_packs_fields() -> None:
    """
    pack_into says the pad, and optionally how far into it.
    """
    widget:ast.ASTClass = parse(SOURCE).structs[1]
    tick:ast.ASTField = widget.fields[0]
    tock:ast.ASTField = widget.fields[1]

    assert (widget.parent == "Gizmo")
    assert (widget.size is None)
    assert (tick.pack_into == "spare")
    assert (isinstance(tick.offset, ast.ASTNumber))
    assert (tick.offset.value == 1)
    assert (tock.pack_into == "spare")
    assert (tock.offset is None)
    assert (widget.fields[2].pack_into is None)


def test_a_struct_prints_and_reads_back_the_same() -> None:
    """
    Printing is the one layout; reading it back means the same, and
    printing that gives the same text.
    """
    tree:ast.AST = parse(SOURCE)
    text:str = printed(tree)
    again:ast.AST = parse(text)

    assert (again.meaning() == tree.meaning())
    assert (printed(again) == text)
    assert (text == SOURCE)


def test_a_struct_prints_between_the_constants_and_the_functions() -> None:
    """
    One blank line goes between each part.
    """
    source:str = lines(
        "@constant()",
        "TOTAL = 2",
        "",
        "class Box:",
        "    side:UInt8",
        "",
        "def a():",
        "    asm.jr(reg.ra)",
    )

    assert (printed(parse(source)) == source)


def test_a_doc_comment_alone_is_a_struct_with_no_fields() -> None:
    """
    It has a doc and nothing else, and prints so.
    """
    source:str = lines(
        "class Empty:",
        f"    {QUOTES}",
        "    Nothing yet.",
        f"    {QUOTES}",
    )
    tree:ast.AST = parse(source)

    assert (tree.structs[0].fields == [])
    assert (printed(tree) == source)


def test_a_doc_comment_is_not_part_of_what_a_struct_means() -> None:
    """
    Two structs that differ in docs alone mean the same.
    """
    with_doc:ast.AST = parse(lines(
        "class Box:",
        f"    {QUOTES}",
        "    A box.",
        f"    {QUOTES}",
        "    side:UInt8",
        f"    {QUOTES}",
        "    One side.",
        f"    {QUOTES}",
    ))
    without:ast.AST = parse(lines("class Box:", "    side:UInt8"))

    assert (with_doc.meaning() == without.meaning())


def test_a_length_value_and_offset_are_worked_out() -> None:
    """
    Each may be arithmetic or a constant's name.
    """
    tree:ast.AST = parse(lines(
        "class Box:",
        "    a:Pad(WIDTH << 1)",
        "class Crate(Box):",
        "    @pack_into(a, WIDTH + 1)",
        "    b:UInt8 = LOW | 4",
    ))
    crate:ast.ASTClass = tree.structs[1]

    assert (isinstance(tree.structs[0].fields[0].length, ast.ASTNode))
    assert (isinstance(crate.fields[0].offset, ast.ASTNode))
    assert (printed(tree) == lines(
        "class Box:",
        "    a:Pad(WIDTH << 1)",
        "",
        "class Crate(Box):",
        "    @pack_into(a, WIDTH + 1)",
        "    b:UInt8 = LOW | 4",
    ))


def test_a_module_doc_may_not_come_after_a_struct() -> None:
    """
    A struct is something, so the module's doc comment is too late.
    """
    source:str = lines(
        "class Box:",
        "    side:UInt8",
        f"{QUOTES}",
        "Late.",
        f"{QUOTES}",
    )

    with pytest.raises(ValueError, match="first thing"):
        parse(source)


@pytest.mark.parametrize(
    "source, message",
    [
        (["class box:", "    a:UInt8"], "no class name"),
        (["class BOX:", "    a:UInt8"], "no class name"),
        (["class Box_A:", "    a:UInt8"], "no class name"),
        (["class Box(Box):", "    a:UInt8"], "its own parent"),
        (["class Box:", "    A:UInt8"], "no field name"),
        (["class Box:", "    a:float"], "no type of field"),
        (["class Box:", "    a:Str"], "no type of field"),
        (["class Box:", "    a:UInt8", "    a:UInt8"], "twice"),
        (["class Box:", "    a:Pad"], "Expected symbol of type .LPAREN"),
        (["class Box:", "    a:Pad()"], "RPAREN|number"),
        (["class Box:", "    a:Pad(2) = 1"], "holds no value"),
        (["class Box:", "    a:UInt8(2)"], "Expected symbol of type .NEWLINE"),
        (["class Box:", "    @reserved", "    a:UInt8"], "only a Pad"),
        (
            ["class Box:", "    @pack_into(x)", "    a:Pad(1)"],
            "is not packed",
        ),
        (
            [
                "class Box:",
                "    @pack_into(x)",
                "    @pack_into(y)",
                "    a:UInt8",
            ],
            "no decorator of a field",
        ),
        (
            ["class Box:", "    @inline", "    a:UInt8"],
            "no decorator of a field",
        ),
        (
            ["class Box:", "    @reserved", "    @reserved", "    a:Pad(1)"],
            "no decorator of a field",
        ),
        (["@inline", "class Box:", "    a:UInt8"], "of a function"),
        (["@size(1)", "def a():", "    asm.jr(reg.ra)"], "of a struct"),
        (["@size(1)", "@size(2)", "class Box:", "    a:UInt8"], "twice"),
        (["class Box:", "    a:UInt8", "    pass"], "Expected symbol"),
        (["class Box:", "    a:UInt8 = 1 + \"x\""], "with no quotes"),
        (
            [
                "class Box:",
                "    a:UInt8",
                f"    {QUOTES}",
                "    One.",
                f"    {QUOTES}",
                f"    {QUOTES}",
                "    Two.",
                f"    {QUOTES}",
            ],
            "first thing in a struct",
        ),
        (["class Box:"], "Expected symbol of type .INDENT"),
    ],
)
def test_a_struct_that_is_not_shaped_so_is_refused(
    source:list[str],
    message:str,
) -> None:
    """
    Each says what is wrong.

    Args:
        source: the lines
        message: part of what the error says
    """
    with pytest.raises(ValueError, match=message):
        parse(lines(*source))


def test_an_error_in_a_field_says_its_line() -> None:
    """
    The line is of the field, not the struct.
    """
    source:str = lines("class Box:", "    a:UInt8", "    b:float")

    with pytest.raises(ValueError, match="line 3"):
        parse(source)


def test_a_field_that_is_built_wrongly_is_refused() -> None:
    """
    The text cannot say these, but a tree built by hand could.
    """
    length:ast.ASTNumber = ast.ASTNumber(2)

    with pytest.raises(ValueError, match="has a length"):
        ast.ASTField("a", "Pad")

    with pytest.raises(ValueError, match="has no length"):
        ast.ASTField("a", "UInt8", length=length)

    with pytest.raises(ValueError, match="no pad to be in"):
        ast.ASTField("a", "UInt8", offset=length)

    with pytest.raises(ValueError, match="no type of field"):
        ast.ASTField("a", "Str")

    assert (ast.ASTField("a", "Pad", length=length).length is length)


def test_how_many_bytes_a_type_takes() -> None:
    """
    Integers by their bits, fixed point by the integer that holds it, bool
    and char by one, and what is no type of field by none.
    """
    assert (ast.field_bytes("UInt8") == 1)
    assert (ast.field_bytes("Int16") == 2)
    assert (ast.field_bytes("UInt32") == 4)
    assert (ast.field_bytes("UFixed32F8") == 4)
    assert (ast.field_bytes("Fixed16F4") == 2)
    assert (ast.field_bytes("Bool") == 1)
    assert (ast.field_bytes("Char") == 1)
    assert (ast.field_bytes("Str") is None)
    assert (ast.field_bytes("UFixed16F17") is None)

def test_array_fields_print_as_they_were_written() -> None:
    """
    Checks that lengths, empty lengths, fills and nested lists round trip.
    """
    text:str = (
        "class Box:\n"
        "    a:UInt8[3] = [1, 2, 3]\n"
        "    b:UInt16[2][2] = [[1, 2], [3, 4]]\n"
        "    c:UInt8[4] = 7\n"
        "    d:UInt8[] = [9, 8]\n"
    )
    tree:ast.AST = lexparse.Parser().parse(Lexer().tokenize(text))

    assert (lexparse.Printer().print_tree(tree) == text)
    assert (tree.structs[0].fields[0].dims[0].value == 3)
    assert (tree.structs[0].fields[3].dims == [None])

    again:ast.AST = lexparse.Parser().parse(
        Lexer().tokenize(lexparse.Printer().print_tree(tree))
    )

    assert (again.meaning() == tree.meaning())

def test_a_list_may_trail_a_comma_and_run_over_lines() -> None:
    """
    Checks that a list is read as Python reads one.
    """
    tree:ast.AST = lexparse.Parser().parse(Lexer().tokenize(
        "class Box:\n"
        "    a:UInt8[3] = [\n"
        "        1,\n"
        "        2,\n"
        "        3,\n"
        "    ]\n"
    ))

    assert (len(tree.structs[0].fields[0].default.elements) == 3)

def test_a_field_of_another_struct_prints_as_written() -> None:
    """
    Checks that a field typed as a struct, singly or in arrays, round trips.
    """
    text:str = (
        "class Voice:\n"
        "    pitch:UInt16\n"
        "\n"
        "class Channel:\n"
        "    main:Voice\n"
        "    backing:Voice[2]\n"
        "    grid:Voice[2][3]\n"
    )
    tree:ast.AST = lexparse.Parser().parse(Lexer().tokenize(text))

    assert (lexparse.Printer().print_tree(tree) == text)
    assert (tree.structs[1].fields[0].type == "Voice")
    assert (len(tree.structs[1].fields[2].dims) == 2)

def test_a_type_of_a_field_is_a_struct_name_or_one_of_the_languages() -> None:
    """
    Checks that a name that could be a struct's is taken, and the language's
    own text types and a name no struct could have are not.
    """
    assert (ast.is_struct_type("Voice"))
    assert (ast.is_struct_type("NoiseChannel"))
    assert (not ast.is_struct_type("Str"))
    assert (not ast.is_struct_type("Char"))
    assert (not ast.is_struct_type("Bool"))
    assert (not ast.is_struct_type("Pad"))
    assert (not ast.is_struct_type("UFixed16F8"))
    assert (not ast.is_struct_type("voice"))
