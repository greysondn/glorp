"""
Tests for MIPS I's registry, encoding and decoding.

Every word here was worked out by hand from the manual's field layouts. No
word or snippet is taken from a game.
"""

import functools
import random

import pytest

from ... import context

glorp = context.glorp
lexparse = glorp.lexparse
mips_i = glorp.isa.mips_i

ast = lexparse.ast
Address = glorp.address.Address

HERE:glorp.address.Address = Address("psx", None, 0x80012340)
"""
Where each instruction under test is.
"""

KNOWN:list[tuple[str, int]] = [
    ("add(reg.t0, reg.t1, reg.t2)", 0x012A4020),
    ("addu(reg.t0, reg.t1, reg.t2)", 0x012A4021),
    ("sub(reg.t0, reg.t1, reg.t2)", 0x012A4022),
    ("subu(reg.t0, reg.t1, reg.t2)", 0x012A4023),
    ("and_(reg.t0, reg.t1, reg.t2)", 0x012A4024),
    ("or_(reg.t0, reg.t1, reg.t2)", 0x012A4025),
    ("xor(reg.t0, reg.t1, reg.t2)", 0x012A4026),
    ("nor(reg.t0, reg.t1, reg.t2)", 0x012A4027),
    ("slt(reg.t0, reg.t1, reg.t2)", 0x012A402A),
    ("sltu(reg.t0, reg.t1, reg.t2)", 0x012A402B),
    ("sll(reg.t0, reg.t2, 3)", 0x000A40C0),
    ("srl(reg.t0, reg.t2, 3)", 0x000A40C2),
    ("sra(reg.t0, reg.t2, 3)", 0x000A40C3),
    ("sllv(reg.t0, reg.t2, reg.t1)", 0x012A4004),
    ("srlv(reg.t0, reg.t2, reg.t1)", 0x012A4006),
    ("srav(reg.t0, reg.t2, reg.t1)", 0x012A4007),
    ("mfhi(reg.t0)", 0x00004010),
    ("mflo(reg.t0)", 0x00004012),
    ("mthi(reg.t1)", 0x01200011),
    ("mtlo(reg.t1)", 0x01200013),
    ("mult(reg.t1, reg.t2)", 0x012A0018),
    ("multu(reg.t1, reg.t2)", 0x012A0019),
    ("div(reg.t1, reg.t2)", 0x012A001A),
    ("divu(reg.t1, reg.t2)", 0x012A001B),
    ("syscall(0)", 0x0000000C),
    ("break_(0x1c00)", 0x0007000D),
    ("jr(reg.ra)", 0x03E00008),
    ("jalr(reg.ra, reg.t9)", 0x0320F809),
    ("j(0x80100000)", 0x08040000),
    ("jal(0x80100000)", 0x0C040000),
    ("beq(reg.t1, reg.t2, 0x80012350)", 0x112A0003),
    ("bne(reg.t1, reg.t2, 0x80012350)", 0x152A0003),
    ("blez(reg.t1, 0x80012350)", 0x19200003),
    ("bgtz(reg.t1, 0x80012350)", 0x1D200003),
    ("bltz(reg.t1, 0x80012350)", 0x05200003),
    ("bgez(reg.t1, 0x80012350)", 0x05210003),
    ("addi(reg.t0, reg.t1, -4)", 0x2128FFFC),
    ("addiu(reg.t0, reg.t1, -4)", 0x2528FFFC),
    ("slti(reg.t0, reg.t1, -4)", 0x2928FFFC),
    ("sltiu(reg.t0, reg.t1, -4)", 0x2D28FFFC),
    ("andi(reg.t0, reg.t1, 0xfffc)", 0x3128FFFC),
    ("ori(reg.t0, reg.t1, 0xfffc)", 0x3528FFFC),
    ("xori(reg.t0, reg.t1, 0xfffc)", 0x3928FFFC),
    ("lui(reg.t0, 0x8001)", 0x3C088001),
    ("lb(reg.t0, offset(-4, reg.t1))", 0x8128FFFC),
    ("lh(reg.t0, offset(-4, reg.t1))", 0x8528FFFC),
    ("lwl(reg.t0, offset(-4, reg.t1))", 0x8928FFFC),
    ("lw(reg.t0, offset(-4, reg.t1))", 0x8D28FFFC),
    ("lbu(reg.t0, offset(-4, reg.t1))", 0x9128FFFC),
    ("lhu(reg.t0, offset(-4, reg.t1))", 0x9528FFFC),
    ("lwr(reg.t0, offset(-4, reg.t1))", 0x9928FFFC),
    ("sb(reg.t0, offset(-4, reg.t1))", 0xA128FFFC),
    ("sh(reg.t0, offset(-4, reg.t1))", 0xA528FFFC),
    ("swl(reg.t0, offset(-4, reg.t1))", 0xA928FFFC),
    ("sw(reg.t0, offset(-4, reg.t1))", 0xAD28FFFC),
    ("swr(reg.t0, offset(-4, reg.t1))", 0xB928FFFC),
    ("mfc0(reg.t0, reg.cop0_data12)", 0x40086000),
    ("mtc0(reg.t0, reg.cop0_data12)", 0x40886000),
    ("mfc2(reg.t0, reg.cop2_data9)", 0x48084800),
    ("cfc2(reg.t0, reg.cop2_control31)", 0x4848F800),
    ("mtc2(reg.t0, reg.cop2_data9)", 0x48884800),
    ("ctc2(reg.t0, reg.cop2_control31)", 0x48C8F800),
    ("cop2(0x180001)", 0x4A180001),
    ("lwc2(reg.cop2_data9, offset(-4, reg.t1))", 0xC929FFFC),
    ("swc2(reg.cop2_data9, offset(-4, reg.t1))", 0xE929FFFC),
]
"""
Every registered instruction as it is written, and its word at HERE.
"""

