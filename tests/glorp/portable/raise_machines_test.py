"""
Tests of raising a decoded function of the 6502, the Game Boy and the
SPC700 to portable statements, where all of it is sums and copies of named
variables. None of these processors has a compiler, so what is raised is
read as text: it is the same meaning, for the 65816 or MIPS I to build.

Every function here is made up.
"""

import functools
from typing import Any

import pytest

from ... import context
from .. import goto_test

glorp = context.glorp
Address = glorp.address.Address
AddressRange = glorp.address.AddressRange


def raised(
    isa:Any,
    start:Any,
    code:str,
    names:dict[int, str],
    widths:dict[str, int],
) -> tuple[str, bool]:
    """
    Decode a made-up function, lift its jumps, and try to raise it.

    Args:
        isa: its processor
        start: where it goes
        code: its bytes, in hex
        names: what each variable's address is called
        widths: the bits of each variable by that name

    Returns:
        its source, and whether it was raised
    """
    held:bytes = bytes.fromhex(code)
    where:dict[Any, str] = {
        Address(start.space, None, address): name
        for address, name in names.items()
    }
    function:Any = glorp.decoder.Decoder(
        isa,
        functools.partial(goto_test.copy_read, {start: held}),
        where,
    ).decode("tried", AddressRange(start, start.offset + len(held)), "main")

    glorp.decoder.lift_jumps(function, isa)

    was:bool = glorp.decoder.raise_function(function, isa, widths)
    tree:Any = glorp.lexparse.ast.AST()

    tree.add_node(function)

    ret:tuple[str, bool] = (
        glorp.lexparse.Printer().print_tree(tree).replace("main.", ""),
        was,
    )

    return ret


NES:Any = glorp.address.Address("nes", None, 0x8000)
"""
Where a 6502 body goes.
"""

GAME_BOY:Any = glorp.address.Address("gb", None, 0x0150)
"""
Where a Game Boy body goes.
"""

NAMES:dict[int, str] = {0x10: "main.first", 0x11: "main.second"}
"""
The two variables of the zero page.
"""

BYTES:dict[str, int] = {"main.first": 8, "main.second": 8}
"""
Each is a byte.
"""


@pytest.mark.parametrize("code, expected", [
    ("a510" + "18" + "6905" + "8511" + "60", "second = first + 5"),
    ("38" + "a510" + "e901" + "8511" + "60", "second = first - 1"),
    ("a510" + "2911" + "8511" + "60", "second = first & 0x11"),
    ("a510" + "0a" + "8511" + "60", "second = first << 1"),
    ("a510" + "6511" + "8511" + "60", None),
    ("e610" + "c611" + "60", "first = first + 1"),
    ("a510" + "8511" + "60", "second = first"),
    ("a9" + "2a" + "8510" + "60", "first = 0x2a"),
])
def test_the_6502_raises_a_function_of_fragments(
    code:str,
    expected:str|None,
) -> None:
    """
    Checks the zero page sums, a shift, a step of memory, and the copies,
    and that an add that never cleared the carry is left alone.
    """
    written, was = raised(
        glorp.isa.mos6502.Reader(),
        NES,
        code,
        NAMES,
        BYTES,
    )

    if (expected is None):
        assert (not was), written
        assert ("asm." in written), written
    else:
        assert (was), written
        assert (expected in written), written
        assert ("asm." not in written), written


@pytest.mark.parametrize("code, expected", [
    ("fa00c0" + "c605" + "ea01c0" + "c9", "second = first + 5"),
    ("fa00c0" + "d605" + "ea01c0" + "c9", "second = first - 5"),
    ("fa00c0" + "e6ff" + "ea01c0" + "c9", "second = first & 0xff"),
    ("fa00c0" + "cb27" + "ea01c0" + "c9", "second = first << 1"),
    ("fa00c0" + "3c3c3c" + "ea01c0" + "c9", "second = first + 3"),
    ("fa00c0" + "3d" + "ea00c0" + "c9", "first = first - 1"),
    ("fa00c0" + "ea01c0" + "c9", "second = first"),
])
def test_the_game_boy_raises_a_function_of_fragments(
    code:str,
    expected:str,
) -> None:
    """
    Checks the sums, a shift, the steps of the accumulator and a copy.
    """
    written, was = raised(
        glorp.isa.sm83.Reader(),
        GAME_BOY,
        code,
        {0xC000: "main.first", 0xC001: "main.second"},
        BYTES,
    )

    assert (was), written
    assert (expected in written), written
    assert ("asm." not in written), written


