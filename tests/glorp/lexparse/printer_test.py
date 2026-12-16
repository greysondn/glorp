"""
Tests for the glorp printer, and for the round trip through text.
"""

from ... import context

glorp = context.glorp
lexparse = glorp.lexparse

ast = lexparse.ast

def parse(
    source:str,
    isa:str="mips_i",
    namespace:str="main",
) -> ast.AST:
    """
    Lex and parse source, as if each function's entry gave the same.

    Args:
        source: the program text
        isa: the processor of every function
        namespace: the namespace of every function

    Returns:
        the tree
    """
    ret:ast.AST = lexparse.Parser().parse(
        lexparse.Lexer().tokenize(source),
        namespace=namespace,
        main_isa=isa,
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

def function_of(
    statements:list[ast.ASTNode],
    isa:str="mips_i",
) -> ast.AST:
    """
    Build a module holding one function, without any text.

    Args:
        statements: the function's statements
        isa: its processor

    Returns:
        the tree
    """
    ret:ast.AST = ast.AST()
    function:ast.ASTFunctionDef = ast.ASTFunctionDef("a", "main", isa)

    for statement in statements:
        function.add_node(statement)

    ret.add_node(function)

    return ret

def test_mips_text_prints_as_it_was_written() -> None:
    """
    Checks that the MIPS I example of intermediate-language.md comes back
    exactly.
    """
    source:str = (
        "def count_up():" + "\n" +
        "    asm.lui(reg.t0, carried_high(game.counter))" + "\n" +
        "    asm.lw(reg.t1, offset(low(game.counter), reg.t0))" + "\n" +
        "    asm.sll(reg.zero, reg.zero, 0)" + "\n" +
        "    asm.addiu(reg.t1, reg.t1, 1)" + "\n" +
        "    asm.jr(reg.ra)" + "\n" +
        "    asm.sw(reg.t1, offset(low(game.counter), reg.t0))" + "\n"
    )

    assert (printed(parse(source)) == source)

def test_65816_text_prints_as_it_was_written() -> None:
    """
    Checks that the 65816 example of intermediate-language.md comes back
    exactly, bases and leading zeros included.
    """
    source:str = (
        "def wait_for_pad():" + "\n" +
        "    asm.sep(imm8(0x20))" + "\n" +
        "    label(\"wait\")" + "\n" +
        "    asm.lda(absolute(hardware.hvbjoy))" + "\n" +
        "    asm.and_(imm8(0x01))" + "\n" +
        "    asm.bne(relative(\"wait\"))" + "\n" +
        "    asm.rts()" + "\n"
    )

    assert (printed(parse(source, isa="w65816")) == source)

def test_everything_else_prints_as_it_was_written() -> None:
    """
    Checks addends, data, calls, an empty body and the line between
    functions.
    """
    source:str = (
        "def a():" + "\n" +
        "    init()" + "\n" +
        "    bios.flush()" + "\n" +
        "    asm.x(high(game.table - 0x10), low(\"here\" + 4), -24)" + "\n" +
        "    asm.y(long(mirror(game.table + 2, 0x00)))" + "\n" +
        "    asm.y(bank(mirror(game.table, 0x80)))" + "\n" +
        "    data(\"uint\", 8, game.table + 2, 7)" + "\n" +
        "    data(\"bytes\", 0x10, source(0x100, 0x110))" + "\n" +
        "\n" +
        "def b():" + "\n" +
        "    pass" + "\n"
    )

    assert (printed(parse(source)) == source)

def test_a_tree_built_without_text_round_trips() -> None:
    """
    Checks that printing and parsing a tree that never was text gives back
    what it means.
    """
    tree:ast.AST = function_of([
        ast.ASTLabel("loop # (not a comment)"),
        ast.ASTInstruction(
            "mips_i",
            "addiu",
            [ast.ASTRegister("sp"), ast.ASTNumber(-24)],
        ),
        ast.ASTInstruction(
            "mips_i",
            "j",
            [ast.ASTLabelReference("loop # (not a comment)", -4)],
        ),
        ast.ASTData("bytes", 4, source=(0x80010000, 0x80010004)),
        ast.ASTFunctionCall(ast.ASTReference("bios.flush")),
    ])

    assert (parse(printed(tree)).meaning() == tree.meaning())

def test_a_number_with_no_spelling_gets_one() -> None:
    """
    Checks that small numbers print in decimal and the rest in hex.
    """
    tree:ast.AST = function_of([
        ast.ASTInstruction(
            "mips_i",
            "x",
            [ast.ASTNumber(9), ast.ASTNumber(32), ast.ASTNumber(-24)],
        ),
    ])

    assert ("asm.x(9, 0x20, -0x18)" in printed(tree))

def test_a_stale_or_bad_spelling_is_not_printed() -> None:
    """
    Checks that a spelling is printed only while it is true and is only a
    number, as annotations can never change what is meant.
    """
    for spelling in ("0x21", "32\n    b()", " 32", "+32", "thirty"):
        number:ast.ASTNumber = ast.ASTNumber(32)
        number.annotations[ast.SPELLING] = spelling
        tree:ast.AST = function_of([
            ast.ASTInstruction("mips_i", "x", [number]),
        ])

        assert (parse(printed(tree)).meaning() == tree.meaning())
        assert ("asm.x(0x20)" in printed(tree))

def test_an_origin_prints_as_a_comment() -> None:
    """
    Checks that an origin prints above its node and stays a comment,
    whatever is in it.
    """
    node:ast.ASTInstruction = ast.ASTInstruction("mips_i", "nop")
    node.annotations[ast.ORIGIN] = "0x80010000\nasm.evil()\rasm.worse()\x00"
    tree:ast.AST = function_of([node])

    assert ("    # 0x80010000\n" in printed(tree))
    assert (parse(printed(tree)).meaning() == tree.meaning())

def test_deleting_annotations_changes_no_meaning() -> None:
    """
    Checks the design's test: without annotations, print and parse still
    give the same tree.
    """
    tree:ast.AST = parse("def a():\n    asm.x(0x0020, game.b + 0b11)\n")
    operands:list[ast.ASTNode] = tree.body[0].body[0].operands

    for node in operands:
        node.annotations.clear()

    assert (parse(printed(tree)).meaning() == tree.meaning())

def test_an_empty_module_prints_as_nothing() -> None:
    """
    Checks that a module with no functions is empty text, both ways.
    """
    tree:ast.AST = ast.AST()

    assert (printed(tree) == "")
    assert (parse("").meaning() == tree.meaning())

def test_every_known_mnemonic_round_trips() -> None:
    """
    Checks every mnemonic in the instruction tables, keywords among them.
    """
    tables:dict[str, object] = {
        "mos6502": glorp.isa.mos6502.ISA,
        "sm83":    glorp.isa.sm83.ISA,
        "w65816":  glorp.isa.w65816.ISA,
    }

    for isa, table in tables.items():
        statements:list[ast.ASTNode] = []

        for operation in table.operations:
            statements.append(
                ast.ASTInstruction(isa, operation["mnemonic"]),
            )

        tree:ast.AST = function_of(statements, isa)

        assert (parse(printed(tree), isa).meaning() == tree.meaning())