def node_of(text:str) -> ast.ASTInstruction:
    """
    Parse one instruction.

    Args:
        text: it, without its "asm."

    Returns:
        its node
    """
    tree:ast.AST = lexparse.Parser().parse(
        lexparse.Lexer().tokenize(f"def a():\n    asm.{text}\n"),
        main_isa="mips_i",
    )
    ret:ast.ASTInstruction = tree.body[0].body[0]

    return ret

def text_of(node:ast.ASTInstruction) -> str:
    """
    Print one instruction.

    Args:
        node: the node

    Returns:
        its text, without its "asm."
    """
    function:ast.ASTFunctionDef = ast.ASTFunctionDef("a", isa="mips_i")
    function.add_node(node)
    tree:ast.AST = ast.AST()
    tree.add_node(function)

    line:str = lexparse.Printer().print_tree(tree).splitlines()[1]
    ret:str = line.strip().removeprefix("asm.")

    return ret

def nowhere(reference:ast.ASTReference) -> glorp.address.Address:
    """
    Refuse to find any name.

    Args:
        reference: what was looked up

    Raises:
        LookupError: always
    """
    raise LookupError(reference.name)

def unnamed(address:glorp.address.Address) -> None:
    """
    Have a name for no address, so that numbers are written.

    Args:
        address: what was asked about
    """
    pass

def encoded(
    text:str,
    at:glorp.address.Address=HERE,
    lookup:glorp.contract.Lookup=nowhere,
) -> int:
    """
    Encode one instruction.

    Args:
        text: it, without its "asm."
        at: where it is
        lookup: answers where a name is

    Returns:
        its word
    """
    code:bytes = mips_i.InstructionSet().encode(
        node_of(text),
        at,
        None,
        lookup,
    )
    ret:int = int.from_bytes(code, "little")

    return ret

def decoded(word:int, at:glorp.address.Address=HERE) -> ast.ASTInstruction:
    """
    Decode one word.

    Args:
        word: the word
        at: where it is

    Returns:
        its node
    """
    node, length = mips_i.InstructionSet().decode(
        word.to_bytes(4, "little"),
        at,
        None,
        unnamed,
    )
    assert (length == 4)

    ret:ast.ASTInstruction = node

    return ret

def named_at(
    offset:int,
    reference:ast.ASTReference,
) -> glorp.address.Address:
    """
    Find every name at one offset, plus its addend.

    Args:
        offset: the offset
        reference: what was looked up

    Returns:
        the address
    """
    ret:glorp.address.Address = Address("psx", None, offset).plus(
        reference.addend
    )

    return ret

@pytest.mark.parametrize("text,word", KNOWN)
def test_known_words_go_both_ways(text:str, word:int) -> None:
    """
    Checks each registered instruction against its hand-worked word, and
    that the word prints back as exactly that text.
    """
    assert (encoded(text) == word)
    assert (text_of(decoded(word)) == text)

def test_every_registered_instruction_has_a_known_word() -> None:
    """
    Checks that nothing is registered without a word to check it by.
    """
    mnemonics:set[str] = set()

    for text, _ in KNOWN:
        mnemonics.add(node_of(text).mnemonic)

    assert (len(mnemonics) == len(KNOWN))
    assert (len(mips_i.InstructionSet().registry) == len(KNOWN))

