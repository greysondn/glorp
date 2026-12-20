"""
Tests for the glorp parser.
"""

import time
from typing import Any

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

def test_only_definitions_are_allowed_at_the_top() -> None:
    """
    Checks that anything outside a definition is refused, with its line.
    Such things used to be dropped without a word.
    """
    # A call first, junk first, a call after, and a first line indented.
    cases:dict[str, int] = {
        "b()":                    1,
        "( ) def a():\n    b()":  1,
        "def a():\n    b()\nc()": 3,
        "  def a():\n    b()":    1,
        "pass":                   1,
    }

    # Each is an error that says where.
    for source, line in cases.items():
        with pytest.raises(ValueError, match=f"line {line},"):
            parse(source)

def test_return_is_not_a_name() -> None:
    """
    Checks that "return" can be neither called nor defined.
    """
    # As a call: it is the statement, and "()" is no value.
    with pytest.raises(ValueError, match="Expected a value"):
        parse("def a():\n    return()")

    # As a name: never allowed.
    with pytest.raises(ValueError):
        parse("def return():\n    b()")

def test_what_is_not_written_yet_says_what_and_where() -> None:
    """
    Checks that the error for an unsupported statement is the to-do list
    the design wants: it names the token and the line.
    """
    with pytest.raises(NotImplementedError, match="TRY at line 3,"):
        parse("def a():\n    b()\n    try")

def test_comments_are_not_statements() -> None:
    """
    Checks that comments around and inside definitions leave the tree as
    it was.
    """
    tree:ast.AST = parse("# a\ndef a():\n    b()  # b\n# c\n    c()")

    assert (outline(tree) == {"a": ["b", "c"]})

def test_arguments_to_a_call_are_kept() -> None:
    """
    Checks that a portable call's arguments are parsed, and are part of
    what it means.
    """
    found:list[tuple] = []

    for body in ("b()", "b(1)", "b(x)", "b(-24)", "b(1, x)"):
        tree:ast.AST = parse(f"def a():\n    {body}\n")
        found.append(tree.body[0].body[0].meaning())

    assert (len(set(found)) == len(found))

def machine(body:str) -> list[ast.ASTNode]:
    """
    Parse statements as the body of a MIPS I function.

    Args:
        body: the statements, each on its own unindented line

    Returns:
        the statements' nodes
    """
    indented:str = body.replace("\n", "\n    ")
    tree:ast.AST = Parser().parse(
        Lexer().tokenize(f"def a():\n    {indented}"),
        main_isa="mips_i",
    )
    ret:list[ast.ASTNode] = tree.body[0].body

    return ret

def test_an_instruction() -> None:
    """
    Checks an instruction with registers and a negative number.
    """
    result:ast.ASTNode = machine("asm.addiu(reg.sp, reg.sp, -24)")[0]
    expected:ast.ASTNode = ast.ASTInstruction(
        "mips_i",
        "addiu",
        [
            ast.ASTRegister("sp"),
            ast.ASTRegister("sp"),
            ast.ASTNumber(-24),
        ],
    )

    assert (result.meaning() == expected.meaning())

def test_operands_nest_and_references_have_parts() -> None:
    """
    Checks an operand made of a part of a reference with an addend, and a
    register.
    """
    result:ast.ASTNode = machine(
        "asm.lw(reg.t1, offset(low(game.counter + 4), reg.t0))"
    )[0]
    expected:ast.ASTNode = ast.ASTOperand(
        "offset",
        [
            ast.ASTReference("game.counter", 4, ast.Part.LOW),
            ast.ASTRegister("t0"),
        ],
    )

    assert (result.operands[1].meaning() == expected.meaning())

def test_every_part() -> None:
    """
    Checks each part's word, and that carried high is not read as high.
    """
    for part in ast.Part:
        if (part != ast.Part.ALL):
            result:ast.ASTNode = machine(f"asm.x({part.value}(a.b - 2))")[0]
            expected:ast.ASTNode = ast.ASTReference("a.b", -2, part)

            assert (result.operands[0].meaning() == expected.meaning())

