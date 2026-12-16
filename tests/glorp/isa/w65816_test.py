"""
Tests of the 65816's encode, decode and what it refuses to guess.
"""

from typing import Any

import pytest

from ... import context

glorp = context.glorp
Address = glorp.address.Address

START:int = 0x808000
"""
Where each body goes.
"""

SYMBOLS:dict[str, Any] = {
    "main.near": Address("snes", None, 0x809000),
    "main.away": Address("snes", None, 0x819000),
    "main.held": Address("snes", None, 0x7E0010),
}
"""
What the bodies can name.
"""


def make_isa() -> Any:
    """
    Make the back end, as the SNES's platform does.

    Returns:
        it
    """
    ret:Any = glorp.snes.platform.Platform().instruction_set

    return ret

def body_of(lines:str) -> Any:
    """
    Parse a body.

    Args:
        lines: its statements, one to a line

    Returns:
        it
    """
    source:str = "def tried():\n"

    for line in lines.strip().splitlines():
        source += f"    {line.strip()}\n"

    tree:Any = glorp.lexparse.Parser().parse(
        glorp.lexparse.Lexer().tokenize(source),
        namespace="main",
        main_isa="w65816",
    )
    ret:Any = tree.body[0]

    return ret

def built(
    lines:str,
    facts:dict[str, int]|None=None,
    start:int=START,
) -> bytes:
    """
    Lay a body out.

    Args:
        lines: its statements
        facts: what is said of how it is entered
        start: where it goes

    Returns:
        its bytes
    """
    layout:Any = glorp.layout.Layout([make_isa()], SYMBOLS)

    layout.add(body_of(lines), Address("snes", None, start), entry=facts)
    ret:bytes = layout.build()[0]["code"]

    return ret

@pytest.mark.parametrize("opcode", range(0x100))
def test_every_opcode_goes_round(opcode:int) -> None:
    """
    Bytes decode, print, parse and encode to themselves at every width.

    Args:
        opcode: which
    """
    isa:Any = make_isa()
    definition:Any = isa.registry.find(opcode)
    address:Any = Address("snes", None, START)

    for widths in range(4):
        facts:dict[str, int] = {"m": widths & 1, "x": widths >> 1}
        width:int = definition.width
        state:Any = isa.initial_state(facts)

        if (definition.flag is not None):
            width = 2 - facts[definition.flag]

        for filled in (0x00, 0x80, 0xFF, 0x5A):
            held:bytes = bytes((filled, filled ^ 0x7F, filled ^ 0x33))
            code:bytes = bytes((opcode,)) + held[:width]
            node, length = isa.decode(code, address, state, lambda _: None)
            function:Any = glorp.lexparse.ast.ASTFunctionDef(
                "tried",
                namespace="main",
                isa="w65816",
            )
            tree:Any = glorp.lexparse.ast.AST()

            function.add_node(node)
            tree.add_node(function)

            text:str = glorp.lexparse.Printer().print_tree(tree)
            again:Any = glorp.lexparse.Parser().parse(
                glorp.lexparse.Lexer().tokenize(text),
                namespace="main",
                main_isa="w65816",
            ).body[0].body[0]

            assert length == len(code), text
            assert isa.length(again, state) == length, text
            assert isa.encode(again, address, state, None) == code, text

@pytest.mark.parametrize("lines, facts, code", [
    ("asm.sec()\nasm.sei()\nasm.tcd()\nasm.xce()", None, "38785bfb"),
    ("asm.rep(imm8(0x30))\nasm.sep(imm8(0x20))", None, "c230e220"),
    ("asm.sta(long(0x7E0200))", None, "8f00027e"),
    ("asm.lda(imm8(0x80))", {"m": 1}, "a980"),
    ("asm.lda(imm16(0x80))", {"m": 0}, "a98000"),
    ("asm.ldx(imm16(0x1234))", {"x": 0}, "a23412"),
    ("asm.jsr(absolute(near))", None, "200090"),
    ("asm.jsl(long(away))", None, "22009081"),
    ("asm.lda(absolute(held))", {"db": 0x7E}, "ad1000"),
    ("asm.lda(direct(held))", {"dp": 0}, "a510"),
    ("asm.pea(imm16(0x7E7E))", None, "f47e7e"),
    ("asm.lda(imm16(low(away)))", {"m": 0}, "a90090"),
    ('data("uint", 2, low(away))', None, "0090"),
    ('data("uint", 3, low(away), high(away), bank(away))', None, "009081"),
    (
        # An assume nothing reaches is entered: where it leads knows it.
        "asm.rts()\nasm.assume(db(0x7E))\nasm.bra(relative(\"there\"))\n" +
        "asm.rts()\nlabel(\"there\")\nasm.lda(absolute(held))",
        None,
        "60" + "8001" + "60" + "ad1000",
    ),
])
def test_known_bytes(
    lines:str,
    facts:dict[str, int]|None,
    code:str,
) -> None:
    """
    What the manual says each is.

    Args:
        lines: the body
        facts: what is said of how it is entered
        code: the bytes, in hexadecimal
    """
    assert built(lines, facts) == bytes.fromhex(code)