@pytest.mark.parametrize("text,word", KNOWN)
def test_no_bit_is_lost_through_text(text:str, word:int) -> None:
    """
    Checks that a word with any bits in its open and ignored fields comes
    back the same through decode, print, parse and encode.
    """
    registry:mips_i.Registry = mips_i.InstructionSet().registry
    definition, _ = registry.named(node_of(text).mnemonic)
    open_bits:int = 0xFFFFFFFF & ~definition.mask
    rng:random.Random = random.Random(word)
    fills:list[int] = [0, 0xFFFFFFFF, 0x55555555, 0xAAAAAAAA]

    for _ in range(50):
        fills.append(rng.getrandbits(32))

    for fill in fills:
        changed:int = definition.match | (fill & open_bits)

        assert (encoded(text_of(decoded(changed))) == changed)

def test_an_ignored_field_prints_only_when_it_is_not_zero() -> None:
    """
    Checks the trailing operand that keeps an ignored field's bits.
    """
    assert (text_of(decoded(0x3C688001)) == "lui(reg.t0, 0x8001, rs(3))")
    assert (encoded("lui(reg.t0, 0x8001, rs(3))") == 0x3C688001)
    assert (encoded("lui(reg.t0, 0x8001, rs(0))") == 0x3C088001)

@pytest.mark.parametrize(
    "text",
    [
        "lui(reg.t0, 0x8001, rd(3))",
        "lui(reg.t0, 0x8001, rs(3), rs(3))",
        "lui(reg.t0, 0x8001, rs(reg.t0))",
        "lui(reg.t0, 0x8001, rs(0x20))",
        "lui(reg.t0, 0x8001, 3)",
    ],
)
def test_only_ignored_fields_may_follow(text:str) -> None:
    """
    Checks that a trailing operand is one ignored field, once, in range.
    """
    with pytest.raises(ValueError):
        encoded(text)

@pytest.mark.parametrize(
    "text",
    [
        "addu(reg.t0, reg.t1)",
        "addu(reg.t0, reg.t1, 3)",
        "addu(reg.t0, reg.t1, reg.cop2_data9)",
        "addu(reg.t0, reg.t1, reg.t20)",
        "mfc2(reg.t0, reg.cop2_control9)",
        "mfc2(reg.t0, 9)",
        "lw(reg.t0, reg.t1)",
        "lw(reg.t0, index(-4, reg.t1))",
        "lw(reg.t0, offset16(-4, reg.t1))",
        "lw(reg.t0, offset(-4))",
        "jalr(reg.t9)",
        "sll(reg.t0, reg.t1, 32)",
        "sll(reg.t0, reg.t1, -1)",
        "break_(0x100000)",
        "cop2(0x2000000)",
    ],
)
def test_what_is_misshapen_is_refused(text:str) -> None:
    """
    Checks that a wrong shape, register or size is an error and is never
    squeezed into the word.
    """
    with pytest.raises(ValueError):
        encoded(text)

def test_a_signed_immediate_is_written_signed() -> None:
    """
    Checks both edges of a signed field, and that the raw bits of a
    negative are refused with the number to write.
    """
    assert (encoded("addiu(reg.t0, reg.t1, 0x7fff)") == 0x25287FFF)
    assert (encoded("addiu(reg.t0, reg.t1, -0x8000)") == 0x25288000)

    with pytest.raises(ValueError, match="written -0x4"):
        encoded("addiu(reg.t0, reg.t1, 0xfffc)")

    with pytest.raises(ValueError):
        encoded("addiu(reg.t0, reg.t1, -0x8001)")

    with pytest.raises(ValueError):
        encoded("ori(reg.t0, reg.t1, -1)")

def test_a_branch_reaches_its_limits_and_no_further() -> None:
    """
    Checks the furthest branch each way and one word past each.
    """
    slot:int = HERE.offset + 4
    furthest:int = slot + 0x1FFFC
    back:int = slot - 0x20000

    assert (encoded(f"bgez(reg.t1, {furthest:#x})") == 0x05217FFF)
    assert (encoded(f"bgez(reg.t1, {back:#x})") == 0x05218000)

    for target in (furthest + 4, back - 4, slot + 2):
        with pytest.raises(ValueError):
            encoded(f"bgez(reg.t1, {target:#x})")

def test_a_jump_takes_its_region_from_the_delay_slot() -> None:
    """
    Checks that the top four bits are the slot's, which at a region's last
    word are the next region's.
    """
    last:glorp.address.Address = Address("psx", None, 0x8FFFFFFC)

    assert (encoded("j(0x90000000)", at=last) == 0x08000000)
    assert (text_of(decoded(0x08000000, at=last)) == "j(0x90000000)")

    for text in ("j(0x80000000)", "j(0x90000002)"):
        with pytest.raises(ValueError):
            encoded(text, at=last)

    # An address pasted below 2 MB is never quietly changed in code.
    with pytest.raises(ValueError):
        encoded("jal(0x12340)")