def test_a_mirror_is_the_reference_seen_through_a_bank() -> None:
    """
    Checks mirror(name + addend, bank), alone and inside a part.
    """
    result:list[ast.ASTNode] = machine(
        "asm.sta(long(mirror(game.pointer + 2, 0x00)))\n" +
        "asm.lda(imm8(bank(mirror(game.pointer, 0x80))))"
    )

    assert (result[0].operands[0].values[0].meaning() == ast.ASTReference(
        "game.pointer", 2, mirror=0,
    ).meaning())
    assert (result[1].operands[0].values[0].meaning() == ast.ASTReference(
        "game.pointer", 0, ast.Part.BANK, 0x80,
    ).meaning())

@pytest.mark.parametrize("written", [
    "mirror(game.pointer)",
    "mirror(0x10, 0x00)",
    "mirror(low(game.pointer), 0x00)",
    "mirror(mirror(game.pointer, 0x00), 0x80)",
])
def test_a_misshapen_mirror_is_refused(written:str) -> None:
    """
    Checks that a mirror is of one name and a bank, with no part inside.

    Args:
        written: the operand
    """
    with pytest.raises(ValueError, match="mirror"):
        machine(f"asm.sta(long({written}))")

def test_a_width_is_read_off_the_kind() -> None:
    """
    Checks that "imm16" is the kind "imm", 16 bits wide.
    """
    result:ast.ASTNode = machine("asm.lda(imm16(0x20))")[0]
    expected:ast.ASTNode = ast.ASTOperand("imm", [ast.ASTNumber(32)], 16)

    assert (result.operands[0].meaning() == expected.meaning())

def test_a_keyword_mnemonic_loses_its_underscore() -> None:
    """
    Checks that "and_" is the instruction "and", and that an underscore
    after anything else is the mnemonic's own.
    """
    result:list[ast.ASTNode] = machine("asm.and_()\nasm.odd_()")

    assert (result[0].mnemonic == "and")
    assert (result[1].mnemonic == "odd_")

def test_labels_and_their_uses() -> None:
    """
    Checks that a name after label is a label's name, where it is defined,
    and where it is used in the function, even before it is defined.
    """
    result:list[ast.ASTNode] = machine(
        "label wait\nasm.bne(relative(wait))"
    )
    used:ast.ASTNode = result[1].operands[0].values[0]

    assert (result[0].meaning() == ast.ASTLabel("wait").meaning())
    assert (used.meaning() == ast.ASTLabelReference("wait").meaning())

def test_data() -> None:
    """
    Checks data the user wrote and data that is a range of their copy.
    """
    result:list[ast.ASTNode] = machine(
        "data(\"uint\", 4, game.table + 8)" + "\n" +
        "data(\"bytes\", 0x10, source(0x100, 0x110))"
    )
    written:ast.ASTNode = ast.ASTData(
        "uint",
        4,
        values=[ast.ASTReference("game.table", 8)],
    )
    copied:ast.ASTNode = ast.ASTData("bytes", 16, source=(0x100, 0x110))

    assert (result[0].meaning() == written.meaning())
    assert (result[1].meaning() == copied.meaning())

def test_the_entry_gives_the_isa_and_namespace() -> None:
    """
    Checks that a function's own isa beats the main processor's, and that
    the file's namespace reaches each function.
    """
    tree:ast.AST = Parser().parse(
        Lexer().tokenize(
            "def a():\n    asm.nop()\n" +
            "def b():\n    asm.nop()\n" +
            "def c():\n    init()\n"
        ),
        namespace="main",
        main_isa="w65816",
        isas={"b": "spc700"},
    )

    assert (tree.body[0].isa == "w65816")
    assert (tree.body[1].body[0].isa == "spc700")
    assert (tree.body[2].isa is None)
    assert (tree.body[2].namespace == "main")

def test_machine_code_needs_an_isa() -> None:
    """
    Checks that machine level text is an error, with its line, when no isa
    is given.
    """
    for body in ("asm.rts()", "label a", "data(\"uint\", 1, 2)"):
        with pytest.raises(ValueError, match="line 2"):
            parse(f"def a():\n    {body}")

def test_pass_is_an_empty_body() -> None:
    """
    Checks that "pass" is nothing: alone an empty body, and beside others
    just not there, as in Python.
    """
    assert (outline(parse("def a():\n    pass\n")) == {"a": []})

    for body in ("pass\n    b()", "b()\n    pass"):
        assert (outline(parse(f"def a():\n    {body}")) == {"a": ["b"]})

