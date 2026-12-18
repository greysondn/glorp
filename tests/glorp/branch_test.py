"""
Tests of conditional branches: `if flags.zero: goto label`, which layout
makes the processor's own branch and the decoder writes back for each branch
it reads.

Every function here is made up.
"""

from typing import Any

import pytest

from .. import context
from . import goto_test

glorp = context.glorp
lexparse = glorp.lexparse
ast = lexparse.ast
Address = glorp.address.Address

GB_START:Any = Address("gb", None, 0x0150)
"""
Where a Game Boy body goes.
"""

NES_START:Any = Address("nes", None, 0x8000)
"""
Where a 6502 body goes.
"""


@pytest.mark.parametrize("condition", [
    "flags.zero",
    "not flags.carry",
    "reg.t1 == reg.zero",
    "reg.a0 != reg.a1",
])
def test_a_branch_reads_and_prints_as_an_if_holding_a_goto(
    condition:str,
) -> None:
    """
    Checks that an if on a flag or two registers that holds only a goto is a
    branch, and prints as it was written.
    """
    text:str = (
        f"def f():\n    label top\n    if {condition}:\n        goto top\n"
    )
    tree:Any = lexparse.Parser().parse(
        lexparse.Lexer().tokenize(text),
        namespace="main",
        main_isa="mips_i",
    )

    assert (isinstance(tree.body[0].body[1], ast.ASTBranch))
    assert (tree.body[0].body[1].condition == condition)
    assert (lexparse.Printer().print_tree(tree) == text)


@pytest.mark.parametrize("text", [
    "def f():\n    label top\n    if flags.zero:\n        goto top\n" +
    "    else:\n        goto top\n",
    "def f():\n    label top\n    if flags.zero:\n        goto top\n" +
    "        goto top\n",
    "def f(x):\n    label top\n    if x:\n        goto top\n",
])
def test_an_if_that_is_more_is_an_if(text:str) -> None:
    """
    Checks that an if with an else, more in it, or a condition that is no
    flag stays an if.
    """
    tree:Any = lexparse.Parser().parse(
        lexparse.Lexer().tokenize(text),
        namespace="main",
        main_isa="mips_i",
    )

    assert (not isinstance(tree.body[0].body[1], ast.ASTBranch))


def test_a_condition_is_written_as_one() -> None:
    """
    Checks that a branch refuses what is no condition, and a label that is
    not a label.
    """
    with pytest.raises(ValueError, match="no condition of a branch"):
        ast.ASTBranch("flags", ast.ASTLabelReference("top"))

    with pytest.raises(TypeError, match="goes to a label"):
        ast.ASTBranch("flags.zero", ast.ASTNumber(1))


@pytest.mark.parametrize("code, condition", [
    ("d0fe", "not flags.zero"),
    ("f0fe", "flags.zero"),
    ("90fe", "not flags.carry"),
    ("b0fe", "flags.carry"),
    ("30fe", "flags.negative"),
    ("10fe", "not flags.negative"),
    ("50fe", "not flags.overflow"),
    ("70fe", "flags.overflow"),
])
def test_the_65816_branches_round_trip(code:str, condition:str) -> None:
    """
    Checks that each of its branches is lifted to the condition it reads,
    and that laying that out gives the same bytes.
    """
    isa:Any = goto_test.snes_isa()
    start:Any = goto_test.SNES_START
    text:str = goto_test.decoded_text(bytes.fromhex(code), isa, start)

    assert (f"if {condition}:" in text)
    assert (goto_test.laid(
        goto_test.parsed(text, "w65816"),
        isa,
        start,
    ) == bytes.fromhex(code))


def test_the_other_processors_branches_round_trip() -> None:
    """
    Checks the same on the SPC700, the 6502 and the Game Boy, whose branch
    is a jr with a condition's word.
    """
    spc:Any = glorp.isa.spc700.InstructionSet()
    nes:Any = glorp.isa.mos6502.Reader()
    gb:Any = glorp.isa.sm83.Reader()

    for code, isa, start, name, condition in (
        ("d0fe", spc, goto_test.APU_START, "spc700", "not flags.zero"),
        ("b0fe", nes, NES_START, "mos6502", "flags.carry"),
        ("20fe", gb, GB_START, "sm83", "not flags.zero"),
        ("38fe", gb, GB_START, "sm83", "flags.carry"),
    ):
        text:str = goto_test.decoded_text(bytes.fromhex(code), isa, start)

        assert (f"if {condition}:" in text), text

        # The 6502 and Game Boy readers only decode: they cannot encode yet.
        if (name != "spc700"):
            continue

        assert (goto_test.laid(
            goto_test.parsed(text, name),
            isa,
            start,
        ) == bytes.fromhex(code)), text


def test_a_mips_branch_round_trips_with_its_delay_slot() -> None:
    """
    Checks that a beq and a bne on registers are lifted, the statement after
    them being their slot, and lay out the same.
    """
    isa:Any = glorp.isa.mips_i.InstructionSet()
    start:Any = goto_test.PSX_START
    code:bytes = (
        bytes.fromhex("00000000") +
        bytes.fromhex("feff2011") +
        bytes.fromhex("00000000")
    )
    text:str = goto_test.decoded_text(code, isa, start)

    assert ("if reg.t1 == reg.zero:" in text), text
    assert (goto_test.laid(
        goto_test.parsed(text, "mips_i"),
        isa,
        start,
    ) == code), text


@pytest.mark.parametrize("text, message", [
    ("def f():\n    label top\n    if reg.a == reg.b:\n        goto top\n",
     "has no branch on"),
    ("def f():\n    if flags.zero:\n        goto nowhere\n",
     "which it has not"),
])
def test_a_branch_a_processor_lacks_is_refused(
    text:str,
    message:str,
) -> None:
    """
    Checks that a condition the processor has no branch for, and a label the
    function does not have, are errors when laying out.
    """
    function:Any = goto_test.parsed(text, "w65816")

    with pytest.raises(ValueError, match=message):
        goto_test.laid(function, goto_test.snes_isa(), goto_test.SNES_START)


def test_a_branch_on_registers_holds_only_a_goto() -> None:
    """
    Checks that registers, which are no portable values, are refused in an
    if that is more than a branch.
    """
    text:str = (
        "def f():\n    label top\n    if reg.a == reg.b:\n" +
        "        goto top\n    else:\n        goto top\n"
    )

    with pytest.raises(ValueError, match="holds only a goto"):
        goto_test.parsed(text, "mips_i")
