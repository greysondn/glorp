"""
Tests of goto: an unconditional jump to a label, which layout makes the
processor's own jump (the short one where it reaches) and the decoder writes
back where layout would give the same instruction.

Every function here is made up.
"""

import functools
from typing import Any

import pytest

from .. import context

glorp = context.glorp
lexparse = glorp.lexparse
ast = lexparse.ast
Address = glorp.address.Address
AddressRange = glorp.address.AddressRange

SNES_START:Any = Address("snes", None, 0x808000)
"""
Where a 65816 body goes.
"""

APU_START:Any = Address("apu", None, 0x0200)
"""
Where an SPC700 body goes.
"""

PSX_START:Any = Address("psx", None, 0x80100000)
"""
Where a MIPS I body goes.
"""


def snes_isa() -> Any:
    """
    Make the 65816's back end, as the SNES's platform does.

    Returns:
        it
    """
    ret:Any = glorp.snes.platform.Platform().instruction_set

    return ret


def parsed(text:str, isa:str) -> Any:
    """
    Parse source that holds one function.

    Args:
        text: the source
        isa: the processor's name

    Returns:
        the function
    """
    tree:Any = lexparse.Parser().parse(
        lexparse.Lexer().tokenize(text),
        namespace="main",
        main_isa=isa,
    )
    ret:Any = tree.body[0]

    return ret


def body(lines:list[str]) -> str:
    """
    Write a function's source.

    Args:
        lines: its statements

    Returns:
        the source
    """
    ret:str = "def tried():\n"

    for line in lines:
        ret += f"    {line}\n"

    return ret


def laid(function:Any, instruction_set:Any, start:Any) -> bytes:
    """
    Lay a function out and encode it.

    Args:
        function: the function
        instruction_set: its processor
        start: where it goes

    Returns:
        its bytes
    """
    layout:Any = glorp.layout.Layout([instruction_set])

    layout.add(function, start)
    ret:bytes = layout.build()[0]["code"]

    return ret


def copy_read(
    copy:dict[Any, bytes],
    wanted:Any,
) -> bytes|None:
    """
    Read a made-up user's copy.

    Args:
        copy: its runs, by where they start
        wanted: what to read

    Returns:
        the bytes, or None if it does not have them
    """
    ret:bytes|None = None

    for start, code in copy.items():
        held:Any = AddressRange(start, start.offset + len(code))

        if ((held.contains(wanted.start)) and (wanted.end <= held.end)):
            first:int = wanted.start.offset - start.offset
            ret = code[first:first + wanted.length]

    return ret


def decoded_text(code:bytes, instruction_set:Any, start:Any) -> str:
    """
    Decode a made-up function and print it.

    Args:
        code: its bytes
        instruction_set: its processor
        start: where it is

    Returns:
        its text
    """
    found:Any = AddressRange(start, start.offset + len(code))
    function:Any = glorp.decoder.Decoder(
        instruction_set,
        functools.partial(copy_read, {start: code}),
    ).decode("tried", found, "main")

    glorp.decoder.lift_jumps(function, instruction_set)
    tree:Any = ast.AST()

    tree.add_node(function)
    ret:str = lexparse.Printer().print_tree(tree)

    return ret


def test_goto_is_a_keyword_and_a_statement() -> None:
    """
    Checks that goto is a word of its own, and reads and prints as a
    statement that names a label.
    """
    tokens:list[Any] = lexparse.Lexer().tokenize("goto top\n")

    assert (tokens[0].type == lexparse.TokenType.GOTO)

    function:Any = parsed(
        body(["label top", "asm.nop()", "goto top"]),
        "w65816",
    )

    assert (isinstance(function.body[2], ast.ASTGoto))
    assert (function.body[2].target.name == "top")
    assert (not function.needs_lowering)

    tree:Any = ast.AST()

    tree.add_node(function)

    assert ("    goto top\n" in lexparse.Printer().print_tree(tree))