def test_malformed_machine_text_is_refused() -> None:
    """
    Checks that near misses are errors with their line, and are never read
    as something like them.
    """
    cases:list[str] = [
        "asm()",
        "asm.and()",
        "asm.x.y()",
        "reg.t0()",
        "label(wait)",
        "label \"a\"",
        "label a b",
        "asm.x(,)",
        "asm.x(1 2)",
        "asm.x(1 -)",
        "asm.x(reg)",
        "asm.x(reg.a.b)",
        "asm.x(reg.a + 1)",
        "asm.x(asm.y())",
        "asm.x(all(a))",
        "asm.x(low(1))",
        "asm.x(low(high(a)))",
        "asm.x(low(a, b))",
        "asm.x(reg.a | 1)",
        "asm.x(x(1) + 1)",
        "asm.x(a < 1)",
        "asm.x(a + )",
        "asm.x(imm08(1))",
        "data(\"uint\", 4)",
        "data(uint, 4, 1)",
        "data(\"uint\", 4, reg.a)",
        "data(\"bytes\", 4, source(0, 3))",
        "data(\"bytes\", 4, source(0))",
    ]

    for body in cases:
        with pytest.raises(ValueError, match="line 2"):
            machine(body)

@pytest.mark.parametrize("value, printed", [
    ("a + b", None),
    ("a + 1 + 2", None),
    ("low(a) + 1", None),
    ("low(a + 1)", None),
    ("(a + 1) << 2 | ~b", "a + 1 << 2 | ~b"),
    ("a - (b + 2)", None),
    ("a & (b | c)", None),
    ("~(a ^ 0xFF)", None),
    ("loop + 2 - c", None),
])
def test_operand_arithmetic_reads_back(value:str, printed:str|None) -> None:
    """
    Checks that arithmetic in an operand is read, printed with only the
    brackets it needs, and read back the same.
    """
    def read(text:str) -> ast.AST:
        """
        Parse a MIPS I program.

        Args:
            text: the program

        Returns:
            the tree
        """
        ret:ast.AST = Parser().parse(Lexer().tokenize(text), main_isa="mips_i")

        return ret

    tree:ast.AST = read(f"def f():\n    asm.x(direct({value}))\n")
    text:str = lexparse.Printer().print_tree(tree)

    if (printed is None):
        printed = value

    assert (f"direct({printed})" in text)
    assert (read(text).meaning() == tree.meaning())

def test_a_name_and_a_number_are_an_addend() -> None:
    """
    Checks that a name with one number added is the reference's own addend,
    as it always was, and that a part's sum is too.
    """
    value:Any = machine("asm.x(a - 3, low(b + 1))")[0].operands

    assert (isinstance(value[0], lexparse.ASTReference))
    assert (value[0].addend == -3)
    assert ((value[1].addend, value[1].part) == (1, lexparse.Part.LOW))

def test_too_many_inverts_are_refused() -> None:
    """
    Checks that ~ in a row, which no bracket limits, stops at the deepest
    expression instead of running out of stack.
    """
    with pytest.raises(ValueError, match="deep"):
        machine("asm.x(" + ("~" * 5000) + "1)")

def test_a_long_sum_is_refused() -> None:
    """
    Checks that a sum longer than the deepest expression is refused, as each
    operator nests the tree one deeper.
    """
    with pytest.raises(ValueError, match="deep"):
        machine("asm.x(" + " + ".join(["1"] * 5000) + ")")

def test_the_deepest_operand_parses() -> None:
    """
    Checks that operands nested as deep as the lexer allows do not run the
    parser or meaning() out of stack.
    """
    depth:int = lexparse.lexer.DEEPEST_BRACKETS - 1
    text:str = ("x(" * depth) + "1" + (")" * depth)

    assert (len(machine(f"asm.deep({text})")[0].meaning()) > 0)

def test_a_long_word_is_read_quickly() -> None:
    """
    Checks that reading a width off a word takes time in step with its
    length. It once took time with the square of it.
    """
    word:str = "a" + ("1" * 50000) + "b"
    started:float = time.monotonic()

    machine(f"asm.x({word}())")

    assert (time.monotonic() - started < 2.0)