@pytest.mark.parametrize("lines, facts, message", [
    ("asm.lda(imm8(1))", None, "m is not known"),
    ("asm.ldx(imm8(1))", {"m": 1}, "x is not known"),
    ("asm.lda(imm16(1))", {"m": 1}, "m is 1"),
    ("asm.rep(imm8(0x20))\nasm.lda(imm8(1))", None, "m is 0"),
    ("asm.sep(imm8(0x20))\nasm.plp()\nasm.lda(imm8(1))", None, "not known"),
    ("asm.lda(absolute(held))", None, "data bank is not known"),
    ("asm.lda(direct(held))", None, "direct page is not known"),
    ("asm.jsr(absolute(away))", None, "not in the bank"),
])
def test_nothing_is_guessed(
    lines:str,
    facts:dict[str, int]|None,
    message:str,
) -> None:
    """
    What is not known, or disagrees, is refused saying which.

    Args:
        lines: the body
        facts: what is said of how it is entered
        message: part of what the refusal says
    """
    with pytest.raises(ValueError, match=message):
        built(lines, facts)

def test_paths_that_disagree_are_refused() -> None:
    """
    Where two ways in differ the width is not known, until it is said.
    """
    lines:str = """
        asm.sep(imm8(0x20))
        asm.beq(relative("joined"))
        asm.rep(imm8(0x20))
        label("joined")
        asm.lda(imm8(1))
        """

    with pytest.raises(ValueError, match="m is not known"):
        built(lines)

    said:str = lines.replace(
        "asm.lda",
        "asm.assume(m(1))\n        asm.lda",
    )

    assert built(said) == bytes.fromhex("e220f002c220a901")

def test_branch_reaches_a_mirror_in_its_own_bank() -> None:
    """
    The half below 0x8000 is the same bank to a branch, whatever its name.
    """
    assert built("asm.bra(relative(0x807FF0))") == bytes.fromhex("80ee")
    assert built("asm.bra(relative(0x007FF0))") == bytes.fromhex("80ee")

    with pytest.raises(ValueError, match="cannot leave its bank"):
        built("asm.bra(relative(away))")

def test_code_does_not_run_past_its_bank() -> None:
    """
    The program counter would wrap inside the bank, so it is refused.
    """
    with pytest.raises(ValueError, match="past the end of its bank"):
        built("asm.rep(imm8(0x30))", start=0x80FFFF)

def test_decode_does_not_guess_a_width() -> None:
    """
    An immediate whose flag is not known is refused, saying what to write.
    """
    isa:Any = make_isa()

    with pytest.raises(LookupError, match="entry_state"):
        isa.decode(
            b"\xa9\x01\x00",
            Address("snes", None, START),
            isa.initial_state(),
            lambda _: None,
        )

def test_every_mnemonic_has_effects() -> None:
    """
    Each of the 65816's mnemonics says what it reads and writes.
    """
    listed:set[str] = set(glorp.isa.w65816.effects.USES) | {"rep", "sep"}

    assert (make_isa().registry.mnemonics <= listed)

@pytest.mark.parametrize("line, facts, reads, writes, memory, stack", [
    ("asm.lda(absolute_x(0x1234))", {"m": 1}, "p.m db x",
     "a p.n p.z", "r", 0),
    ("asm.sta(direct(0x10))", {"m": 0}, "a p.m d", "", "w", 0),
    ("asm.asl(reg.a)", None, "a p.m", "a p.n p.z p.c", "", 0),
    ("asm.adc(imm8(1))", {"m": 1}, "a p.m p.d p.c",
     "a p.n p.v p.z p.c", "", 0),
    ("asm.bit(imm8(1))", {"m": 1}, "a p.m", "p.z", "", 0),
    ("asm.pha()", {"m": 0}, "a p.m s", "s", "", 2),
    ("asm.ply()", {"x": 1}, "p.x s", "y s p.n p.z", "", -1),
    ("asm.pha()", None, "a p.m s", "s", "", None),
    ("asm.rep(imm8(0x30))", None, "", "p.m p.x", "", 0),
    ("asm.jml(indirect_long(0x1E10))", None, "", "pb", "r", 0),
    ("asm.jsl(long(away))", None, "pb s", "pb s", "", 3),
    ("asm.rti()", None, "s p.e", "p.n p.v p.m p.x p.d p.i p.z p.c pb s",
     "", -4),
    ("asm.beq(relative(0x808010))", None, "p.z", "", "", 0),
])
def test_known_effects(
    line:str,
    facts:dict[str, int]|None,
    reads:str,
    writes:str,
    memory:str,
    stack:int|None,
) -> None:
    """
    What the manual says some instructions read and write.

    Args:
        line: the instruction
        facts: the state reaching it
        reads: the registers and flags it reads
        writes: those it writes
        memory: "r" and "w" for what it does to memory
        stack: bytes it pushes, or None for not known
    """
    isa:Any = make_isa()
    node:Any = body_of(line).body[0]
    found:Any = isa.effects(node, isa.initial_state(facts))

    assert (found.reads == frozenset(reads.split()))
    assert (found.writes == frozenset(writes.split()))
    assert (found.reads_memory == ("r" in memory))
    assert (found.writes_memory == ("w" in memory))
    assert (found.stack == stack)

