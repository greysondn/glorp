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


def written(condition:str) -> str:
    """
    Write a branch's condition as an if has it.

    Args:
        condition: the condition

    Returns:
        it, in parentheses unless it is one flag
    """
    ret:str = condition

    if (" " in condition):
        ret = f"({condition})"

    return ret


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
        "def f():\n    label top\n" +
        f"    if {written(condition)}:\n        goto top\n"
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

    assert (f"if {written(condition)}:" in text)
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

        assert (f"if {written(condition)}:" in text), text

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

    assert ("if (reg.t1 == reg.zero):" in text), text
    assert (goto_test.laid(
        goto_test.parsed(text, "mips_i"),
        isa,
        start,
    ) == code), text


@pytest.mark.parametrize("text, message", [
    ("def f():\n    label top\n    if (reg.a == reg.b):\n        goto top\n",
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
        "def f():\n    label top\n    if (reg.a == reg.b):\n" +
        "        goto top\n    else:\n        goto top\n"
    )

    with pytest.raises(ValueError, match="holds only a goto"):
        goto_test.parsed(text, "mips_i")


@pytest.mark.parametrize("code, text", [
    ("e230c905d0fc", "if (reg.a != "),
    ("e230c905f0fc", "if (reg.a == "),
    ("e230c905b0fc", "if (reg.a >= "),
    ("e230c90590fc", "if (reg.a < "),
    ("e230e005d0fc", "if (reg.x != "),
    ("e230c005f0fc", "if (reg.y == "),
    ("e230cd3412b0fb", "if (reg.a >= "),
])
def test_the_65816_lifts_a_compare_and_the_branch_after_it(
    code:str,
    text:str,
) -> None:
    """
    Checks that a compare directly followed by a branch on what it sets is
    one statement, and lays out as the same bytes.
    """
    isa:Any = goto_test.snes_isa()
    start:Any = goto_test.SNES_START
    written:str = goto_test.decoded_text(bytes.fromhex(code), isa, start)

    assert (text in written), written
    assert ("asm.c" not in written), written
    assert (goto_test.laid(
        goto_test.parsed(written, "w65816"),
        isa,
        start,
    ) == bytes.fromhex(code)), written


def test_a_compare_is_not_joined_to_a_branch_that_something_jumps_into() -> None:
    """
    Checks that a label between the compare and the branch keeps them apart,
    as does a signed branch, which a compare does not decide alone.
    """
    isa:Any = goto_test.snes_isa()
    start:Any = goto_test.SNES_START
    between:str = goto_test.decoded_text(
        bytes.fromhex("e230c905d0fe"),
        isa,
        start,
    )
    signed:str = goto_test.decoded_text(
        bytes.fromhex("e230c90530fc"),
        isa,
        start,
    )

    assert ("asm.cmp(" in between)
    assert ("if (not flags.zero):" in between)
    assert ("asm.cmp(" in signed)
    assert ("if flags.negative:" in signed)


def test_the_other_processors_lift_a_compare() -> None:
    """
    Checks the SPC700, the 6502 and the Game Boy, whose carry after a
    compare says smaller.
    """
    for code, isa, start, name, text, rebuilds in (
        ("6805d0fc", glorp.isa.spc700.InstructionSet(),
         goto_test.APU_START, "spc700", "if (reg.a != ", True),
        ("c905b0fc", glorp.isa.mos6502.Reader(), NES_START, "mos6502",
         "if (reg.a >= ", False),
        ("fe0520fc", glorp.isa.sm83.Reader(), GB_START, "sm83",
         "if (reg.a != ", False),
        ("fe0538fc", glorp.isa.sm83.Reader(), GB_START, "sm83",
         "if (reg.a < ", False),
        ("fe0530fc", glorp.isa.sm83.Reader(), GB_START, "sm83",
         "if (reg.a >= ", False),
    ):
        written:str = goto_test.decoded_text(bytes.fromhex(code), isa, start)

        assert (text in written), written

        if (rebuilds):
            assert (goto_test.laid(
                goto_test.parsed(written, name),
                isa,
                start,
            ) == bytes.fromhex(code)), written


def test_a_branch_out_of_reach_is_the_opposite_over_a_long_jump() -> None:
    """
    Checks that a branch that cannot reach is made as its opposite stepping
    over a jump that does, on the 65816 and the SPC700, and that a near one
    stays short.
    """
    far:str = "def f():\n    if (not flags.zero):\n        goto far\n"
    far += "    asm.nop()\n" * 200 + "    label far\n    asm.nop()\n"
    near:str = "def f():\n    if (not flags.zero):\n        goto far\n" + (
        "    asm.nop()\n    label far\n    asm.nop()\n"
    )
    snes:Any = goto_test.snes_isa()
    code:bytes = goto_test.laid(
        goto_test.parsed(far, "w65816"),
        snes,
        goto_test.SNES_START,
    )

    assert (code[:3] == bytes.fromhex("f00382"))
    assert (len(code) == 5 + 200 + 1)

    short:bytes = goto_test.laid(
        goto_test.parsed(near, "w65816"),
        snes,
        goto_test.SNES_START,
    )

    assert (short == bytes.fromhex("d001eaea"))

    spc:Any = glorp.isa.spc700.InstructionSet()
    long_spc:bytes = goto_test.laid(
        goto_test.parsed(far, "spc700"),
        spc,
        goto_test.APU_START,
    )

    assert (long_spc[:2] == bytes.fromhex("f003"))
    assert (long_spc[2] == 0x5F)


def test_a_compare_and_branch_that_cannot_reach_is_long_too() -> None:
    """
    Checks that the compare is kept and only the branch is made long.
    """
    text:str = "def f():\n    if (reg.a >= imm8(5)):\n        goto far\n"
    text += "    asm.nop()\n" * 200 + "    label far\n    asm.nop()\n"
    code:bytes = goto_test.laid(
        goto_test.parsed("def f():\n    asm.sep(imm8(0x30))\n" + text.split("\n", 1)[1], "w65816"),
        goto_test.snes_isa(),
        goto_test.SNES_START,
    )[2:]

    assert (code[:4] == bytes.fromhex("c905" + "9003"))
    assert (code[4] == 0x82)


@pytest.mark.parametrize("compare, expected", [
    # A constant is made one more, so one branch: a > 5 is a >= 6.
    ("reg.a > imm8(5)", "c906b0fc"),
    ("reg.a <= imm8(5)", "c90690fc"),
    # Anything else is the compare with two branches.
    ("reg.a > absolute(0x1234)", "cd3412f002b0f9"),
    ("reg.a <= absolute(0x1234)", "cd341290fbf0f9"),
    ("reg.a > imm8(255)", "c9fff002b0fa"),
])
def test_greater_and_not_greater_are_made_of_the_branches_there_are(
    compare:str,
    expected:str,
) -> None:
    """
    Checks that `>` and `<=` are written as they read, and laid out as one
    branch with a constant one more or else as two branches.
    """
    text:str = (
        "def f():\n    asm.sep(imm8(0x30))\n    label top\n" +
        f"    if ({compare}):\n        goto top\n"
    )
    code:bytes = goto_test.laid(
        goto_test.parsed(text, "w65816"),
        goto_test.snes_isa(),
        goto_test.SNES_START,
    )

    assert (code[2:] == bytes.fromhex(expected)), code.hex()


def test_greater_is_the_other_way_round_where_the_carry_borrows() -> None:
    """
    Checks the Game Boy's: its carry says smaller, so `<=` is a jr on the
    carry and the zero.
    """
    text:str = (
        "def f():\n    label top\n    if (reg.a <= imm8(255)):\n" +
        "        goto top\n"
    )
    function:Any = goto_test.parsed(text, "sm83")
    reader:Any = glorp.isa.sm83.Reader()
    body:list[Any] = glorp.layout.expand_gotos(
        function.body,
        reader,
        reader.initial_state(),
        "f",
    )
    names:list[str] = [
        node.mnemonic for node in body if (hasattr(node, "mnemonic"))
    ]

    assert (names == ["cp", "jr", "jr"])
    assert (body[2].operands[0].kind == "if_c")
    assert (body[3].operands[0].kind == "if_z")


LOOP:str = "e230c905b003ea80f9ea"
"""
A 65816 loop: compare a with 5, out when it is no less, one nop, back,
then a nop, so that the way out is a label.
"""


def test_a_loop_reads_and_prints_as_a_while() -> None:
    """
    Checks that a while on a flag, registers or a compare is a loop, holds
    what is in it, and prints as it was written.
    """
    text:str = (
        "def f():\n    while (reg.a < imm8(5)):\n        asm.nop()\n" +
        "        while (not flags.zero):\n            asm.nop()\n" +
        "    while (reg.t1 != reg.zero):\n        asm.nop()\n"
    )
    tree:Any = lexparse.Parser().parse(
        lexparse.Lexer().tokenize(text),
        namespace="main",
        main_isa="mips_i",
    )
    first:Any = tree.body[0].body[0]

    assert (isinstance(first, ast.ASTLoop))
    assert (isinstance(first.body[1], ast.ASTLoop))
    assert (lexparse.Printer().print_tree(tree) == text)


def test_a_loop_is_laid_out_as_its_test_its_block_and_a_jump_back() -> None:
    """
    Checks the bytes of a loop on the 65816.
    """
    text:str = (
        "def f():\n    asm.sep(imm8(0x30))\n" +
        "    while (reg.a < imm8(5)):\n        asm.nop()\n" +
        "    asm.nop()\n"
    )

    assert (goto_test.laid(
        goto_test.parsed(text, "w65816"),
        goto_test.snes_isa(),
        goto_test.SNES_START,
    ) == bytes.fromhex(LOOP))


def test_the_decoder_lifts_a_loop_and_it_lays_out_the_same() -> None:
    """
    Checks that a loop of that shape is a while, and that the text of it
    gives the same bytes.
    """
    isa:Any = goto_test.snes_isa()
    start:Any = goto_test.SNES_START
    text:str = goto_test.decoded_text(bytes.fromhex(LOOP), isa, start)

    assert ("while (reg.a < " in text), text
    assert ("goto" not in text), text
    assert (goto_test.laid(
        goto_test.parsed(text, "w65816"),
        isa,
        start,
    ) == bytes.fromhex(LOOP)), text


def test_a_loop_in_a_loop_is_lifted_and_round_trips() -> None:
    """
    Checks that loops nest, the inner found first.
    """
    isa:Any = goto_test.snes_isa()
    start:Any = goto_test.SNES_START
    source:str = (
        "def f():\n    asm.sep(imm8(0x30))\n" +
        "    while (reg.a < imm8(5)):\n        asm.nop()\n" +
        "        while (not flags.zero):\n            asm.nop()\n" +
        "        asm.nop()\n    asm.nop()\n"
    )
    code:bytes = goto_test.laid(
        goto_test.parsed(source, "w65816"),
        isa,
        start,
    )
    text:str = goto_test.decoded_text(code, isa, start)

    assert (text.count("while ") == 2), text
    assert (goto_test.laid(
        goto_test.parsed(text, "w65816"),
        isa,
        start,
    ) == code), text


def test_a_loop_that_something_else_jumps_to_is_not_one() -> None:
    """
    Checks that a jump from outside into the block, or to the loop's own
    top, keeps it as a goto and a branch.
    """
    isa:Any = goto_test.snes_isa()
    start:Any = goto_test.SNES_START
    outside:str = (
        "def f():\n    asm.sep(imm8(0x30))\n    if flags.carry:\n" +
        "        goto inside\n    label top\n    if (reg.a >= imm8(5)):\n" +
        "        goto out\n    asm.nop()\n    label inside\n    asm.nop()\n" +
        "    goto top\n    label out\n    asm.nop()\n"
    )
    code:bytes = goto_test.laid(
        goto_test.parsed(outside, "w65816"),
        isa,
        start,
    )
    text:str = goto_test.decoded_text(code, isa, start)

    assert ("while" not in text), text


def test_a_loop_too_long_for_its_branches_is_made_long() -> None:
    """
    Checks that the test and the jump back are made long where they do not
    reach.
    """
    text:str = (
        "def f():\n    asm.sep(imm8(0x30))\n" +
        "    while (reg.a < imm8(5)):\n" + "        asm.nop()\n" * 200
    )
    code:bytes = goto_test.laid(
        goto_test.parsed(text, "w65816"),
        goto_test.snes_isa(),
        goto_test.SNES_START,
    )

    # The test is a compare, then its opposite over a long jump; the jump
    # back reaches too, so it is long.
    assert (code[:7] == bytes.fromhex("e230c905" + "9003" + "82"))
    assert (len(code) == 2 + 2 + 2 + 3 + 200 + 3)