@pytest.mark.parametrize("text, module, level, names, alias", [
    ("import nes.tables", "nes.tables", 0, None, None),
    ("import nes.tables as tables", "nes.tables", 0, None, "tables"),
    ("from nes.tables import PITCH", "nes.tables", 0, [("PITCH", None)],
     None),
    ("from . import voices", "", 1, [("voices", None)], None),
    ("from ..shared import (a, b as c,)", "shared", 2,
     [("a", None), ("b", "c")], None),
])
def test_imports_are_read(
    text:str,
    module:str,
    level:int,
    names:Any,
    alias:Any,
) -> None:
    """
    Every shape of import is read, and printed back the same.

    Args:
        text: the import
        module: the module it names
        level: its dots
        names: what it takes
        alias: what it renames the module
    """
    tree:Any = lexparse.Parser().parse(
        lexparse.Lexer().tokenize(f"{text}\n\ndef f():\n    pass\n"),
    )
    imported:Any = tree.imports[0]
    printed:str = lexparse.Printer().print_tree(tree)
    again:Any = lexparse.Parser().parse(
        lexparse.Lexer().tokenize(printed),
    )

    assert (imported.module, imported.level) == (module, level)
    assert (imported.names, imported.alias) == (names, alias)
    assert again.meaning() == tree.meaning()

@pytest.mark.parametrize("text, message", [
    ("import . as x", "IDENTIFIER"),
    ("from nes import a as", "IDENTIFIER"),
    ("import nes.tables x", "ends its line"),
    ("def f():\n    pass\nx", "top level"),
    ("def f():\n    a..b\n", "IDENTIFIER"),
])
def test_misshapen_imports_are_refused(text:str, message:str) -> None:
    """
    An import not shaped as one, and dots in a row but in one, are refused.

    Args:
        text: the source
        message: some of what is said
    """
    with pytest.raises(ValueError, match=message):
        lexparse.Parser().parse(
            lexparse.Lexer().tokenize(f"{text}\n"),
        )

def test_constants_are_read_and_printed() -> None:
    """
    Checks that constants are read at the top level, after the imports, and
    print back as they were written.
    """
    source:str = (
        "import a\n\n"
        "@constant()\nTICK:UInt8 = 0x10\n"
        "@constant()\nMASK = ~TICK & 0xFF\n"
        "@constant()\nNEXT = a.BASE + 1\n\n"
        "def f():\n"
        "    pass\n"
    )
    tree:ast.AST = parse(source)

    assert ([constant.name for constant in tree.constants] == [
        "TICK", "MASK", "NEXT",
    ])
    assert (tree.constants[0].type == "UInt8")
    assert (lexparse.Printer().print_tree(tree) == source)

@pytest.mark.parametrize("text, message", [
    ("@constant()\ntick = 1\n", "upper case"),
    ("@constant()\nTICK:u9 = 1\n", "no type"),
    ("@constant()\nTICK = low(A)\n", "part"),
    ("@constant()\nTICK = \"loop\" + 1\n", "no arithmetic on text"),
    ("@constant()\nTICK = reg.a\n", "worked out of"),
    ("@constant()\nTICK = 1 2\n", "ends its line"),
    ("TICK =\n", "line 1"),
])
def test_misshapen_constants_are_refused(text:str, message:str) -> None:
    """
    Checks that a constant is refused, with its line, when its name is not
    upper case or its value is not worked out of numbers and names.
    """
    with pytest.raises(ValueError, match=message):
        parse(text)

def test_decorators_are_read_and_printed() -> None:
    """
    Checks that @inline and @env_if are read onto their definition and
    print back as they were written.
    """
    source:str = (
        "@inline\n"
        "@env_if(env.debug != 0 and not env.standalone)\n"
        "def dump(v):\n"
        "    pass\n"
    )
    tree:ast.AST = parse(source)

    assert (tree.body[0].inline)
    assert (isinstance(tree.body[0].env_if, ast.ASTBinaryOperation))
    assert (lexparse.Printer().print_tree(tree) == source)

def test_free_registers_is_read_and_printed() -> None:
    """
    Checks that @free_registers is read onto its definition and prints back
    as it was written, and is of a function alone.
    """
    source:str = "@inline\n@free_registers\ndef f():\n    pass\n"
    tree:ast.AST = parse(source)

    assert (tree.body[0].free_registers)
    assert (lexparse.Printer().print_tree(tree) == source)

    with pytest.raises(ValueError, match="twice"):
        parse("@free_registers\n@free_registers\ndef f():\n    pass\n")