@pytest.mark.parametrize("opcode", range(0x100))
def test_every_opcode_has_cycles(opcode:int) -> None:
    """
    Each opcode, decoded, has a fewest and a most no smaller than it.

    Args:
        opcode: which
    """
    isa:Any = make_isa()
    address:Any = Address("snes", None, START)
    state:Any = isa.initial_state({"m": 1, "x": 1})
    node, _ = isa.decode(
        bytes([opcode, 0x10, 0x20, 0x30]),
        address,
        state,
        lambda found: None,
    )
    fewest, most = isa.cycles(node, state)

    assert (fewest >= 2)
    assert ((most is None) or (most >= fewest))

@pytest.mark.parametrize("line, facts, cycles", [
    # The base counts, as the manual and snesai's interpreter both say.
    ("asm.lda(imm8(1))", {"m": 1}, (2, 2)),
    ("asm.lda(direct(0x10))", {"m": 1, "dp": 0}, (3, 3)),
    ("asm.sta(absolute_x(0x1234))", {"m": 1}, (5, 5)),
    ("asm.inc(absolute(0x1234))", {"m": 1}, (6, 6)),
    ("asm.jsl(long(away))", None, (8, 8)),
    ("asm.pld()", None, (5, 5)),
    ("asm.rep(imm8(0x30))", None, (3, 3)),
    # The extras, as the manual says, and ranges where the state does not.
    ("asm.lda(imm16(1))", {"m": 0}, (3, 3)),
    ("asm.lda(direct(0x10))", {"m": 1, "dp": 0x1E01}, (4, 4)),
    ("asm.lda(direct(0x10))", {"m": 1}, (3, 4)),
    ("asm.lda(absolute_x(0x1234))", {"m": 1, "x": 1}, (4, 5)),
    ("asm.lda(absolute_x(0x1234))", {"m": 1, "x": 0}, (5, 5)),
    ("asm.inc(absolute(0x1234))", {"m": 0}, (8, 8)),
    ("asm.asl(reg.a)", {"m": 0}, (2, 2)),
    ("asm.pha()", {"m": 0}, (4, 4)),
    ("asm.pha()", None, (3, 4)),
    ("asm.beq(relative(0x808010))", None, (2, 3)),
    ("asm.beq(relative(0x808010))", {"e": 1}, (2, 4)),
    ("asm.rti()", None, (7, 7)),
    ("asm.rti()", {"e": 1}, (6, 6)),
    ("asm.mvn(block(0x7E, 0x7F))", None, (7, None)),
])
def test_known_cycles(
    line:str,
    facts:dict[str, int]|None,
    cycles:tuple[int, int|None],
) -> None:
    """
    What the manual says some instructions take.

    Args:
        line: the instruction
        facts: the state reaching it
        cycles: the fewest and the most
    """
    isa:Any = make_isa()
    node:Any = body_of(line).body[0]

    assert (isa.cycles(node, isa.initial_state(facts)) == cycles)

@pytest.mark.parametrize(("offset", "bank", "seen"), [
    (0x7E1E30, 0x00, 0x001E30),
    (0x7E1E30, 0x80, 0x801E30),
    (0x002100, 0x3F, 0x3F2100),
])
def test_a_place_is_seen_through_a_bank(
    offset:int,
    bank:int,
    seen:int,
) -> None:
    """
    Checks that low work RAM and the registers are seen through the banks
    that show them.

    Args:
        offset: the place, as a name has it
        bank: the bank to see it through
        seen: the address through that bank
    """
    platform:Any = glorp.snes.platform.Platform()
    place:Any = glorp.address.Address("snes", None, offset)

    assert (platform.instruction_set.mirrored(place, bank).offset == seen)

@pytest.mark.parametrize(("offset", "bank"), [
    (0x7E1E30, 0x40),
    (0x7E2000, 0x00),
    (0x7E1E30, 0x100),
])
def test_a_bank_that_does_not_show_a_place_is_refused(
    offset:int,
    bank:int,
) -> None:
    """
    Checks that a mirror the machine does not have is refused.

    Args:
        offset: the place
        bank: the bank
    """
    platform:Any = glorp.snes.platform.Platform()
    place:Any = glorp.address.Address("snes", None, offset)

    with pytest.raises(ValueError, match="bank"):
        platform.instruction_set.mirrored(place, bank)
