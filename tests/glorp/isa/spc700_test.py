"""
Tests of the SPC700's encode and decode, against asar's build of each.
"""

from typing import Any

import pytest

from ... import context

glorp = context.glorp
Address = glorp.address.Address

START:int = 0x0200
"""
Where each body goes.
"""

ASAR:str = (
    "00010212031210041205341206071208560934120abcaa0b120c34120d0e34120f101011"
    "121213121014121534121634121712185612191a121b121c1d1e34121f34122021221223"
    "1210241225341226271228562934122abcaa2b122c34122d2e12102f1030103132123312"
    "1034123534123634123712385612393a123b123c3d3e123f341240414212431210441245"
    "341246471248564934124abcaa4b124c34124d4e34124f9a501051521253121054125534"
    "125634125712585612595a125b125c5d5e34125f34126061621263121064126534126667"
    "1268566934126abcaa6b126c34126d6e12106f7010717212731210741275341276341277"
    "12785612797a127b127c7d7e127f80818212831210841285341286871288568934128abc"
    "aa8b128c34128d568e8f5612901091921293121094129534129634129712985612999a12"
    "9b129c9d9e9fa0a1a212a31210a412a53412a6a712a856a93412aabcaaab12ac3412ad56"
    "aeafb010b1b212b31210b412b53412b63412b712b85612b9ba12bb12bcbdbebfc0c1c212"
    "c31210c412c53412c6c712c856c93412cabcaacb12cc3412cd56cecfd010d1d212d31210"
    "d412d53412d63412d712d812d912da12db12dcddde1210dfe0e1e212e31210e412e53412"
    "e6e712e856e93412eabcaaeb12ec3412edeeeff010f1f212f31210f412f53412f63412f7"
    "12f812f912fa3412fb12fcfdfe10ff"
)
"""
asar's build of one of each opcode in order from 0x0200, with the operands
written as in written_operand: direct 0x12 then 0x34, immediate 0x56,
whole address 0x1234, bit 5 of 0xABC, pcall's 0xFF9A, a branch 0x10 on.
Made once with asar (arch spc700, norom), which glorp never calls.
"""

SYMBOLS:dict[str, Any] = {
    "main.port": Address("apu", None, 0x00F4),
    "main.table": Address("apu", None, 0x1234),
    "main.paged": Address("apu", None, 0x01F4),
}
"""
What the bodies can name.
"""


def make_isa() -> Any:
    """
    Make the back end.

    Returns:
        it
    """
    ret:Any = glorp.isa.spc700.InstructionSet()

    return ret

def written_operand(manual:str, definition:Any, after:int, which:int) -> str:
    """
    Write an operand the manual's way as glorp's text.

    Args:
        manual: how the manual writes it
        definition: the opcode
        after: the address after the instruction
        which: how many direct addresses came before it

    Returns:
        the text
    """
    direct:int = (0x12, 0x34)[which]
    shapes:dict[str, str] = {
        "#i": "imm8(0x56)",
        "d": f"direct({direct:#x})",
        "d+x": f"direct_x({direct:#x})",
        "d+y": f"direct_y({direct:#x})",
        "!a": "absolute(0x1234)",
        "!a+x": "absolute_x(0x1234)",
        "!a+y": "absolute_y(0x1234)",
        "(x)": "at_x()",
        "(y)": "at_y()",
        "(x)+": "at_x_increment()",
        "[d+x]": f"direct_indexed_indirect({direct:#x})",
        "[d]+y": f"direct_indirect_y({direct:#x})",
        "[!a+x]": "indexed_indirect(0x1234)",
        "r": f"relative({after + 0x10:#x})",
        "d.n": f"direct_bit({direct:#x}, {definition.number})",
        "m.b": "bit(0xABC, 5)",
        "/m.b": "not_bit(0xABC, 5)",
        "n": f"vector({definition.number})",
        "u": "upper_page(0xFF9A)",
    }
    ret:str = f"reg.{manual}"

    if (manual in shapes):
        ret = shapes[manual]

    return ret

def body_text() -> str:
    """
    Write one of each opcode, in order from START.

    Returns:
        the function's source
    """
    isa:Any = make_isa()
    ret:str = "def tried():\n"
    here:int = START

    for definition in glorp.isa.spc700.table.TABLE:
        length:int = glorp.isa.spc700.instruction_set._length_of(definition)
        texts:list[str] = []
        which:int = 0

        for manual in definition.operands:
            texts.append(written_operand(
                manual,
                definition,
                here + length,
                which,
            ))

            if (manual in glorp.isa.spc700.instruction_set.DIRECT):
                which += 1

        mnemonic:str = definition.mnemonic

        # A mnemonic that is a keyword takes an underscore.
        if (mnemonic in ("and", "or")):
            mnemonic += "_"

        ret += f"    asm.{mnemonic}({', '.join(texts)})\n"
        here += length

    assert isa.longest == 3

    return ret