@pytest.mark.parametrize("text, message", [
    ("@foo\ndef f():\n    pass\n", "no decorator"),
    ("@inline\n@inline\ndef f():\n    pass\n", "twice"),
    ("@inline\nX:UInt8 = 1\n", "of a definition"),
    ("@env_if\ndef f():\n    pass\n", "LPAREN"),
    ("@inline def f():\n    pass\n", "NEWLINE"),
    ("@env_if(\"a\")\ndef f():\n    pass\n", "Expected a value"),
])
def test_misshapen_decorators_are_refused(text:str, message:str) -> None:
    """
    Checks that a decorator glorp has not, one there twice, or one not
    before a definition is refused.
    """
    with pytest.raises(ValueError, match=message):
        parse(text)

@pytest.mark.parametrize("source, fix", [
    ("def f(a:u8):\n    pass\n", "UInt8"),
    ("def f() -> s16:\n    return 1\n", "Int16"),
    ("def f():\n    a:u32 = 1\n", "UInt32"),
    ("@constant()\nA:u16f8 = 1\n", "UFixed16F8"),
    ("@constant()\nA:U16F8 = 1\n", "UFixed16F8"),
    ("@constant()\nA:S16F8 = 1\n", "Fixed16F8"),
    ("@constant()\nA:str = \"x\"\n", "Str"),
    ("@constant()\nA:char = \"x\"\n", "Char"),
    ("@constant()\nA:bool = True\n", "Bool"),
    ("class Box:\n    a:u8\n", "UInt8"),
    ("def f(a:UInt8):\n    return u8(a)\n", "UInt8"),
    ("def f(a:UInt16):\n    return load_u16(a)\n", "load(UInt16, ...)"),
    ("def f(a:UInt16):\n    store_s8(a, 1)\n", "store(Int8, ...)"),
])
def test_a_lower_case_type_is_refused_and_says_the_new_spelling(
    source:str,
    fix:str,
) -> None:
    """
    Checks that the spelling types had before they took a capital fails at
    once, and says what to write.
    """
    with pytest.raises(ValueError, match=f"written .*{fix[:3]}"):
        parse(source)

def test_load_and_store_take_their_type_first_and_print_it_back() -> None:
    """
    Checks that load and store name a type as their first argument, which
    is kept apart from the arguments, and that it prints as written.
    """
    tree:ast.AST = parse(
        "def f(a:UInt32) -> UInt16:\n"
        "    store(UInt8, a, 1)\n"
        "    return load(UInt16, a)\n"
    )
    function:ast.ASTFunctionDef = tree.body[0]
    store:ast.ASTFunctionCall = function.body[0]

    assert (store.type == "UInt8")
    assert (len(store.arguments) == 2)

    with pytest.raises(ValueError, match="no type to load"):
        parse("def f(a:UInt32):\n    return load(Pad, a)\n")

    with pytest.raises(ValueError, match="UInt16"):
        parse("def f(a:UInt32):\n    return load(a)\n")

def test_constant_marker_is_kept_printed_and_changes_no_meaning() -> None:
    """
    Checks that @constant() is read, kept on the constant, printed back, and
    not part of what the constant means.
    """
    marked:ast.AST = parse("@constant()\nTICK:UInt8 = 4\n")
    plain:ast.AST = parse("@constant()\nTICK:UInt8 = 4\n")
    plain.constants[0].marked = False

    assert (marked.constants[0].marked)
    assert (not plain.constants[0].marked)
    assert (marked.meaning() == plain.meaning())
    assert (lexparse.Printer().print_tree(marked).startswith(
        "@constant()\nTICK:UInt8 = 4\n"
    ))

@pytest.mark.parametrize("source, message", [
    ("@constant()\ntick:UInt8 = 4\n", "all upper case"),
    ("@constant()\ndef f():\n    pass\n", "of an assignment"),
    ("@constant()\n@inline\nTICK = 1\n", "goes alone"),
    ("@constant()\n@constant()\nTICK = 1\n", "no decorator"),
])
def test_a_marked_constant_that_is_not_one_is_refused(
    source:str,
    message:str,
) -> None:
    """
    Checks that @constant() refuses what is no constant, and is of nothing
    else.
    """
    with pytest.raises(ValueError, match=message):
        parse(source)

