"""
Tests that code lowered to the 65816 does what its portable body means.

It runs on the trace, beside Python's working out of the same program.
Every access, call, result and kept register has to match, however it is
entered, with what is below the stack spoiled before every instruction.
"""

import random
from typing import Any

import pytest

from ... import context
from .. import w65816_trace
from . import random_program

from glorp import portable

glorp = context.glorp
Address = glorp.address.Address
AddressRange = glorp.address.AddressRange

START:int = 0x80C000
"""
Where each body goes.
"""

END:int = 0x80A004
"""
Where it returns to.
"""

STACK:int = 0x1FF0
"""
The caller's stack pointer, which work RAM's mirror holds.
"""

STACK_REACH:int = 0x400
"""
How far below that a frame can be.
"""

SEEDS:int = 400
"""
How many programs are tried.
"""

WORLD:random_program.World = random_program.World(
    variables={
        "seen_u8":  ("UInt8", 0x7E1234),
        "seen_s8":  ("Int8", 0x7FFFFF),
        "seen_u16": ("UInt16", 0x7E3FFF),
        "seen_s16": ("Int16", 0x0021F0),
        "seen_u32": ("UInt32", 0x7E2FFE),
        "seen_s32": ("Int32", 0x700123),
    },
    buffer=0x7F0008,
    callees={
        "none_given":  (0x808000, (), "UInt32"),
        "one_given":   (0x808010, ("Int8",), "UInt8"),
        "three_given": (0x808020, ("UInt16", "Int8", "UInt8"), "Int16"),
        "wide_first":  (0x818030, ("UInt32", "Int16"), "Int32"),
        "wide_last":   (0x9F8040, ("UInt16", "UInt32"), "UInt16"),
        "gives_none":  (0x808050, ("Int32",), None),
    },
    asm_lines=(),
    most_words=3,
)
"""
What programs see on the SNES, at the edges of banks where it can be.
"""

FAR_CALLEES:tuple[str, ...] = ("wide_first", "wide_last")
"""
The callees that are called by jsl.
"""

ENTERED:dict[str, dict[str, int]|None] = {
    "none_given":  {"m": 1, "x": 0},
    "one_given":   {"m": 1, "x": 1, "dp": 0x300},
    "three_given": {"m": 0, "x": 1},
    "wide_first":  {"m": 0, "x": 0},
    "wide_last":   {"m": 1, "x": 0, "db": 0x9F},
    "gives_none":  None,
}
"""
How each callee is entered, where None is one that is lowered too.
"""


def value_block(type_:str) -> dict[str, Any]:
    """
    Write a type as data does.

    Args:
        type_: the type

    Returns:
        its block
    """
    format_:str = "uint"

    if (type_.startswith("Int")):
        format_ = "int"

    ret:dict[str, Any] = {
        "format": format_,
        "length": random_program.bits(type_) // 8,
    }

    return ret