def test_a_goto_goes_to_a_label_and_nothing_else() -> None:
    """
    Checks that a number, a string or a name that is no label is refused.
    """
    with pytest.raises(ValueError, match="goes to nowhere"):
        laid(
            parsed(body(["goto nowhere"]), "w65816"),
            snes_isa(),
            SNES_START,
        )

    with pytest.raises((ValueError, TypeError)):
        parsed(body(["goto 3"]), "w65816")

    with pytest.raises((ValueError, TypeError)):
        parsed(body(['goto "top"']), "w65816")


def test_a_near_goto_is_the_short_jump_on_the_65816() -> None:
    """
    Checks bra, forward and back, for a label within reach.
    """
    forward:bytes = laid(
        parsed(body(["goto there", "asm.nop()", "label there"]), "w65816"),
        snes_isa(),
        SNES_START,
    )
    backward:bytes = laid(
        parsed(body(["label top", "asm.nop()", "goto top"]), "w65816"),
        snes_isa(),
        SNES_START,
    )

    assert (forward == bytes.fromhex("8001ea"))
    assert (backward == bytes.fromhex("ea80fd"))


def test_a_goto_that_does_not_reach_is_the_long_jump() -> None:
    """
    Checks the edge of the short jump: 127 bytes on is short, 128 is brl.
    """
    near:bytes = laid(
        parsed(
            body(["goto there"] + ["asm.nop()"] * 127 + ["label there"]),
            "w65816",
        ),
        snes_isa(),
        SNES_START,
    )
    far:bytes = laid(
        parsed(
            body(["goto there"] + ["asm.nop()"] * 128 + ["label there"]),
            "w65816",
        ),
        snes_isa(),
        SNES_START,
    )

    assert (near[:2] == bytes.fromhex("807f"))
    assert (len(near) == 2 + 127)
    assert (far[:3] == bytes.fromhex("828000"))
    assert (len(far) == 3 + 128)


def test_a_long_goto_can_push_another_out_of_reach() -> None:
    """
    Checks that one goto becoming long is counted for the others: the
    first would reach with the second short, and does not once it is long.
    """
    lines:list[str] = (
        ["goto end"] +
        ["asm.nop()"] * 125 +
        ["goto beyond", "label end"] +
        ["asm.nop()"] * 130 +
        ["label beyond"]
    )
    code:bytes = laid(
        parsed(body(lines), "w65816"),
        snes_isa(),
        SNES_START,
    )

    # The second has to be long, which makes the first 128 from its label.
    assert (code[0] == 0x82)
    assert (code[3 + 125] == 0x82)


def test_a_goto_on_the_spc700() -> None:
    """
    Checks bra where it reaches and jmp where it does not.
    """
    isa:Any = glorp.isa.spc700.InstructionSet()
    near:bytes = laid(
        parsed(body(["goto there", "asm.nop()", "label there"]), "spc700"),
        isa,
        APU_START,
    )
    far:bytes = laid(
        parsed(
            body(["goto there"] + ["asm.nop()"] * 128 + ["label there"]),
            "spc700",
        ),
        isa,
        APU_START,
    )

    assert (near == bytes.fromhex("2f0100"))
    assert (far[:3] == bytes.fromhex("5f8302"))


def test_a_goto_on_mips_is_j() -> None:
    """
    Checks that it is the same word as asm.j, however near the label is.
    """
    isa:Any = glorp.isa.mips_i.InstructionSet()
    gone:bytes = laid(
        parsed(
            body([
                "goto there",
                "asm.sll(reg.zero, reg.zero, 0)",
                "label there",
                "asm.sll(reg.zero, reg.zero, 0)",
            ]),
            "mips_i",
        ),
        isa,
        PSX_START,
    )
    jumped:bytes = laid(
        parsed(
            body([
                "asm.j(there)",
                "asm.sll(reg.zero, reg.zero, 0)",
                "label there",
                "asm.sll(reg.zero, reg.zero, 0)",
            ]),
            "mips_i",
        ),
        isa,
        PSX_START,
    )

    assert (gone == jumped)