def parsed(text:str) -> Any:
    """
    Parse SPC700 source.

    Args:
        text: the source

    Returns:
        its tree
    """
    ret:Any = glorp.lexparse.Parser().parse(
        glorp.lexparse.Lexer().tokenize(text),
        namespace="main",
        main_isa="spc700",
    )

    return ret

def built(text:str) -> bytes:
    """
    Lay a function out at START.

    Args:
        text: its source

    Returns:
        its bytes
    """
    layout:Any = glorp.layout.Layout([make_isa()], SYMBOLS)

    layout.add(parsed(text).body[0], Address("apu", None, START))
    ret:bytes = layout.build()[0]["code"]

    return ret

def test_every_opcode_is_as_asar_builds_it() -> None:
    """
    One of each opcode, written in glorp's text, is asar's bytes.
    """
    assert built(body_text()) == bytes.fromhex("".join(ASAR))

def test_data_holds_part_of_an_address() -> None:
    """
    A part of an address in data is what it is in an operand: low is as
    much as fits, high the second byte.
    """
    assert built(
        'def tried():\n    data("uint", 2, low(table), high(table))\n'
        '    data("uint", 2, low(table))\n'
    ) == bytes.fromhex("34123412")

    with pytest.raises(ValueError, match="no bank part"):
        built('def tried():\n    data("uint", 1, bank(table))\n')

@pytest.mark.parametrize("opcode", range(0x100))
def test_every_opcode_goes_round(opcode:int) -> None:
    """
    Bytes decode, print, parse and encode to themselves.

    Args:
        opcode: which
    """
    isa:Any = make_isa()
    address:Any = Address("apu", None, START)
    state:Any = isa.initial_state()

    for filled in (0x00, 0x80, 0xFF, 0x5A):
        code:bytes = bytes((opcode, filled, filled ^ 0x1F))
        node, length = isa.decode(code, address, state, lambda _: None)
        code = code[:length]
        function:Any = glorp.lexparse.ast.ASTFunctionDef(
            "tried",
            namespace="main",
            isa="spc700",
        )
        tree:Any = glorp.lexparse.ast.AST()

        function.add_node(node)
        tree.add_node(function)

        text:str = glorp.lexparse.Printer().print_tree(tree)
        again:Any = parsed(text).body[0].body[0]

        assert isa.length(again, state) == length, text
        assert isa.encode(again, address, state, None) == code, text

@pytest.mark.parametrize("line, code", [
    ("asm.mov(reg.a, absolute(table))", "e53412"),
    ("asm.mov(direct(port), reg.a)", "c4f4"),
    ("asm.mov(direct(low(paged)), reg.a)", "c4f4"),
    ("asm.mov(reg.a, imm8(high(table)))", "e812"),
    ("asm.cmp(reg.a, imm8(-1))", "68ff"),
    ("asm.call(absolute(table + 2))", "3f3612"),
])
def test_names_are_reached(line:str, code:str) -> None:
    """
    A name is written where a number is, its part taken where it is said.

    Args:
        line: the instruction
        code: its bytes
    """
    assert built(f"def tried():\n    {line}\n") == bytes.fromhex(code)

@pytest.mark.parametrize("line, message", [
    ("asm.mov(reg.a, direct(0x100))", "not in 0x0 to 0xff"),
    ("asm.mov(reg.a, direct(paged))", "not in 0x0 to 0xff"),
    ("asm.mov(reg.a, imm16(1))", "imm8"),
    ("asm.mov(reg.a, absolute8(1))", "no width"),
    ("asm.mov(reg.a, reg.a)", "no mov of reg.a, reg.a"),
    ("asm.set1(direct_bit(0x10, 8))", "0 to 7"),
    ("asm.tcall(vector(16))", "0 to 15"),
    ("asm.pcall(upper_page(0xFE00))", "not in 0xff00"),
    ("asm.not1(bit(0x2000, 1))", "not in 0x0 to 0x1fff"),
    ("asm.bra(relative(0x300))", "does not reach"),
    ("asm.mov(reg.a, 1)", "say its mode"),
])
def test_what_cannot_be_is_refused(line:str, message:str) -> None:
    """
    An operand out of range or of no opcode is refused, saying why.

    Args:
        line: the instruction
        message: what the refusal says
    """
    with pytest.raises(ValueError, match=message):
        built(f"def tried():\n    {line}\n")

def test_it_has_no_decoding_state() -> None:
    """
    An entry_state says nothing of the SPC700, and is refused.
    """
    isa:Any = make_isa()

    assert isa.assumed({}).mnemonic == "assume"

    with pytest.raises(ValueError, match="entry_state says nothing"):
        isa.initial_state({"p": 1})

