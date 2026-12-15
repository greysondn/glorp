"""
Tests for the nodes of glorp's syntax tree.
"""

import pytest

from ... import context

lexparse = context.glorp.lexparse

ast = lexparse.ast

ISA:str = "mips_i"

def test_annotations_are_not_meaning() -> None:
    """
    Checks that two trees differing only in annotations mean the same.
    """
    plain:ast.ASTNumber = ast.ASTNumber(32)
    noted:ast.ASTNumber = ast.ASTNumber(32)
    noted.annotations[ast.SPELLING] = "0x20"

    assert (plain.meaning() == noted.meaning())

def test_meaning_tells_kinds_of_node_apart() -> None:
    """
    Checks that a label and a name spelled alike do not mean the same, and
    neither do two parts of one reference.
    """
    name:ast.ASTReference = ast.ASTReference("wait")
    label:ast.ASTReference = ast.ASTLabelReference("wait")
    high:ast.ASTReference = ast.ASTReference("wait", part=ast.Part.HIGH)
    carried:ast.ASTReference = ast.ASTReference(
        "wait",
        part=ast.Part.CARRIED_HIGH,
    )

    assert (name.meaning() != label.meaning())
    assert (high.meaning() != carried.meaning())

def test_nodes_can_be_keys() -> None:
    """
    Checks that equal nodes are still separate keys, as layout keeps facts
    beside the tree for each occurrence.
    """
    first:ast.ASTLabel = ast.ASTLabel("again")
    second:ast.ASTLabel = ast.ASTLabel("again")

    assert (len({first: 0, second: 4}) == 2)

def test_names_that_would_not_lex_are_refused() -> None:
    """
    Checks that a tree built without text cannot hold a name that would
    not read back.
    """
    for name in ("", "loc-1", "while", "a..b", "reg.t0", "asm", "\ufb01"):
        with pytest.raises(ValueError):
            ast.ASTReference(name)

    for name in ("", "a b", "in"):
        with pytest.raises(ValueError):
            ast.ASTFunctionDef(name)

    for name in ("", "a\"b", "a\\b", "a\nb", "a\rb", "a\x00b"):
        with pytest.raises(ValueError):
            ast.ASTLabel(name)

def test_a_mnemonic_may_be_a_keyword() -> None:
    """
    Checks that a keyword mnemonic is held plain and spelled with an
    underscore, and that one held with it is refused.
    """
    node:ast.ASTInstruction = ast.ASTInstruction(ISA, "and")

    assert (node.mnemonic == "and")
    assert (node.spelled == "and_")

    with pytest.raises(ValueError):
        ast.ASTInstruction(ISA, "and_")

def test_an_operand_kind_cannot_be_misread() -> None:
    """
    Checks that a kind cannot end in a digit, which would read as its
    width, or be the word for a part of a reference.
    """
    for kind in ("imm8", "low", "carried_high"):
        with pytest.raises(ValueError):
            ast.ASTOperand(kind)

    with pytest.raises(ValueError):
        ast.ASTOperand("imm", width=0)

def test_values_have_to_be_nodes() -> None:
    """
    Checks that a bare int is refused where a node belongs.
    """
    with pytest.raises(TypeError):
        ast.ASTInstruction(ISA, "nop", [4])

def test_data_is_written_values_or_a_source_range() -> None:
    """
    Checks that data holds exactly one of the two, and that a range is as
    long as the data, its end being exclusive.
    """
    zero:ast.ASTNumber = ast.ASTNumber(0)

    ast.ASTData("bytes", 4, source=(0x100, 0x104))
    ast.ASTData("uint", 4, values=[zero])

    with pytest.raises(ValueError):
        ast.ASTData("uint", 4)

    with pytest.raises(ValueError):
        ast.ASTData("uint", 4, values=[zero], source=(0x100, 0x104))

    with pytest.raises(ValueError):
        ast.ASTData("bytes", 4, source=(0x100, 0x103))

def test_a_function_has_one_isa() -> None:
    """
    Checks that machine level statements need an isa, and only one.
    """
    portable:ast.ASTFunctionDef = ast.ASTFunctionDef("a")

    with pytest.raises(ValueError):
        portable.add_node(ast.ASTLabel("again"))

    machine:ast.ASTFunctionDef = ast.ASTFunctionDef("b", isa=ISA)

    with pytest.raises(ValueError):
        machine.add_node(ast.ASTInstruction("w65816", "nop"))

def test_only_a_machine_function_is_tied_to_its_isa() -> None:
    """
    Checks that being given an isa does not make a portable body machine
    specific, and that a machine statement does.
    """
    function:ast.ASTFunctionDef = ast.ASTFunctionDef("a", isa=ISA)
    function.add_node(ast.ASTFunctionCall(ast.ASTReference("init")))

    assert (function.isa is None)

    function.add_node(ast.ASTInstruction(ISA, "nop"))

    assert (function.isa == ISA)

def test_a_module_has_one_namespace() -> None:
    """
    Checks that a file's functions share their namespace.
    """
    module:ast.AST = ast.AST()
    module.add_node(ast.ASTFunctionDef("a", namespace="main"))

    with pytest.raises(ValueError):
        module.add_node(ast.ASTFunctionDef("b", namespace="other"))

def test_operands_nest_no_deeper_than_text_can() -> None:
    """
    Checks that a tree built without text cannot be nested deeper than
    would read back. The instruction's brackets and a part's are levels too.
    """
    deepest:int = lexparse.lexer.DEEPEST_BRACKETS
    node:ast.ASTNode = ast.ASTReference("x", part=ast.Part.LOW)

    # One level is the part's and one is kept for the instruction.
    for _ in range(deepest - 2):
        node = ast.ASTOperand("k", [node])

    with pytest.raises(ValueError):
        ast.ASTOperand("k", [node])