def test_arrays_are_read_and_printed_wherever_a_type_is() -> None:
    """
    Checks that parameters, results, locals and constants take an array's
    type and a list or a fill, and print as they were written.
    """
    text:str = (
        "@constant()\n"
        "TABLE:UInt8[3] = [1, 2, 3]\n"
        "\n"
        "def f(a:UInt8[4], n:UInt16) -> UInt8[2]:\n"
        "    local:UInt8[2][2] = [[1, 2], [n, 4]]\n"
        "    fill:UInt8[] = 0\n"
        "    return [1, n + 1]\n"
    )
    tree:ast.AST = parse(text)

    assert (lexparse.Printer().print_tree(tree) == text)
    assert (ast.array_parts("UInt8[2][2]") == ("UInt8", (2, 2)))
    assert (ast.array_parts("UInt8[]") == ("UInt8", (None,)))
    assert (ast.array_parts("UInt8") is None)
    assert (tree.body[0].parameters[0].type == "UInt8[4]")
    assert (isinstance(tree.body[0].body[0].value, ast.ASTList))

@pytest.mark.parametrize("source, message", [
    ("def f(a:UInt8[2][]):\n    pass\n", "only the first length"),
    ("def f(a:UInt8[0]):\n    pass\n", "at least one element"),
    ("def f(a:u8[2]):\n    pass\n", "now written UInt8"),
    ("def f(a:UInt8[2):\n    pass\n", "still open"),
    ("@constant()\nX = []\n", "at least one element"),
])
def test_a_bad_array_type_or_list_is_refused(
    source:str,
    message:str,
) -> None:
    """
    Checks the lengths and spellings an array's type may not have.
    """
    with pytest.raises((ValueError, SyntaxError), match=message):
        parse(source)

def test_subscripts_are_read_and_printed_in_every_place() -> None:
    """
    Checks that an element is read in an expression, as a target, and in an
    operand, nested for arrays of arrays, and prints as it was written.
    """
    text:str = (
        "def f(a:UInt8[4], n:UInt16) -> UInt8:\n"
        "    a[n + 1] = a[0] + 2\n"
        "    g[2][n] = 5\n"
        "    asm.mov(reg.a, game.physics.max_left[n + 1])\n"
        "    return a[a[1]]\n"
    )
    tree:ast.AST = Parser().parse(
        Lexer().tokenize(text), namespace="main", main_isa="w65816",
    )

    assert (lexparse.Printer().print_tree(tree) == text)

    target:ast.ASTNode = tree.body[0].body[1].target

    assert (isinstance(target, ast.ASTSubscript))
    assert (target.name == "g")
    assert (isinstance(target.base, ast.ASTSubscript))

@pytest.mark.parametrize("source, message", [
    ("def f():\n    x:UInt8[2][0] = 1\n", "at least one element"),
    ("def f(a:UInt8):\n    a[1]:UInt8 = 1\n", "Expected symbol"),
    ("def f(a:UInt8):\n    return a[]\n", "Expected a value"),
    ("def f(a:UInt8):\n    return a[1\n", "still open"),
    ("def f(a:UInt8):\n    return (a)[1]\n", "Expected"),
])
def test_a_bad_subscript_is_refused(source:str, message:str) -> None:
    """
    Checks that an empty or unclosed index, an element declared and an
    element of what is no name are refused.
    """
    with pytest.raises((ValueError, SyntaxError), match=message):
        parse(source)

def test_a_field_of_an_element_is_read_and_printed() -> None:
    """
    Checks that a field after an index is read in an expression, as a target
    and in an operand, may be indexed in turn, and prints as written.
    """
    text:str = (
        "def f(n:UInt16) -> UInt8:\n"
        "    channels[2].duty = channels[n].table[1].low + 1\n"
        "    asm.mov(reg.a, game.channels[n + 1].duty)\n"
        "    return channels[0].duty\n"
    )
    tree:ast.AST = Parser().parse(
        Lexer().tokenize(text), namespace="main", main_isa="w65816",
    )

    assert (lexparse.Printer().print_tree(tree) == text)

    target:ast.ASTNode = tree.body[0].body[0].target

    assert (isinstance(target, ast.ASTMember))
    assert (target.member == "duty")
    assert (target.name == "channels")

def test_a_field_is_only_of_an_element() -> None:
    """
    Checks that a dot after a bare name is still part of the name, and a
    member of anything but an element is not made.
    """
    with pytest.raises(TypeError, match="no fields written like that"):
        ast.ASTMember(ast.ASTReference("game"), "duty")