def test_jumps_say_their_targets() -> None:
    """
    Branches, jumps and calls that say where they go are found, and an
    indirect jump is not.
    """
    isa:Any = make_isa()
    code:bytes = bytes.fromhex("2ffe" "5f0004" "4f20" "1f0004" "fe02")
    start:Any = Address("apu", None, START)
    found:list[Any] = isa.direct_targets(
        [glorp.address.AddressRange(start, START + len(code))],
        lambda _: code,
    )
    targets:list[tuple[int, int]] = []

    for at, target in found:
        if (at.offset in (0x200, 0x202, 0x205, 0x20A)):
            targets.append((at.offset, target.offset))

    assert targets == [
        (0x200, 0x200),
        (0x202, 0x400),
        (0x205, 0xFF20),
        (0x20A, 0x20E),
    ]

def test_no_bank_is_mirrored() -> None:
    """
    Checks that a bank to see a place through is refused: there are none.
    """
    place:Any = glorp.address.Address("apu", None, 0x200)

    with pytest.raises(ValueError, match="no banks"):
        make_isa().mirrored(place, 0)

@pytest.mark.parametrize("opcode", range(0x100))
def test_every_opcode_has_effects_and_cycles(opcode:int) -> None:
    """
    Each opcode, decoded, says what it touches and takes at least two
    cycles, the most no fewer.

    Args:
        opcode: which
    """
    isa:Any = make_isa()
    address:Any = glorp.address.Address("apu", None, 0x200)
    state:Any = isa.initial_state({})
    node, _ = isa.decode(
        bytes([opcode, 0x10, 0x20]),
        address,
        state,
        lambda found: None,
    )
    found:Any = isa.effects(node, state)
    fewest, most = isa.cycles(node, state)

    assert (found.stack in (-3, -2, -1, 0, 1, 2, 3))
    assert (fewest >= 2)
    assert ((most is None) or (most >= fewest))

@pytest.mark.parametrize("opcode, reads, writes, memory, stack", [
    (0xE4, "p.p", "a p.n p.z", "r", 0),
    (0xC4, "a p.p", "", "w", 0),
    (0x88, "a p.c", "a p.n p.v p.h p.z p.c", "", 0),
    (0x2D, "a sp", "sp", "", 1),
    (0x3F, "sp", "sp", "", 2),
    (0x1F, "x", "", "r", 0),
    (0xAF, "a p.p x", "x", "w", 0),
    (0x8E, "sp", "p.n p.v p.p p.b p.h p.i p.z p.c sp", "", -1),
    (0xCA, "p.c", "", "rw", 0),
    (0xBD, "x", "sp", "", 0),
    (0x9D, "sp", "x p.n p.z", "", 0),
    (0x2E, "a p.p", "", "r", 0),
    (0x0E, "a", "p.n p.z", "rw", 0),
    (0xDA, "y a p.p", "", "w", 0),
    (0x01, "sp", "sp", "r", 2),
])
def test_known_effects(
    opcode:int,
    reads:str,
    writes:str,
    memory:str,
    stack:int,
) -> None:
    """
    Checks what some opcodes read, write and push, as the manual says.

    Args:
        opcode: which
        reads: the registers and flags read
        writes: those written
        memory: "r", "w", both or neither, for what its operand names
        stack: bytes pushed, pulled as negative
    """
    found:Any = glorp.isa.spc700.effects.effects_of(
        glorp.isa.spc700.table.TABLE[opcode],
    )

    assert (found.reads == frozenset(reads.split()))
    assert (found.writes == frozenset(writes.split()))
    assert (found.reads_memory == ("r" in memory))
    assert (found.writes_memory == ("w" in memory))
    assert (found.stack == stack)

@pytest.mark.parametrize("opcode, cycles", [
    (0x00, (2, 2)),
    (0xD0, (2, 4)),
    (0x2F, (4, 4)),
    (0x9E, (12, 12)),
    (0xCF, (9, 9)),
    (0xFF, (3, None)),
    (0xDE, (6, 8)),
    (0x3F, (8, 8)),
    (0xC7, (7, 7)),
    (0x13, (5, 7)),
])
def test_known_cycles(opcode:int, cycles:tuple[int, int|None]) -> None:
    """
    Checks some opcodes' cycles, as the manual lists them.

    Args:
        opcode: which
        cycles: the fewest and the most
    """
    assert (glorp.isa.spc700.cycles.cycles_of(
        glorp.isa.spc700.table.TABLE[opcode],
    ) == cycles)

def test_an_assume_touches_nothing() -> None:
    """
    Checks that an assume has no effects and takes no time.
    """
    isa:Any = make_isa()
    node:Any = isa.assumed({})

    assert (isa.effects(node, None).reads == frozenset())
    assert (isa.cycles(node, None) == (0, 0))
