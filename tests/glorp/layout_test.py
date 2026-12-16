"""
Tests for layout and the decoder: M2's test, that a function rebuilds
byte-identical.

The "user's copy" in each is assembled from made-up source.
"""

import functools

import pytest

from .. import context

glorp = context.glorp
lexparse = glorp.lexparse

ast = lexparse.ast
Address = glorp.address.Address
AddressRange = glorp.address.AddressRange

START:glorp.address.Address = Address("psx", None, 0x80100000)
"""
Where the made-up function is.
"""

MOVED:glorp.address.Address = Address("psx", None, 0x80180000)
"""
Somewhere else in RAM.
"""

HELPER:glorp.address.Address = Address("psx", None, 0x80020000)
"""
A function that is already there.
"""

COUNTER:glorp.address.Address = Address("psx", None, 0x8007FFF0)
"""
A variable, at an address whose low half reads as negative.
"""

SYMBOLS:dict[str, glorp.address.Address] = {
    "game.counter": COUNTER,
    "game.helper":  HELPER,
}
"""
The names the made-up source uses.
"""

NAMES:dict[glorp.address.Address, str] = {
    HELPER: "game.helper",
}
"""
The same function, for decoding.
"""

HELPER_CODE:bytes = bytes.fromhex("0800e003 00000000")
"""
The helper: jr ra, and a no-op. Worked out by hand.
"""

MADE_UP:str = (
    "def count_up():" + "\n" +
    "    asm.addiu(reg.sp, reg.sp, -0x18)" + "\n" +
    "    asm.sw(reg.ra, offset(0x10, reg.sp))" + "\n" +
    "    asm.lui(reg.t0, carried_high(game.counter))" + "\n" +
    "    asm.lw(reg.t1, offset(low(game.counter), reg.t0))" + "\n" +
    "    asm.sll(reg.zero, reg.zero, 0)" + "\n" +
    "    label(\"again\")" + "\n" +
    "    asm.addiu(reg.t1, reg.t1, -1)" + "\n" +
    "    asm.bgtz(reg.t1, \"again\")" + "\n" +
    "    asm.sll(reg.zero, reg.zero, 0)" + "\n" +
    "    asm.beq(reg.t1, reg.zero, \"done\")" + "\n" +
    "    asm.sll(reg.zero, reg.zero, 0)" + "\n" +
    "    asm.jal(game.helper)" + "\n" +
    "    asm.lui(reg.a0, 0x1f80, rs(3))" + "\n" +
    "    label(\"done\")" + "\n" +
    "    asm.lw(reg.ra, offset(0x10, reg.sp))" + "\n" +
    "    asm.addiu(reg.sp, reg.sp, 0x18)" + "\n" +
    "    asm.jr(reg.ra)" + "\n" +
    "    asm.sll(reg.zero, reg.zero, 0)" + "\n"
)
"""
A function with a load, a branch each way, a call, the halves of an
address and an ignored field.
"""

HAZARD:str = (
    "def too_soon():" + "\n" +
    "    asm.mtc2(reg.t0, reg.cop2_data0)" + "\n" +
    "    asm.cop2(0x180001)" + "\n" +
    "    asm.jr(reg.ra)" + "\n" +
    "    asm.sll(reg.zero, reg.zero, 0)" + "\n"
)
"""
A function that breaks a rule, as a game's own may.
"""

def parsed(source:str, namespace:str="game") -> ast.ASTFunctionDef:
    """
    Parse source that holds one function.

    Args:
        source: the source
        namespace: its namespace

    Returns:
        the function
    """
    tree:ast.AST = lexparse.Parser().parse(
        lexparse.Lexer().tokenize(source),
        namespace=namespace,
        main_isa="mips_i",
    )
    ret:ast.ASTFunctionDef = tree.body[0]

    return ret

def through_text(function:ast.ASTFunctionDef) -> ast.ASTFunctionDef:
    """
    Print a function and parse it back, keeping nothing else.

    Args:
        function: the function

    Returns:
        what came back
    """
    tree:ast.AST = ast.AST()
    tree.add_node(function)
    ret:ast.ASTFunctionDef = parsed(
        lexparse.Printer().print_tree(tree),
        function.namespace,
    )

    return ret