@pytest.mark.parametrize(
    "isa, near, far",
    [
        (lambda: snes_isa(), "bra", "brl"),
        (lambda: glorp.isa.spc700.InstructionSet(), "bra", "jmp"),
        (lambda: glorp.isa.sm83.Reader(), "jr", "jp"),
        (lambda: glorp.isa.mos6502.Reader(), "jmp", "jmp"),
        (lambda: glorp.isa.mips_i.InstructionSet(), "j", "j"),
    ],
)
def test_each_processor_gives_its_own_jump(
    isa:Any,
    near:str,
    far:str,
) -> None:
    """
    Checks which instruction each processor gives for a goto.

    Args:
        isa: makes the processor
        near: the instruction where it reaches
        far: the one where it does not, or where it is not known
    """
    processor:Any = isa()

    assert (processor.goto("x", 0).mnemonic == near)
    assert (processor.goto("x", 127).mnemonic == near)
    assert (processor.goto("x", -128).mnemonic == near)
    assert (processor.goto("x", 128).mnemonic == far)
    assert (processor.goto("x", -129).mnemonic == far)
    assert (processor.goto("x", None).mnemonic == far)


def test_the_decoder_lifts_a_short_jump_and_it_goes_round() -> None:
    """
    Checks bra becomes goto, and the text builds the bytes it came from.
    """
    code:bytes = bytes.fromhex("8001eaea")
    text:str = decoded_text(code, snes_isa(), SNES_START)

    assert ("goto at_808003" in text)
    assert ("asm.bra" not in text)

    function:Any = parsed(text, "w65816")

    assert (laid(function, snes_isa(), SNES_START) == code)


def test_the_decoder_lifts_a_long_jump_only_where_it_must_be_long() -> None:
    """
    Checks that brl is a goto when bra would not reach, and stays brl when
    it would, as goto would give the short one.
    """
    must:bytes = laid(
        parsed(
            body(
                ["goto there"] +
                ["asm.nop()"] * 128 +
                ["label there", "asm.nop()"]
            ),
            "w65816",
        ),
        snes_isa(),
        SNES_START,
    )
    needless:bytes = bytes.fromhex("820100eaea")

    assert ("goto at_808083" in decoded_text(must, snes_isa(), SNES_START))
    assert (
        "asm.brl" in decoded_text(needless, snes_isa(), SNES_START)
    )


def test_the_decoder_leaves_what_goto_would_not_give_back() -> None:
    """
    Checks that an absolute jmp on the 65816, and a branch on a condition,
    stay as they are.
    """
    jump:bytes = bytes.fromhex("4c0480eaea")
    branch:bytes = bytes.fromhex("d001eaea")

    assert ("goto" not in decoded_text(jump, snes_isa(), SNES_START))
    assert ("goto" not in decoded_text(branch, snes_isa(), SNES_START))
    assert ("asm.bne" in decoded_text(branch, snes_isa(), SNES_START))


def test_the_decoder_lifts_a_jump_on_the_spc700_and_it_goes_round() -> None:
    """
    Checks the same on another processor.
    """
    isa:Any = glorp.isa.spc700.InstructionSet()
    code:bytes = bytes.fromhex("2f010000")
    text:str = decoded_text(code, isa, APU_START)

    assert ("goto at_203" in text)
    assert (laid(parsed(text, "spc700"), isa, APU_START) == code)


def test_the_decoder_lifts_jumps_it_cannot_lay_out() -> None:
    """
    Checks that the readers that are not written to still lift: the Game
    Boy's jr and jp, and the 6502's jmp.
    """
    gb:str = decoded_text(
        bytes.fromhex("180100c35301"),
        glorp.isa.sm83.Reader(),
        Address("gb", None, 0x0150),
    )
    nes:str = decoded_text(
        bytes.fromhex("4c0380ea"),
        glorp.isa.mos6502.Reader(),
        Address("nes", None, 0x8000),
    )

    # The jp could have been a jr, so it is not what a goto gives back.
    assert (gb.count("goto") == 1)
    assert ("asm.jp(" in gb)
    assert ("goto" in nes)