@pytest.mark.parametrize(
    "offset,high,carried,low",
    [
        (0x80017FFC, 0x8001, 0x8001, 0x7FFC),
        (0x80018000, 0x8001, 0x8002, 0x8000),
        (0x8001FFFC, 0x8001, 0x8002, 0xFFFC),
        (0xFFFF8000, 0xFFFF, 0x0000, 0x8000),
    ],
)
def test_the_parts_of_an_address(
    offset:int,
    high:int,
    carried:int,
    low:int,
) -> None:
    """
    Checks low, high and carried high, around where the low half turns
    negative.
    """
    lookup:glorp.contract.Lookup = functools.partial(named_at, offset)
    lui:int = 0x3C080000
    addiu:int = 0x25280000

    assert (encoded("lui(reg.t0, high(a.b))", lookup=lookup) == lui | high)
    assert (
        encoded("lui(reg.t0, carried_high(a.b))", lookup=lookup) ==
        lui | carried
    )
    assert (
        encoded("addiu(reg.t0, reg.t1, low(a.b))", lookup=lookup) ==
        addiu | low
    )

def test_the_other_names_of_a_register_reach_the_same_one() -> None:
    """
    Checks that numbers and other names encode alike, and that decoding
    always prints the one name.
    """
    word:int = encoded("addu(reg.fp, reg.sp, reg.zero)")

    assert (encoded("addu(reg.s8, reg.r29, reg.r0)") == word)
    assert (text_of(decoded(word)) == "addu(reg.fp, reg.sp, reg.zero)")

@pytest.mark.parametrize(
    "word,words_in_error",
    [
        (0x0000002D, "op 0x00 \\(SPECIAL\\), funct 0x2d"),
        (0x04300001, "op 0x01 \\(REGIMM\\), rt 0x10 \\(BLTZAL\\)"),
        (0x42000010, "op 0x10 \\(COP0\\), command 0x10"),
        (0x44080000, "op 0x11 \\(COP1\\), rs 0x00 \\(MF\\)"),
        (0xFC000000, "op 0x3f"),
    ],
)
def test_decoding_what_is_not_registered_says_what_to_add(
    word:int,
    words_in_error:str,
) -> None:
    """
    Checks that the error names the codes and the address.
    """
    with pytest.raises(LookupError, match=words_in_error) as caught:
        decoded(word)

    assert ("0x80012340" in str(caught.value))

def test_encoding_what_is_not_registered_names_it() -> None:
    """
    Checks that the error names the mnemonic.
    """
    with pytest.raises(LookupError, match="'rfe'"):
        encoded("rfe()")

def test_an_exact_command_wins_over_the_general_one() -> None:
    """
    Checks that a definition which fixes more bits may be added beside the
    general one and is what decoding then finds.
    """
    back_end:mips_i.InstructionSet = mips_i.InstructionSet()
    asm = glorp.isa.mips_i.asm
    fields:tuple[object, ...] = (
        asm.operand.OpOperand(asm.operand.OpCode.COP2),
        asm.operand.CoOperand(1),
        asm.operand.CofunOperand(0x180001),
    )
    named:asm.definition.Definition = asm.definition.Definition(
        "rtps",
        "a made up name for one command",
        fields,
    )
    back_end.registry.add(named)

    assert (back_end.registry.find(0x4A180001)[0] is named)
    assert (back_end.registry.find(0x4A180002)[0] is not named)

    # Neither twice, nor two that could be one word.
    with pytest.raises(ValueError):
        back_end.registry.add(named)

    with pytest.raises(ValueError):
        back_end.registry.add(asm.definition.Definition(
            "again",
            "the same word by another name",
            named.fields,
        ))

    # A registry is one back end's own.
    assert (len(mips_i.InstructionSet().registry) == len(KNOWN))

def test_an_instruction_is_on_a_word() -> None:
    """
    Checks that code off a word's boundary is refused both ways.
    """
    off:glorp.address.Address = HERE.plus(2)

    with pytest.raises(ValueError):
        encoded("jr(reg.ra)", at=off)

    with pytest.raises(ValueError):
        decoded(0x03E00008, at=off)

def test_byte_order_belongs_to_the_back_end() -> None:
    """
    Checks a big endian MIPS I writes the same word the other way round.
    """
    code:bytes = mips_i.InstructionSet(byte_order="big").encode(
        node_of("jr(reg.ra)"),
        HERE,
        None,
        nowhere,
    )

    assert (code == 0x03E00008.to_bytes(4, "big"))