def scope() -> portable.Scope:
    """
    Make what the programs can see.

    Returns:
        it
    """
    symbols:dict[str, Address] = {
        "main.buffer": Address("snes", None, WORLD.buffer),
    }
    variables:dict[str, Any] = {}
    functions:dict[str, portable.Declared] = {}

    for name, (type_, address) in WORLD.variables.items():
        start:Address = Address("snes", None, address)
        symbols[f"main.{name}"] = start
        variables[f"main.{name}"] = glorp.values.Variable(
            name=name,
            symbol=f"main.{name}",
            span=AddressRange(
                start,
                address + (random_program.bits(type_) // 8),
            ),
            format=value_block(type_)["format"],
            byte_order="little",
            values={},
            guards=[],
            where="the made-up map",
        )

    for name, (address, takes, gives) in WORLD.callees.items():
        listed:list[dict[str, Any]] = []
        returns:dict[str, Any]|None = None
        convention:str = "jsr"

        for type_ in takes:
            listed.append(value_block(type_))

        if (gives is not None):
            returns = value_block(gives)

        if (name in FAR_CALLEES):
            convention = "jsl"

        symbols[f"main.{name}"] = Address("snes", None, address)
        functions[f"main.{name}"] = portable.Declared(
            args=listed,
            returns=returns,
            convention=convention,
            defaults={},
            body=None,
            where=name,
        )

    ret:portable.Scope = portable.Scope(
        symbols,
        variables,
        functions,
        "little",
    )

    return ret

def make_isa() -> Any:
    """
    Make the back end, as the SNES's platform does.

    Returns:
        it
    """
    ret:Any = glorp.snes.platform.Platform().instruction_set

    return ret

def parsed(source:str) -> Any:
    """
    Parse one body.

    Args:
        source: its source

    Returns:
        it
    """
    tree:Any = glorp.lexparse.Parser().parse(
        glorp.lexparse.Lexer().tokenize(source),
        namespace="main",
        main_isa="w65816",
    )
    ret:Any = tree.body[0]

    return ret

def lowered(
    source:str,
    convention:str|None="jsr",
    entered:dict[str, int]|None=None,
    entries:dict[str, dict[str, int]|None]=ENTERED,
) -> Any:
    """
    Check and lower one body.

    Args:
        source: its source
        convention: how it is called
        entered: what is said of how it is entered
        entries: what is said of how its callees are

    Returns:
        it at the machine level
    """
    body:Any = parsed(source)
    isa:Any = make_isa()
    checked:portable.Checked = portable.Checker(
        body,
        scope(),
        isa.pointer_type,
        portable.Declared(
            args=None,
            returns=None,
            convention=convention,
            defaults={},
            body=body,
            where="tried",
        ),
    ).check()
    known:dict[Address, Any] = {}

    for name, facts in entries.items():
        known[Address("snes", None, WORLD.callees[name][0])] = facts

    ret:Any = isa.lower(checked, known, entered)

    return ret

def test_the_doc_comment_is_carried_to_the_lowered_function() -> None:
    """
    What a function says it is is still said of what it was lowered to.
    """
    source:str = (
        "def tried():\n" +
        "    \"\"\"\n" +
        "    Does nothing.\n" +
        "    \"\"\"\n" +
        "    pass\n"
    )

    assert (lowered(source, "jsl").doc == "Does nothing.")
    assert (lowered("def tried():\n    pass\n", "jsl").doc is None)

def built(function:Any) -> bytes:
    """
    Lay a body out, which checks every width by the flow.

    Args:
        function: the body, at the machine level

    Returns:
        its bytes
    """
    layout:Any = glorp.layout.Layout([make_isa()], scope().symbols)

    layout.add(function, Address("snes", None, START))
    ret:bytes = layout.build()[0]["code"]

    return ret

def printed(function:Any) -> str:
    """
    Print one body.

    Args:
        function: the body

    Returns:
        its source
    """
    tree:Any = glorp.lexparse.ast.AST()
    tree.add_node(function)
    ret:str = glorp.lexparse.Printer().print_tree(tree)

    return ret

def words_of(value:int, type_:str) -> list[int]:
    """
    Split a value into the words it is held in.

    Args:
        value: the value
        type_: its type

    Returns:
        them, the low first
    """
    ret:list[int] = [value & 0xFFFF]

    if (random_program.bits(type_) == 32):
        ret.append((value >> 16) & 0xFFFF)

    return ret


class Callee:
    """
    One made-up function, which spoils all that a callee may.
    """

    def __init__(self, name:str, dice:random.Random, db:int, dp:int) -> None:
        """
        Make it.

        Args:
            name: which
            dice: picks what it spoils things with
            db: the data bank that the caller was entered in
            dp: the direct page that it was
        """
        self._name:str = name
        self._dice:random.Random = dice
        self._db:int = db
        self._dp:int = dp

    def __call__(self, trace:w65816_trace.Trace) -> None:
        """
        Be called.

        Args:
            trace: what called it
        """
        address, takes, gives = WORLD.callees[self._name]
        wanted:dict[str, int] = {"m": 0, "x": 0}
        wanted.update(ENTERED[self._name] or {})

        assert trace.has(w65816_trace.M) == (wanted["m"] == 1), self._name
        assert trace.has(w65816_trace.X) == (wanted["x"] == 1), self._name
        assert not trace.has(w65816_trace.DECIMAL)
        assert trace.db == wanted.get("db", self._db), self._name
        assert trace.d == wanted.get("dp", self._dp), self._name
        assert trace.pc == address

        given:list[int] = []
        held:list[int] = [trace.a, trace.x, trace.y]

        for type_ in takes:
            value:int = held.pop(0)

            if (random_program.bits(type_) == 32):
                value |= held.pop(0) << 16

            given.append(random_program.wrapped(value, type_))

        counted:int = WORLD.variables[random_program.COUNTED][1]
        count:int = trace.peek(counted, 4)

        trace.seen.append(("call", self._name, tuple(given)))
        trace.poke(counted, ((count + 1) % (1 << 32)).to_bytes(4, "little"))
        trace.poke(trace.s - 0x7F, b"\x5a" * 0x80)
        self._spoil(trace, gives, tuple(given), count)
        trace.back(self._name in FAR_CALLEES)

    def _spoil(
        self,
        trace:w65816_trace.Trace,
        gives:str|None,
        given:tuple[int, ...],
        count:int,
    ) -> None:
        """
        Leave junk everywhere but in the result.

        Args:
            trace: what called it
            gives: the result's type, or None
            given: what it was given
            count: the counted variable as it found it
        """
        status:int = self._dice.getrandbits(8)
        trace.a = self._dice.getrandbits(16)
        trace.x = self._dice.getrandbits(16)
        trace.y = self._dice.getrandbits(16)

        if (gives is not None):
            result:int = random_program.callee_result(
                self._name,
                given,
                count,
                WORLD,
            )
            width:int = random_program.bits(gives)

            if (width == 32):
                # Its high word needs all of X.
                trace.x = (result >> 16) & 0xFFFF

            kept:int = result & ((1 << min(width, 16)) - 1)
            trace.a = (kept | (trace.a << width)) & 0xFFFF

        # A callee keeps the widths and decimal mode it was entered in, as
        # the convention says; the rest of the flags it spoils.
        kept_bits:int = (
            w65816_trace.M | w65816_trace.X | w65816_trace.DECIMAL
        )

        trace.set_status((status & ~kept_bits) | (trace.p & kept_bits))


def reachable() -> list[int]:
    """
    List every byte a program can reach.

    Returns:
        their places
    """
    ret:list[int] = list(range(
        WORLD.buffer - random_program.BEFORE_BUFFER,
        WORLD.buffer + random_program.AFTER_BUFFER,
    ))

    for type_, address in WORLD.variables.values():
        ret.extend(range(address, address + (random_program.bits(type_) // 8)))

    return ret

def ran(
    code:bytes,
    registers:list[int],
    memory:dict[int, int],
    status:int,
    is_far:bool,
    seed:int,
) -> tuple[w65816_trace.Trace, list[int]]:
    """
    Run a body until it returns.

    Args:
        code: the body
        registers: what A, X and Y hold as it is entered
        memory: what is in memory to start with
        status: the flags as it is entered
        is_far: whether it was called by jsl
        seed: picks everything else

    Returns:
        the trace, and what had to be kept as it started
    """
    dice:random.Random = random.Random(seed)
    trace:w65816_trace.Trace = w65816_trace.Trace(START, STACK)

    trace.a, trace.x, trace.y = registers
    trace.set_status(status)
    trace.db = dice.getrandbits(8)
    trace.d = dice.getrandbits(16)
    trace.poke(STACK - STACK_REACH, b"\xc3" * STACK_REACH)
    trace.poke(START, code)

    for address, held in memory.items():
        trace.poke(address, bytes((held,)))

    if (is_far):
        trace.push(END - 1, 3)
    else:
        trace.push((END - 1) & 0xFFFF, 2)

    for name, (address, _, _) in WORLD.callees.items():
        trace.natives[address] = Callee(name, dice, trace.db, trace.d)

    before:list[int] = [
        trace.a, trace.x, trace.y, trace.p, trace.db, trace.d,
    ]

    trace.spoils_below_stack = True
    trace.run(END)

    assert trace.s == STACK

    ret:tuple[w65816_trace.Trace, list[int]] = (trace, before)

    return ret

def accesses_meant(seen:list[tuple[Any, ...]]) -> list[tuple[Any, ...]]:
    """
    Write what is meant as the 65816 can do it, 32 bits as two halves.

    Args:
        seen: the calls, reads and writes that are meant

    Returns:
        them
    """
    ret:list[tuple[Any, ...]] = []

    for access in seen:
        if (access[0] == "call"):
            ret.append(access)
        else:
            kind, address, size, value = access

            for offset in range(0, size, 2):
                width:int = min(size, 2)
                part:int = value >> (offset * 8)

                ret.append((
                    kind,
                    w65816_trace.spot(address + offset),
                    width,
                    part & ((1 << (width * 8)) - 1),
                ))

    return ret

def check_kept(
    trace:w65816_trace.Trace,
    before:list[int],
    result:int|None,
    type_:str|None,
    free:bool=False,
) -> None:
    """
    Check the result, and that all else is as it was found. Of a function
    that is free with its registers, A, X and Y are its to use, so only the
    words of the result are looked at.

    Args:
        trace: the run
        before: what it started with
        result: what it should give back
        type_: that value's type
        free: whether A, X and Y are not kept
    """
    wanted:list[int] = list(before)
    registers:list[int] = [trace.a, trace.x, trace.y]

    if (result is not None):
        for place, word in enumerate(words_of(result, type_)):
            wanted[place] = word

        if ((before[3] & w65816_trace.X) != 0):
            wanted[1] &= 0xFF

    if (free):
        places:int = 0

        if (result is not None):
            places = len(words_of(result, type_))

        wanted[places:3] = registers[places:3]

    assert wanted == [trace.a, trace.x, trace.y, trace.p, trace.db, trace.d]

def check_program(seed:int) -> None:
    """
    Make, lower, run and compare one program, entered in every width.

    Args:
        seed: which program
    """
    made:random_program.Generator = random_program.Generator(seed, WORLD)
    source:str = random_program.source_of(made)
    is_free:bool = ((seed % 2) == 1)
    is_far:bool = ((seed % 3) == 0)

    if (is_free):
        source = "@free_registers\n" + source

    convention:str = "jsr"

    if (is_far):
        convention = "jsl"

    code:bytes = built(lowered(source, convention))
    dice:random.Random = random.Random(seed)

    for widths in (0, w65816_trace.M, w65816_trace.X, 0x30):
        registers:list[int] = []
        memory:dict[int, int] = {}

        for _ in range(3):
            registers.append(dice.getrandbits(16))

        status:int = (dice.getrandbits(8) & ~0x30) | widths

        if ((status & w65816_trace.X) != 0):
            registers[1] &= 0xFF
            registers[2] &= 0xFF

        for address in reachable():
            memory[address] = dice.getrandbits(8)

        given:list[int] = []
        left:list[int] = list(registers)

        for _, type_ in made.parameters:
            value:int = left.pop(0)

            if (random_program.bits(type_) == 32):
                value |= left.pop(0) << 16

            given.append(value)

        trace, before = ran(code, registers, memory, status, is_far, seed)
        meant:random_program.Meaning = random_program.Meaning(
            made,
            dict(memory),
        )
        meant.run(given)

        assert trace.seen == accesses_meant(meant.seen), source

        for address, held in meant.memory.items():
            assert trace.peek(address, 1) == held, source

        check_kept(trace, before, meant.result, made.result, is_free)

@pytest.mark.parametrize("seed", range(SEEDS))
def test_lowered_does_what_portable_means(seed:int) -> None:
    """
    Every access, call, result and kept register is as the meaning says.

    Args:
        seed: which program
    """
    check_program(seed)

@pytest.mark.parametrize("seed", range(0, SEEDS, 8))
def test_lowered_tree_prints_and_builds_the_same(seed:int) -> None:
    """
    What is lowered is an ordinary tree, whose annotations change nothing.

    Args:
        seed: which program
    """
    source:str = random_program.source_of(
        random_program.Generator(seed, WORLD),
    )
    machine:Any = lowered(source)
    code:bytes = built(machine)

    assert built(parsed(printed(machine))) == code
    assert built(lowered(source)) == code

    machine.annotations.clear()

    for node in machine.body:
        node.annotations.clear()

    assert built(machine) == code

def test_every_shift_count_is_one_bit_at_a_time() -> None:
    """
    A count from memory shifts as far as it says, past the width too.
    """
    counts:tuple[int, ...] = (0, 1, 7, 8, 15, 16, 17, 31, 32, 33, 0xFFFF)

    for type_ in random_program.TYPES:
        for operator in ("<<", ">>"):
            source:str = (
                f"def tried(given:{type_}) -> {type_}:\n" +
                f"    return given {operator} seen_u16\n"
            )
            code:bytes = built(lowered(source))

            for count in counts:
                memory:dict[int, int] = dict.fromkeys(reachable(), 0)
                where:int = WORLD.variables["seen_u16"][1]
                memory[where] = count & 0xFF
                memory[where + 1] = count >> 8
                value:int = random_program.wrapped(0x8001C3A5, type_)
                words:list[int] = words_of(value, type_) + [0, 0]
                trace, before = ran(code, words[:3], memory, 0, False, 1)
                meant:int = value >> min(count, 32)

                if (operator == "<<"):
                    meant = value << min(count, 32)

                check_kept(
                    trace,
                    before,
                    random_program.wrapped(meant, type_),
                    type_,
                )

def test_a_shift_by_whole_words_moves_words() -> None:
    """
    A shift by a number of 16 or more is as far as it says, and no loop is
    written for the whole words of it.
    """
    for type_ in random_program.TYPES:
        if (random_program.bits(type_) < 32):
            continue

        for operator in ("<<", ">>"):
            for count in (16, 17, 24, 31):
                source:str = (
                    f"def tried(given:{type_}) -> {type_}:\n" +
                    f"    return given {operator} {count}\n"
                )
                machine:Any = lowered(source)
                code:bytes = built(machine)
                value:int = random_program.wrapped(0x8001C3A5, type_)
                words:list[int] = words_of(value, type_) + [0, 0]
                memory:dict[int, int] = dict.fromkeys(reachable(), 0)
                trace, before = ran(code, words[:3], memory, 0, False, 1)
                meant:int = value >> min(count, 32)

                if (operator == "<<"):
                    meant = value << min(count, 32)

                check_kept(
                    trace,
                    before,
                    random_program.wrapped(meant, type_),
                    type_,
                )

                is_moved:bool = (
                    (operator == "<<") or type_.startswith("UInt")
                )

                if ((count == 16) and is_moved):
                    # Nothing is left to shift, so nothing is a loop.
                    assert "dex" not in printed(machine)

def test_a_word_shifted_by_a_byte_swaps_its_bytes() -> None:
    """
    A 16-bit shift by 8, to the left or unsigned to the right, is xba and a
    mask, with no loop, and gives what the shift gives.
    """
    for type_, operator in (
        ("UInt16", "<<"), ("Int16", "<<"), ("UInt16", ">>"),
    ):
        source:str = (
            f"def tried(given:{type_}) -> {type_}:\n" +
            f"    return given {operator} 8\n"
        )
        machine:Any = lowered(source)
        code:bytes = built(machine)
        value:int = random_program.wrapped(0xA3C5, type_)
        memory:dict[int, int] = dict.fromkeys(reachable(), 0)
        trace, before = ran(code, [value & 0xFFFF, 0, 0], memory, 0, False, 1)
        meant:int = value >> 8

        if (operator == "<<"):
            meant = value << 8

        check_kept(
            trace,
            before,
            random_program.wrapped(meant, type_),
            type_,
        )
        assert "xba" in printed(machine)
        assert "dex" not in printed(machine)


def test_a_call_clears_only_the_widths_it_set() -> None:
    """
    A callee is trusted to leave the widths it was entered in, so a call
    entered at 16 bits is followed by no rep, and one entered with an 8-bit
    A is followed by a rep of that bit alone.
    """
    for source, after in (
        (
            "def tried(given:UInt32) -> Int32:\n" +
            "    return wide_first(given, 1)\n",
            "",
        ),
        (
            "def tried() -> UInt32:\n    return none_given()\n",
            "asm.rep(imm8(0x20))",
        ),
    ):
        text:list[str] = printed(lowered(source, "jsl")).splitlines()
        calls:list[int] = [
            n for n, line in enumerate(text)
            if (line.strip().startswith(("asm.jsr(", "asm.jsl(")))
        ]
        following:str = text[calls[0] + 1].strip()

        if (after == ""):
            assert not following.startswith("asm.rep(")
        else:
            assert following == after


def test_a_function_free_with_its_registers_keeps_none_of_them() -> None:
    """
    Without @free_registers a function keeps A, X and Y for its caller;
    with it, it takes its argument from A and leaves the result there.
    """
    body:str = "def tried(given:UInt16) -> UInt16:\n    return given + 1\n"
    kept:str = printed(lowered(body))
    free:str = printed(lowered("@free_registers\n" + body))

    for mnemonic in ("phy", "phx", "pha", "pla", "plx", "ply"):
        assert f"asm.{mnemonic}()" in kept
        assert f"asm.{mnemonic}()" not in free

    assert "asm.php()" in free
    assert "asm.plp()" in free


def test_an_address_split_into_its_parts_is_two_immediates() -> None:
    """
    The low word and the bank of an address are written as they are, with
    no shift to find the bank.
    """
    source:str = (
        "def tried() -> UInt8:\n" +
        "    where:UInt32 = address_of(seen_u16)\n" +
        "    return UInt8(where >> 16)\n"
    )
    shown:str = printed(lowered(source))

    assert "lsr" not in shown
    assert "ror" not in shown

def test_a_run_of_byte_stores_of_numbers_stays_in_byte_mode() -> None:
    """
    Byte stores of numbers are loaded as bytes, with one switch of mode for
    the run and not one around each store.
    """
    source:str = (
        "def tried():\n" +
        "    seen_u8 = 1\n" +
        "    seen_u8 = 2\n" +
        "    seen_u8 = 3\n"
    )
    machine:Any = lowered(source)
    shown:str = printed(machine)
    memory:dict[int, int] = dict.fromkeys(reachable(), 0)
    trace, _ = ran(built(machine), [0, 0, 0], memory, 0, False, 1)

    assert shown.count("asm.sep(") == 1
    assert shown.count("asm.lda(imm8(") == 3
    assert trace.peek(WORLD.variables["seen_u8"][1], 1) == 3

def test_a_condition_that_jumps_is_one_branch_where_it_reaches() -> None:
    """
    A jump on a comparison is a branch to its label and a jump to a label is
    a goto, which layout makes as short as the distance allows, and the
    function still does what it says.
    """
    source:str = (
        "def tried(given:UInt16) -> UInt16:\n" +
        "    while (given != 5):\n" +
        "        given = given + 1\n" +
        "    return given\n"
    )
    machine:Any = lowered(source)
    kinds:set[str] = {type(node).__name__ for node in machine.body}
    memory:dict[int, int] = dict.fromkeys(reachable(), 0)
    trace, before = ran(built(machine), [2, 0, 0], memory, 0, False, 1)

    assert "ASTBranch" in kinds
    assert "ASTGoto" in kinds
    assert "brl" not in {
        node.mnemonic for node in machine.body
        if (type(node).__name__ == "ASTInstruction")
    }
    check_kept(trace, before, 5, "UInt16")

def test_low_ram_is_reached_by_a_three_byte_address_from_bank_zero() -> None:
    """
    Where the data bank is said to be 0, a variable in the work RAM's first
    8 KB is read and written by an absolute address seen through bank 0, and
    where it is not said, or is a bank that has no such mirror, by a long one.
    """
    source:str = (
        "def tried() -> UInt8:\n" +
        "    seen_u8 = 7\n" +
        "    return seen_u8\n"
    )

    banks:tuple[tuple[int|None, bool], ...] = (
        (0, True), (0x7E, True), (0x80, True), (0x7F, False), (None, False),
    )

    for bank, is_short in banks:
        entered:dict[str, int] = {"m": 0, "x": 0}

        if (bank is not None):
            entered["db"] = bank

        shown:str = printed(lowered(source, entered=entered))

        assert ("absolute(" in shown) == is_short, bank
        assert ("long(" in shown) == (not is_short), bank

def test_adding_or_taking_one_is_an_increment_or_a_decrement() -> None:
    """
    A step of one is inc or dec of A where nothing reads the carry, and the
    result is the same.
    """
    for operator, step, meant in (("+", "inc", 0x1235), ("-", "dec", 0x1233)):
        source:str = (
            "def tried(given:UInt16) -> UInt16:\n" +
            f"    given = given {operator} 1\n" +
            "    return given\n"
        )
        machine:Any = lowered(source)
        shown:str = printed(machine)
        memory:dict[int, int] = dict.fromkeys(reachable(), 0)
        trace, before = ran(built(machine), [0x1234, 0, 0], memory, 0, False, 1)

        assert f"asm.{step}(reg.a)" in shown
        assert "asm.adc(" not in shown
        assert "asm.sbc(" not in shown
        check_kept(trace, before, meant, "UInt16")

def test_what_a_branch_leaves_in_a_is_still_there_past_a_jump() -> None:
    """
    After a branch whose label is reached from nowhere else, A holds what it
    held at the branch, so a load of the same value is left out.
    """
    source:str = (
        "def tried(x:UInt16):\n" +
        "    y:UInt16 = 0\n" +
        "    while (y == 0):\n" +
        "        y = seen_u16\n" +
        "    seen_u16 = y\n"
    )
    shown:str = printed(lowered(source, entered={"m": 0, "x": 0, "db": 0}))

    assert shown.count("asm.lda(stack(3))") == 1

def test_convention_is_never_guessed() -> None:
    """
    With none said it is refused, as rts and rtl are not the same.
    """
    with pytest.raises(ValueError, match="convention"):
        lowered("def tried():\n    seen_u8 = 1\n", None)

    with pytest.raises(NotImplementedError, match="stdcall"):
        lowered("def tried():\n    seen_u8 = 1\n", "stdcall")

def test_callee_widths_are_never_guessed() -> None:
    """
    A callee with no entry_state is refused, saying what to write.
    """
    with pytest.raises(ValueError, match="entry_state"):
        lowered("def tried():\n    none_given()\n", entries={})

def test_word_is_not_passed_in_a_byte_of_x() -> None:
    """
    A function entered with x 1 cannot take or give a word in X.
    """
    with pytest.raises(ValueError, match="x 1"):
        lowered(
            "def tried() -> UInt32:\n    return seen_u32\n",
            entered={"m": 1, "x": 1},
        )

def test_four_words_are_refused() -> None:
    """
    A, X and Y hold three.
    """
    with pytest.raises(NotImplementedError, match="4 words"):
        lowered("def tried(first:UInt32, second:UInt32):\n    seen_u32 " +
        "= first\n")

def test_too_deep_a_frame_is_refused() -> None:
    """
    An instruction reaches 255 bytes of stack, and no further.
    """
    lines:list[str] = ["def tried():"]

    for number in range(70):
        lines.append(f"    held{number}:UInt32 = seen_u32")

    with pytest.raises(ValueError, match="255"):
        built(lowered("\n".join(lines) + "\n"))

def test_empty_body_only_returns() -> None:
    """
    It has nothing to keep, so it is the one byte.
    """
    assert built(lowered("def tried():\n    pass\n", "jsl")) == b"\x6b"

def test_an_element_of_a_map_array_lowers_to_a_load_and_a_store() -> None:
    """
    Checks that an element the constants pass has placed is lowered as the
    load or store at the array's address plus a scaled index that it means,
    and lays out. (What the load and store do is the random programs'.)
    """
    for source, mark in (
        ("def tried(i:UInt32) -> UInt32:\n    return UInt32(t[i])\n", "lda"),
        ("def tried(i:UInt32, v:UInt8):\n    t[i] = v\n", "sta"),
    ):
        body:Any = parsed(source)

        for statement in body.body:
            target:Any = getattr(statement, "target", None)
            node:Any = target

            if (node is None):
                node = statement.value.arguments[0]

            node.annotations[glorp.lexparse.ast.ARRAY_PLACE] = (
                glorp.lexparse.ast.ASTReference("main.buffer", 2),
                "UInt8",
                [(node.index, 4)],
            )

        isa:Any = make_isa()
        checked:portable.Checked = portable.Checker(
            body,
            scope(),
            isa.pointer_type,
            portable.Declared(
                args=None,
                returns=None,
                convention="jsr",
                defaults={},
                body=body,
                where="tried",
            ),
        ).check()
        known:dict[Address, Any] = {}
        function:Any = isa.lower(checked, known, None)
        text:str = printed(function)

        assert (mark in text)
        assert (len(built(function)) > 0)

@pytest.mark.parametrize("source, given, expected", [
    (
        "def tried(i:UInt16) -> UInt16:\n" +
        "    a:UInt8[4] = [5, 6, 7, 8]\n" +
        "    return UInt16(a[i])\n",
        3,
        8,
    ),
    (
        "def tried(i:UInt16) -> UInt16:\n" +
        "    a:UInt16[3] = 9\n" +
        "    a[1] = 300\n" +
        "    return a[0] + a[1] + a[i]\n",
        2,
        318,
    ),
    (
        "def tried(i:UInt16) -> UInt16:\n" +
        "    g:UInt16[2][3] = [[1, 2, 3], [4, 5, 6]]\n" +
        "    return g[1][2] + g[0][1] + g[i][i]\n",
        1,
        13,
    ),
    (
        "def tried(i:UInt16) -> UInt16:\n" +
        "    a:UInt8[40] = 3\n" +
        "    a[39] = 4\n" +
        "    return UInt16(a[39]) + UInt16(a[i])\n",
        7,
        7,
    ),
])
def test_a_local_array_is_on_the_stack_and_works_on_the_trace(
    source:str,
    given:int,
    expected:int,
) -> None:
    """
    Checks that a local array of the 65816's frame is read and written, from
    a list or a fill (a long one a loop), at constant and run time indexes,
    and that the stack comes back as it was.
    """
    code:bytes = built(lowered(source))
    trace, _ = ran(code, [given, 0, 0], {}, 0, False, 1)

    assert (trace.a == expected)

def test_an_array_that_is_passed_in_is_reached_through_its_address() -> None:
    """
    Checks that a body given an array reads and writes the caller's own
    bytes, with the address in A and X as a 24 bit pointer, and a length
    only the caller knows (`UInt8[]`) as well as one it states.
    """
    code:bytes = built(lowered(
        "def tried(a:UInt8[4], i:UInt16) -> UInt16:\n" +
        "    a[1] = 77\n" +
        "    return UInt16(a[i]) + UInt16(a[3])\n",
    ))
    memory:dict[int, int] = {
        0x7E1000 + place: 10 + place for place in range(4)
    }
    trace, _ = ran(code, [0x1000, 0x7E, 2], memory, 0, False, 1)

    assert (trace.a == 12 + 13)
    after:list[int] = [trace.peek(0x7E1000 + place, 1) for place in range(4)]

    assert (after == [10, 77, 12, 13])

    open_ended:bytes = built(lowered(
        "def tried(a:UInt8[], i:UInt16) -> UInt16:\n" +
        "    return UInt16(a[i])\n",
    ))
    trace, _ = ran(open_ended, [0x1000, 0x7E, 3], memory, 0, False, 1)

    assert (trace.a == 13)

def test_a_scalar_reference_is_read_and_written_through_its_address() -> None:
    """
    Checks that a body given `&UInt16` reads and writes the caller's variable
    through the address in A and X, and that a plain UInt16 beside it is a
    value.
    """
    code:bytes = built(lowered(
        "def tried(x:&UInt16, i:UInt16) -> UInt16:\n" +
        "    x = x + i\n" +
        "    return x\n",
    ))
    memory:dict[int, int] = {0x7E1000: 3, 0x7E1001: 1}
    trace, _ = ran(code, [0x1000, 0x7E, 5], memory, 0, False, 1)

    assert (trace.a == 0x108)
    assert ([trace.peek(0x7E1000 + place, 1) for place in range(2)] == [8, 1])

def test_memory_of_the_frame_is_reached_from_the_stack_pointer() -> None:
    """
    Checks that a constant place in a local array takes no address: no bank
    switch, and nothing that reads the stack pointer as a number.
    """
    source:str = (
        "def tried() -> UInt16:\n" +
        "    a:UInt16[3] = 9\n" +
        "    a[1] = 300\n" +
        "    return a[1] + a[2]\n"
    )
    function:Any = lowered(source)
    mnemonics:list[str] = [
        getattr(node, "mnemonic", "") for node in function.body
    ]

    assert ("phb" not in mnemonics)
    assert (mnemonics.count("tsc") <= 2), "only what makes and drops a frame"
    trace, _ = ran(built(function), [0, 0, 0], {}, 0, False, 1)

    assert (trace.a == 309)

def test_a_constant_offset_is_carried_by_the_instruction() -> None:
    """
    Checks that an element at a constant index of what is passed in is
    reached by the address plus the instruction's offset, into the next bank
    too.
    """
    code:bytes = built(lowered(
        "def tried(a:&UInt16[3]) -> UInt16:\n" +
        "    a[2] = a[1] + 1\n" +
        "    return a[2]\n",
    ))
    # The second element is the last word of its bank.
    memory:dict[int, int] = {0x7EFFFE: 0x34, 0x7EFFFF: 0x12}
    trace, _ = ran(code, [0xFFFC, 0x7E, 0], memory, 0, False, 1)

    assert (trace.a == 0x1235)
    assert (trace.peek(0x7F0000, 2) == 0x1235)

    # lda $0002,x and sta $0004,x: the offsets are the instructions'.
    assert (b"\xbd\x02\x00" in code)
    assert (b"\x9d\x04\x00" in code)

def instructions(source:str) -> list[str]:
    """
    Lower a body and write each instruction short.

    Args:
        source: its source

    Returns:
        each one's mnemonic and, where it names the stack, the distance
    """
    ret:list[str] = []

    for node in lowered(source).body:
        word:str = getattr(node, "mnemonic", "")

        for operand in getattr(node, "operands", ()):
            if (getattr(operand, "kind", None) == "stack"):
                word = f"{word} {operand.values[0].value}"

        ret.append(word)

    return ret

def test_a_value_is_not_copied_through_slots_nothing_reads() -> None:
    """
    Checks that what is worked out is stored once, where it is wanted.
    """
    listed:list[str] = instructions(
        "def tried():\n" +
        "    a:UInt16 = seen_u16\n" +
        "    b:UInt16 = a\n" +
        "    seen_u16 = b\n",
    )
    body:list[str] = listed[listed.index("pha") + 1:]

    # The variable is read once and written once, with no slot between.
    assert (body[:2] == ["lda", "sta"]), body

def test_a_read_of_memory_is_kept_though_nothing_uses_it() -> None:
    """
    Checks that only the stack is left out, as other memory may be hardware.
    """
    listed:list[str] = instructions(
        "def tried():\n" +
        "    a:UInt16 = seen_u16\n" +
        "    b:UInt16 = seen_u16\n",
    )

    assert (listed.count("lda") == 2), listed

def test_a_statement_keeps_its_comment_when_its_first_goes() -> None:
    """
    Checks that what is left of a statement still says which it is.
    """
    text:str = printed(lowered(
        "def tried():\n" +
        "    a:UInt16 = seen_u16\n" +
        "    b:UInt16 = a + 1\n" +
        "    seen_u16 = b\n",
    ))

    assert ("b:UInt16 = a + 1" in text)
    assert ("seen_u16 = b" in text)

def test_a_frame_that_nothing_uses_is_not_made() -> None:
    """
    Checks that a body whose slots are all tidied away keeps nothing on the
    stack of its own, and still finds its arguments.
    """
    source:str = "def tried(x:&UInt16):\n    x = 0x1234\n"
    listed:list[str] = instructions(source)

    assert ("tcs" not in listed), listed
    trace, _ = ran(built(lowered(source)), [0x1000, 0x7E, 0], {}, 0, False, 1)

    assert (trace.peek(0x7E1000, 2) == 0x1234)