def copy_read(
    copy:dict[glorp.address.Address, bytes],
    wanted:glorp.address.AddressRange,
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
        held:glorp.address.AddressRange = AddressRange(
            start,
            start.offset + len(code),
        )

        if ((held.contains(wanted.start)) and (wanted.end <= held.end)):
            first:int = wanted.start.offset - start.offset
            ret = code[first:first + wanted.length]

    return ret

def layout_of(
    copy:dict[glorp.address.Address, bytes],
) -> glorp.layout.Layout:
    """
    Make an empty layout over a user's copy.

    Args:
        copy: the copy

    Returns:
        the layout
    """
    ret:glorp.layout.Layout = glorp.layout.Layout(
        [glorp.isa.mips_i.InstructionSet()],
        symbols=SYMBOLS,
        read_source=functools.partial(copy_read, copy),
    )

    return ret

def built(
    function:ast.ASTFunctionDef,
    copy:dict[glorp.address.Address, bytes],
    start:glorp.address.Address=START,
    found:glorp.address.AddressRange|None=None,
) -> bytes:
    """
    Lay out and encode one function.

    Args:
        function: the function
        copy: the user's copy
        start: where it goes
        found: where the copy has it, or None

    Returns:
        its bytes
    """
    layout:glorp.layout.Layout = layout_of(copy)
    layout.add(function, start, found)

    ret:bytes = layout.build()[0]["code"]

    return ret

def decoder_of(
    copy:dict[glorp.address.Address, bytes],
) -> glorp.decoder.Decoder:
    """
    Make a decoder over a user's copy.

    Args:
        copy: the copy

    Returns:
        the decoder
    """
    ret:glorp.decoder.Decoder = glorp.decoder.Decoder(
        glorp.isa.mips_i.InstructionSet(),
        functools.partial(copy_read, copy),
        NAMES,
    )

    return ret

def made_up_game() -> dict[glorp.address.Address, bytes]:
    """
    Assemble the made-up game.

    Returns:
        its copy: the helper and the function
    """
    ret:dict[glorp.address.Address, bytes] = {HELPER: HELPER_CODE}
    ret[START] = built(parsed(MADE_UP), dict(ret))

    return ret

def words_of(code:bytes) -> list[int]:
    """
    Cut bytes into words.

    Args:
        code: the bytes

    Returns:
        the words
    """
    ret:list[int] = []

    for first in range(0, len(code), 4):
        ret.append(int.from_bytes(code[first:first + 4], "little"))

    return ret

def test_a_function_rebuilds_byte_identical() -> None:
    """
    Checks decode, print, parse, layout and encode give the same bytes,
    with every annotation lost on the way.
    """
    copy:dict[glorp.address.Address, bytes] = made_up_game()
    found:glorp.address.AddressRange = AddressRange(
        START,
        START.offset + len(copy[START]),
    )
    function:ast.ASTFunctionDef = through_text(
        decoder_of(copy).decode("count_up", found, "game")
    )

    assert (built(function, copy, found=found) == copy[START])

def test_the_text_of_a_decoded_function() -> None:
    """
    Checks that jumps inside are labels, a known call is its name, and the
    origin is a comment.
    """
    copy:dict[glorp.address.Address, bytes] = made_up_game()
    found:glorp.address.AddressRange = AddressRange(
        START,
        START.offset + len(copy[START]),
    )
    tree:ast.AST = ast.AST()
    tree.add_node(decoder_of(copy).decode("count_up", found, "game"))
    text:str = lexparse.Printer().print_tree(tree)

    assert (text.startswith("# from psx 0x80100000 to 0x80100040\n"))
    assert ("label(\"at_80100014\")" in text)
    assert ("asm.bgtz(reg.t1, \"at_80100014\")" in text)
    assert ("asm.jal(game.helper)" in text)
    assert ("asm.lui(reg.a0, 0x1f80, rs(3))" in text)

def test_a_moved_function_differs_only_in_its_references() -> None:
    """
    Checks that a move within one region changes nothing: the call names
    the same place, and the branches inside it are labels.
    """
    copy:dict[glorp.address.Address, bytes] = made_up_game()
    found:glorp.address.AddressRange = AddressRange(
        START,
        START.offset + len(copy[START]),
    )
    function:ast.ASTFunctionDef = through_text(
        decoder_of(copy).decode("count_up", found, "game")
    )

    assert (built(function, copy, MOVED, found) == copy[START])

def test_a_branch_to_outside_follows_a_move() -> None:
    """
    Checks that a branch out of a function is re-aimed and nothing else
    changes.
    """
    source:str = (
        "def leaves():" + "\n" +
        "    asm.beq(reg.a0, reg.a1, 0x80100100)" + "\n" +
        "    asm.sll(reg.zero, reg.zero, 0)" + "\n" +
        "    asm.jr(reg.ra)" + "\n" +
        "    asm.sll(reg.zero, reg.zero, 0)" + "\n"
    )
    here:list[int] = words_of(built(parsed(source), {}))
    later:list[int] = words_of(built(parsed(source), {}, START.plus(0x20)))

    assert (here[0] - later[0] == 8)
    assert (here[1:] == later[1:])

def test_a_jump_inside_follows_a_move() -> None:
    """
    Checks that a jump within a function, which holds a whole address, is
    re-aimed at where the function now is.
    """
    source:str = (
        "def loops():" + "\n" +
        "    asm.sll(reg.zero, reg.zero, 0)" + "\n" +
        "    label(\"again\")" + "\n" +
        "    asm.j(\"again\")" + "\n" +
        "    asm.sll(reg.zero, reg.zero, 0)" + "\n"
    )
    raw:bytes = built(parsed(source), {})
    copy:dict[glorp.address.Address, bytes] = {START: raw}
    found:glorp.address.AddressRange = AddressRange(START, START.offset + 12)
    function:ast.ASTFunctionDef = through_text(
        decoder_of(copy).decode("loops", found, "game")
    )

    assert (words_of(raw)[1] == 0x08040001)
    assert (words_of(built(function, copy, MOVED, found))[1] == 0x08060001)

def test_a_jump_through_a_register_is_not_moved() -> None:
    """
    Checks that such a function rebuilds where it was and is refused
    anywhere else, as its targets would be in the old body.
    """
    source:str = (
        "def switches():" + "\n" +
        "    asm.jr(reg.v0)" + "\n" +
        "    asm.sll(reg.zero, reg.zero, 0)" + "\n"
    )
    raw:bytes = built(parsed(source), {})
    copy:dict[glorp.address.Address, bytes] = {START: raw}
    found:glorp.address.AddressRange = AddressRange(START, START.offset + 8)

    assert (built(parsed(source), copy, found=found) == raw)

    with pytest.raises(ValueError, match="cannot be moved"):
        built(parsed(source), copy, MOVED, found)

    # A return and a call through a register both come back right.
    safe:str = (
        "def calls():" + "\n" +
        "    asm.jalr(reg.ra, reg.t9)" + "\n" +
        "    asm.sll(reg.zero, reg.zero, 0)" + "\n" +
        "    asm.jr(reg.ra)" + "\n" +
        "    asm.sll(reg.zero, reg.zero, 0)" + "\n"
    )
    safe_raw:bytes = built(parsed(safe), {})
    safe_copy:dict[glorp.address.Address, bytes] = {START: safe_raw}
    safe_found:glorp.address.AddressRange = AddressRange(
        START,
        START.offset + 16,
    )

    assert (built(parsed(safe), safe_copy, MOVED, safe_found) == safe_raw)

def test_memory_is_what_is_written_over_the_copy() -> None:
    """
    Checks what is seen inside, beside and partly across what is written.
    """
    copy:dict[glorp.address.Address, bytes] = {START: bytes(range(32))}
    memory:glorp.layout.Memory = glorp.layout.Memory(
        [
            glorp.layout.Emitted(address=START.plus(8), code=b"abcd"),
            glorp.layout.Emitted(address=START.plus(16), code=b"efgh"),
        ],
        functools.partial(copy_read, copy),
    )
    seen:dict[int, bytes|None] = {}

    for distance in (4, 6, 8, 10, 12, 16, 20):
        seen[distance] = memory.read(AddressRange(
            START.plus(distance),
            START.offset + distance + 4,
        ))

    assert (seen == {
        4:  bytes(range(4, 8)),
        6:  None,
        8:  b"abcd",
        10: None,
        12: bytes(range(12, 16)),
        16: b"efgh",
        20: bytes(range(20, 24)),
    })

def test_the_known_bytes_of_the_design_example() -> None:
    """
    Checks count_up, as intermediate-language.md writes it, against words
    worked out by hand.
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

    assert (words_of(built(parsed(source), {})) == [
        0x3C088008,
        0x8D09FFF0,
        0x00000000,
        0x25290001,
        0x03E00008,
        0xAD09FFF0,
    ])

def test_the_games_own_code_is_right_as_found() -> None:
    """
    Checks that a hazard the user's copy has still rebuilds and moves, and
    that the same code written new is an error.
    """
    raw:bytes = bytes.fromhex("00008848 0100184a 0800e003 00000000")
    copy:dict[glorp.address.Address, bytes] = {START: raw}
    found:glorp.address.AddressRange = AddressRange(START, START.offset + 16)
    function:ast.ASTFunctionDef = through_text(
        decoder_of(copy).decode("too_soon", found, "game")
    )

    assert (built(function, copy, found=found) == raw)
    assert (built(function, copy, MOVED, found) == raw)

    with pytest.raises(ValueError, match="GTE write"):
        built(parsed(HAZARD), {})

def test_an_edit_is_checked_for_just_what_it_added() -> None:
    """
    Checks that one more of a hazard the copy has once is an error.
    """
    raw:bytes = bytes.fromhex("00008848 0100184a 0800e003 00000000")
    copy:dict[glorp.address.Address, bytes] = {START: raw}
    found:glorp.address.AddressRange = AddressRange(START, START.offset + 16)
    twice:str = HAZARD.replace(
        "    asm.jr",
        (
            "    asm.mtc2(reg.t0, reg.cop2_data0)" + "\n" +
            "    asm.cop2(0x180001)" + "\n" +
            "    asm.jr"
        ),
    )

    with pytest.raises(ValueError) as caught:
        built(parsed(twice), copy, found=found)

    assert (str(caught.value).count("GTE write") == 1)

def test_hand_written_code_is_never_changed() -> None:
    """
    Checks that a broken rule gives no bytes, and says where the no-op
    goes.
    """
    source:str = HAZARD.replace(
        "mtc2(reg.t0, reg.cop2_data0)",
        "lw(reg.t0, offset(0, reg.a0))",
    ).replace("cop2(0x180001)", "addu(reg.v0, reg.t0, reg.zero)")

    with pytest.raises(ValueError, match="put 1 x asm.sll"):
        built(parsed(source), {})

def test_inline_data_comes_from_the_users_copy() -> None:
    """
    Checks that annotated data decodes to a range, never to bytes, and
    rebuilds and moves.
    """
    raw:bytes = bytes.fromhex("02000010 00000000 ffffffff 0800e003 00000000")
    copy:dict[glorp.address.Address, bytes] = {START: raw}
    found:glorp.address.AddressRange = AddressRange(START, START.offset + 20)
    inline:glorp.address.AddressRange = AddressRange(
        START.plus(8),
        START.offset + 12,
    )
    tree:ast.AST = ast.AST()
    tree.add_node(decoder_of(copy).decode("skips", found, "game", [inline]))
    text:str = lexparse.Printer().print_tree(tree)

    assert ("data(\"bytes\", 4, source(0x80100008, 0x8010000c))" in text)
    assert ("ffffffff" not in text)
    assert (built(parsed(text), copy, found=found) == raw)
    assert (built(parsed(text), copy, MOVED, found) == raw)

    with pytest.raises(LookupError, match="kind: inline_data, length: 4"):
        decoder_of(copy).decode("skips", found)

def test_a_jump_into_data_cuts_it_for_the_label() -> None:
    """
    Checks that a label can land inside annotated data.
    """
    raw:bytes = bytes.fromhex("02000010 00000000 ffffffff 0800e003 00000000")
    copy:dict[glorp.address.Address, bytes] = {START: raw}
    found:glorp.address.AddressRange = AddressRange(START, START.offset + 20)
    inline:glorp.address.AddressRange = AddressRange(
        START.plus(8),
        START.offset + 20,
    )
    function:ast.ASTFunctionDef = decoder_of(copy).decode(
        "skips",
        found,
        inline_data=[inline],
    )

    assert (len(function.body) == 5)
    assert (isinstance(function.body[3], ast.ASTLabel))
    assert (function.body[3].name == "at_8010000c")

def test_functions_find_each_other_before_either_is_encoded() -> None:
    """
    Checks a forward reference, a bare name in the same namespace, and
    packing one after another.
    """
    first:str = (
        "def first():" + "\n" +
        "    asm.j(second)" + "\n" +
        "    asm.sll(reg.zero, reg.zero, 0)" + "\n"
    )
    second:str = (
        "def second():" + "\n" +
        "    asm.jr(reg.ra)" + "\n" +
        "    asm.sll(reg.zero, reg.zero, 0)" + "\n"
    )
    layout:glorp.layout.Layout = layout_of({})
    placed:glorp.layout.Placement = layout.add(parsed(first), START)
    layout.add(parsed(second), placed.end)
    emitted:list[glorp.layout.Emitted] = layout.build()

    assert (emitted[1]["address"] == START.plus(8))
    assert (words_of(emitted[0]["code"])[0] == 0x08040002)

def test_a_placed_function_is_at_its_new_address() -> None:
    """
    Checks that a name placed here wins over where it already was.
    """
    caller:str = (
        "def caller():" + "\n" +
        "    asm.j(helper)" + "\n" +
        "    asm.sll(reg.zero, reg.zero, 0)" + "\n"
    )
    helper:str = (
        "def helper():" + "\n" +
        "    asm.jr(reg.ra)" + "\n" +
        "    asm.sll(reg.zero, reg.zero, 0)" + "\n"
    )
    layout:glorp.layout.Layout = layout_of({})
    layout.add(parsed(caller), START)
    layout.add(parsed(helper), MOVED)

    assert (words_of(layout.build()[0]["code"])[0] == 0x08060000)

@pytest.mark.parametrize(
    "line,error",
    [
        ("asm.jal(game.missing)", "'game.missing' is not bound"),
        ("asm.j(\"nowhere\")", "'nowhere' is not bound"),
        ("asm.rfe()", "no 'rfe' registered"),
    ],
)
def test_what_is_not_bound_is_named(line:str, error:str) -> None:
    """
    Checks that a missing name fails at the point of use, saying where.
    """
    source:str = f"def broken():\n    {line}\n"

    with pytest.raises(LookupError, match=error) as caught:
        built(parsed(source), {})

    assert ("game.broken, statement 1" in str(caught.value))

def test_nothing_is_built_unless_all_is() -> None:
    """
    Checks that one bad function stops the whole pool.
    """
    layout:glorp.layout.Layout = layout_of({})
    layout.add(parsed("def fine():\n    data(\"uint\", 4, 7)\n"), START)
    layout.add(parsed("def broken():\n    asm.jal(missing)\n"), MOVED)

    with pytest.raises(LookupError):
        layout.build()

def test_layout_refuses_what_lands_on_another() -> None:
    """
    Checks overlaps, a name placed twice and a label defined twice.
    """
    layout:glorp.layout.Layout = layout_of({})
    layout.add(parsed("def first():\n    data(\"uint\", 8, 1, 2)\n"), START)

    with pytest.raises(ValueError, match="lands on"):
        layout.add(
            parsed("def other():\n    data(\"uint\", 4, 1)\n"),
            START.plus(4),
        )

    with pytest.raises(ValueError, match="placed already"):
        layout.add(parsed("def first():\n    data(\"uint\", 4, 1)\n"), MOVED)

    with pytest.raises(ValueError, match="twice"):
        layout.add(
            parsed("def again():\n    label(\"x\")\n    label(\"x\")\n"),
            MOVED,
        )

def test_a_call_waits_for_lowering() -> None:
    """
    Checks that the portable level is refused and never passed over.
    """
    layout:glorp.layout.Layout = layout_of({})

    with pytest.raises(NotImplementedError, match="lowered"):
        layout.add(parsed("def calls():\n    helper()\n"), START)

@pytest.mark.parametrize(
    "line,code",
    [
        ("data(\"bytes\", 3, 1, 2, 255)", "01 02 ff"),
        ("data(\"uint\", 4, game.counter)", "f0 ff 07 80"),
        ("data(\"uint\", 4, game.counter + 4)", "f4 ff 07 80"),
        ("data(\"uint\", 4, 1, 2)", "01 00 02 00"),
        ("data(\"int\", 2, -2)", "fe ff"),
        ("data(\"uint\", 2, low(game.counter))", "f0 ff"),
        ("data(\"uint\", 2, high(game.counter))", "07 80"),
    ],
)
def test_written_data_is_encoded(line:str, code:str) -> None:
    """
    Checks the formats a person can write.
    """
    function:ast.ASTFunctionDef = parsed(f"def table():\n    {line}\n")

    assert (built(function, {}) == bytes.fromhex(code))

@pytest.mark.parametrize(
    "line",
    [
        "data(\"bytes\", 4, 1, 2)",
        "data(\"uint\", 3, 1, 2)",
        "data(\"uint\", 1, 256)",
        "data(\"int\", 1, 128)",
        "data(\"uint\", 4, -1)",
        "data(\"uint\", 4, low(game.counter))",
        "data(\"uint\", 2, bank(game.counter))",
    ],
)
def test_data_that_does_not_fit_is_refused(line:str) -> None:
    """
    Checks that values are never cut or padded to fit.
    """
    with pytest.raises(ValueError):
        built(parsed(f"def table():\n    {line}\n"), {})
