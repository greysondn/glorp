"""
Tests that lowered code does what its portable body means.

It runs on the trace, beside Python's working out of the same program, and
everything it is seen to do has to match: not only what it gives back.
"""

import random
import struct
from typing import Any

import pytest

from ... import context
from .. import mips_trace
from . import random_program

from glorp import portable

glorp = context.glorp
Address = glorp.address.Address
AddressRange = glorp.address.AddressRange

START:int = 0x80100000
"""
Where each body goes.
"""

END:int = 0x80000100
"""
Where it returns to.
"""

STACK:int = 0x801F0000
"""
The caller's stack pointer.
"""

STACK_REACH:int = 0x8000
"""
How far below that a frame can be.
"""

MOST_STEPS:int = 500000
"""
How long a body may run.
"""

KEPT:tuple[int, ...] = (16, 17, 18, 19, 20, 21, 22, 23, 28, 29, 30)
"""
The registers a function leaves as it found them.
"""

SEEDS:int = 400
"""
How many programs are tried.
"""


def scope() -> portable.Scope:
    """
    Make what the programs can see.

    Returns:
        it
    """
    symbols:dict[str, Address] = {
        "main.buffer": Address("psx", None, random_program.BUFFER),
    }
    variables:dict[str, Any] = {}
    functions:dict[str, portable.Declared] = {}

    for name, (type_, address) in random_program.VARIABLES.items():
        start:Address = Address("psx", None, address)
        symbols[f"main.{name}"] = start
        variables[f"main.{name}"] = glorp.values.Variable(
            name=name,
            symbol=f"main.{name}",
            span=AddressRange(
                start,
                address + (random_program.bits(type_) // 8),
            ),
            format=format_of(type_),
            byte_order="little",
            values={},
            guards=[],
            where="the made-up map",
        )

    for name, (address, takes, gives) in random_program.CALLEES.items():
        listed:list[dict[str, Any]] = []
        returns:dict[str, Any]|None = None

        for type_ in takes:
            listed.append(value_block(type_))

        if (gives is not None):
            returns = value_block(gives)

        symbols[f"main.{name}"] = Address("psx", None, address)
        functions[f"main.{name}"] = portable.Declared(
            args=listed,
            returns=returns,
            convention=None,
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

def format_of(type_:str) -> str:
    """
    Say what data calls a type's format.

    Args:
        type_: the type

    Returns:
        the format
    """
    ret:str = "uint"

    if (type_.startswith("Int")):
        ret = "int"

    return ret

def value_block(type_:str) -> dict[str, Any]:
    """
    Write a type as data does.

    Args:
        type_: the type

    Returns:
        its block
    """
    ret:dict[str, Any] = {
        "format": format_of(type_),
        "length": random_program.bits(type_) // 8,
    }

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
        main_isa="mips_i",
    )
    ret:Any = tree.body[0]

    return ret

def lowered(source:str) -> Any:
    """
    Check and lower one body.

    Args:
        source: its source

    Returns:
        it at the machine level
    """
    isa:Any = glorp.isa.mips_i.instruction_set.InstructionSet()
    checked:portable.Checked = portable.Checker(
        parsed(source),
        scope(),
        isa.pointer_type,
    ).check()
    ret:Any = isa.lower(checked)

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

    assert (lowered(source).doc == "Does nothing.")
    assert (lowered("def tried():\n    pass\n").doc is None)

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

def built(function:Any) -> bytes:
    """
    Lay a body out, and refuse any hazard in it.

    Args:
        function: the body, at the machine level

    Returns:
        its bytes
    """
    isa:Any = glorp.isa.mips_i.instruction_set.InstructionSet()
    layout:Any = glorp.layout.Layout([isa], scope().symbols)
    placed:Any = layout.add(function, Address("psx", None, START))
    ret:bytes = layout.build()[0]["code"]
    memory:Any = glorp.layout.Memory(
        [glorp.layout.Emitted(address=placed.span.start, code=ret)],
        None,
    )

    assert isa.check(
        placed.code_runs(),
        list(placed.labels.values()),
        memory.read,
    ) == []

    return ret

def word_of(value:int) -> int:
    """
    Read a value as the register that holds it extended.

    Args:
        value: the value

    Returns:
        the word
    """
    ret:int = value & 0xFFFFFFFF

    return ret


class Callee:
    """
    One made-up function, which spoils all that a callee may.
    """

    def __init__(self, name:str) -> None:
        """
        Make it.

        Args:
            name: which
        """
        self._name:str = name

    def __call__(self, trace:mips_trace.Trace) -> None:
        """
        Be called.

        Args:
            trace: what called it
        """
        _, takes, gives = random_program.CALLEES[self._name]
        stack:int = trace.registers[29]
        given:list[int] = []

        assert (stack % 8) == 0

        for place, type_ in enumerate(takes):
            word:int = 0

            if (place < 4):
                word = trace.registers[4 + place]
            else:
                word = trace.word(stack + (place * 4))

            value:int = random_program.wrapped(word, type_)

            # The caller extends what is narrow.
            assert word == word_of(value)
            given.append(value)

        address:int = random_program.VARIABLES[random_program.COUNTED][1]
        count:int = trace.word(address)

        trace.accesses.append(("call", self._name, tuple(given)))
        trace.poke(address, struct.pack("<I", word_of(count + 1)))

        # The caller's room for arguments is the callee's, as is all below.
        room:int = max(16, len(takes) * 4)
        trace.poke(stack - 0x100, b"\xa5" * (0x100 + room))

        for register in mips_trace.TRASHED:
            trace.registers[register] = mips_trace.JUNK

        if (gives is not None):
            result:int = random_program.callee_result(
                self._name,
                tuple(given),
                count,
            )
            width:int = random_program.bits(gives)
            kept:int = result & ((1 << width) - 1)

            # Above its width a result is anything.
            trace.registers[2] = word_of(kept | (0xA5A5A5A5 << width))


def reachable() -> list[int]:
    """
    List every byte a program can reach.

    Returns:
        their addresses
    """
    ret:list[int] = list(range(
        random_program.BUFFER - random_program.BEFORE_BUFFER,
        random_program.BUFFER + random_program.AFTER_BUFFER,
    ))

    for type_, address in random_program.VARIABLES.values():
        ret.extend(range(address, address + (random_program.bits(type_) // 8)))

    return ret

def ran(
    code:bytes,
    words:list[int],
    memory:dict[int, int],
    seed:int,
) -> tuple[mips_trace.Trace, list[int]]:
    """
    Run a body until it returns.

    Args:
        code: the body
        words: the arguments, as whole words
        memory: what is in memory to start with
        seed: picks what is in the registers

    Returns:
        the trace, and the registers as it started
    """
    dice:random.Random = random.Random(seed)
    trace:mips_trace.Trace = mips_trace.Trace(START, STACK)

    for register in range(1, 32):
        trace.registers[register] = dice.getrandbits(32)

    trace.registers[29] = STACK
    trace.registers[31] = END
    trace.poke(START, code)
    trace.poke(STACK - STACK_REACH, b"\xc3" * STACK_REACH)

    for address, held in memory.items():
        trace.poke(address, bytes((held,)))

    for place, word in enumerate(words):
        if (place < 4):
            trace.registers[4 + place] = word
        else:
            trace.poke(STACK + (place * 4), struct.pack("<I", word))

    for name, (address, _, _) in random_program.CALLEES.items():
        trace.natives[address] = Callee(name)

    before:list[int] = list(trace.registers)

    for _ in range(MOST_STEPS):
        if (trace.pc == END):
            break

        trace.step()

    assert trace.pc == END

    ret:tuple[mips_trace.Trace, list[int]] = (trace, before)

    return ret

def seen_outside(trace:mips_trace.Trace) -> list[tuple[Any, ...]]:
    """
    List what a run did that is not its own stack.

    Args:
        trace: the run

    Returns:
        the calls, reads and writes, in order
    """
    ret:list[tuple[Any, ...]] = []

    for access in trace.accesses:
        if (access[0] == "call"):
            ret.append(access)
        elif (access[1] >= (STACK - STACK_REACH)):
            # Above its stack are only its arguments, which it just reads.
            if (access[1] >= STACK):
                assert access[0] == "read"
        else:
            ret.append(access)

    return ret

@pytest.mark.parametrize("seed", range(SEEDS))
def test_lowered_does_what_portable_means(seed:int) -> None:
    """
    Every access, call, result and kept register is as the meaning says.

    Args:
        seed: which program
    """
    check_program(seed)

def check_program(seed:int) -> None:
    """
    Make, lower, run and compare one program.

    Args:
        seed: which program
    """
    made:random_program.Generator = random_program.Generator(seed)
    source:str = random_program.source_of(made)
    code:bytes = built(lowered(source))
    dice:random.Random = random.Random(seed)

    for attempt in range(3):
        words:list[int] = []
        memory:dict[int, int] = {}

        for _ in made.parameters:
            words.append(dice.getrandbits(32))

        for address in reachable():
            memory[address] = dice.getrandbits(8)

        trace, before = ran(code, words, memory, seed + attempt)
        meant:random_program.Meaning = random_program.Meaning(
            made,
            dict(memory),
        )
        meant.run(words)

        assert seen_outside(trace) == meant.seen, source

        for address, held in meant.memory.items():
            assert trace.peek(address, 1) == bytes((held,)), source

        for register in KEPT:
            assert trace.registers[register] == before[register], source

        if (meant.result is not None):
            assert trace.registers[2] == word_of(meant.result), source

@pytest.mark.parametrize("seed", range(0, SEEDS, 8))
def test_lowered_tree_prints_and_builds_the_same(seed:int) -> None:
    """
    What is lowered is an ordinary tree, whose annotations change nothing.

    Args:
        seed: which program
    """
    source:str = random_program.source_of(random_program.Generator(seed))
    body:Any = parsed(source)
    was:str = printed(body)
    isa:Any = glorp.isa.mips_i.instruction_set.InstructionSet()
    checked:portable.Checked = portable.Checker(
        body,
        scope(),
        isa.pointer_type,
    ).check()
    machine:Any = isa.lower(checked)
    code:bytes = built(machine)

    assert printed(body) == was
    assert built(parsed(printed(machine))) == code
    assert built(isa.lower(checked)) == code

    machine.annotations.clear()

    for node in machine.body:
        node.annotations.clear()

    assert built(machine) == code

def test_deep_expression_runs_out_of_nothing() -> None:
    """
    An expression deeper than there are registers waits on the stack.
    """
    inner:str = "seen_u32"

    for number in range(15):
        inner = f"(seen_u32 + ({number} ^ {inner}))"

    code:bytes = built(lowered(f"def tried() -> UInt32:\n" +
    f"    return {inner}\n"))
    memory:dict[int, int] = dict.fromkeys(reachable(), 0)
    trace, _ = ran(code, [], memory, 1)
    expected:int = 0

    for number in range(15):
        expected = number ^ expected

    assert trace.registers[2] == expected
    assert len(seen_outside(trace)) == 16

def test_asm_load_is_waited_on_where_lowering_reads() -> None:
    """
    A register asm loads last is safe to return straight after.
    """
    source:str = (
        "def tried(given:UInt32) -> UInt32:\n" +
        "    asm.lw(reg.v0, offset(0, reg.a0))\n" +
        "    return given + seen_u32\n"
    )

    built(lowered(source))

def test_shift_past_the_width_is_as_if_one_by_one() -> None:
    """
    A count MIPS would cut to five bits gives what the portable level says.
    """
    cases:tuple[tuple[str, int, int, int], ...] = (
        ("UInt32", 0xFFFFFFFF, 32, 0),
        ("UInt32", 0xFFFFFFFF, 0xFFFFFF21, 0),
        ("Int32", 0x80000000, 32, 0xFFFFFFFF),
        ("Int32", 0x7FFFFFFF, 33, 0),
        ("Int8", 0x80, 8, 0xFFFFFFFF),
        ("UInt16", 0x8000, 16, 0),
        ("UInt32", 0x80000000, 31, 1),
        ("Int32", 0x80000000, 0, 0x80000000),
    )

    for type_, value, count, expected in cases:
        code:bytes = built(lowered(
            f"def tried(value:{type_}, count:UInt32) -> {type_}:\n" +
            "    return value >> count\n"
        ))
        memory:dict[int, int] = dict.fromkeys(reachable(), 0)
        trace, _ = ran(code, [value, count], memory, 2)

        assert trace.registers[2] == expected, (type_, count)