@pytest.mark.parametrize("code, expected", [
    ("e50003" + "60" + "850203" + "c50103" + "6f", "second = first + third"),
    ("e50003" + "80" + "a50203" + "c50103" + "6f", "second = first - third"),
    ("e50003" + "250203" + "c50103" + "6f", "second = first & third"),
    ("e50003" + "1c" + "c50103" + "6f", "second = first << 1"),
    ("e50003" + "bc" + "bc" + "c50103" + "6f", "second = first + 2"),
    ("ac0003" + "6f", "first = first + 1"),
    ("e50003" + "c50103" + "6f", "second = first"),
    ("e8" + "2a" + "c50003" + "6f", "first = 0x2a"),
])
def test_the_spc700_raises_a_function_of_fragments(
    code:str,
    expected:str,
) -> None:
    """
    Checks the sums with the carry set before them, a shift, the steps of
    the accumulator and of memory, and a copy, of variables a whole address
    names. The direct page is not named by the decoder, so it is not one.
    """
    written, was = raised(
        glorp.isa.spc700.InstructionSet(),
        goto_test.APU_START,
        code,
        {0x300: "main.first", 0x301: "main.second", 0x302: "main.third"},
        {**BYTES, "main.third": 8},
    )

    assert (was), written
    assert (expected in written), written
    assert ("asm." not in written), written


def test_a_function_with_a_variable_of_the_wrong_width_is_left_whole() -> None:
    """
    Checks that a word variable is no fragment of a byte machine, and the
    whole function stays as instructions.
    """
    written, was = raised(
        glorp.isa.mos6502.Reader(),
        NES,
        "a510" + "18" + "6905" + "8511" + "60",
        NAMES,
        {"main.first": 16, "main.second": 8},
    )

    assert (not was), written
    assert ("asm.lda(" in written), written


@pytest.mark.parametrize("isa, start, code, names, expected", [
    # A 6502 while: lda, cmp #5, bcs out, inc, jmp back, rts.
    (glorp.isa.mos6502.Reader(), NES,
     "a510" + "c905" + "b005" + "e610" + "4c0080" + "60",
     NAMES, "while (first < 5):"),
    # A Game Boy while: ld a,[], cp 5, jr nc out, ld a,[]; inc a; ld [],a;
    # jr back, ret.
    (glorp.isa.sm83.Reader(), GAME_BOY,
     "fa00c0" + "fe05" + "3009" + "fa00c0" + "3c" + "ea00c0" + "18f0" + "c9",
     {0xC000: "main.first", 0xC001: "main.second"}, "while (first < 5):"),
    # An SPC700 while: mov a,!, cmp a,#5, bcs out, mov a,!, inc a, mov !,a,
    # bra back, ret.
    (glorp.isa.spc700.InstructionSet(), goto_test.APU_START,
     "e50003" + "6805" + "b009" + "e50003" + "bc" + "c50003" + "2ff0" + "6f",
     {0x300: "main.first", 0x301: "main.second"}, "while (first < 5):"),
    # A 6502 if, over a step of memory.
    (glorp.isa.mos6502.Reader(), NES,
     "a510" + "c905" + "b002" + "e610" + "60",
     NAMES, "if (first < 5):"),
])
def test_a_function_that_loops_or_branches_is_raised_by_each_reader(
    isa:Any,
    start:Any,
    code:str,
    names:dict[int, str],
    expected:str,
) -> None:
    """
    Checks that the 6502 and the Game Boy write a compare of a variable and
    the branch on it as the `while` or `if` it is, as the 65816 does.
    """
    written, was = raised(isa, start, code, names, BYTES)

    assert (was), written
    assert (expected in written), written
    assert ("goto" not in written), written
