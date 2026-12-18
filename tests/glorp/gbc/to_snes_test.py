"""
Tests of the rules that translate SM83 code to the 65816 (M7c, step 10).
Each instruction is read from bytes, translated, laid out, and run on the
65816 trace (tests/glorp/w65816_trace.py) from many states, and what it
leaves is compared with an independent model of the SM83
(tests/glorp/sm83_model.py): the registers, Z and C, and what memory holds.
Nothing is shared with the rules but the byte values.

Every address and byte is invented.
"""

import random
from typing import Any

import pytest

from ... import context
from .. import (
    sm83_model as model,
    w65816_trace as trace,
)

glorp = context.glorp

# Nothing else brings it in: translation is not run by the command yet.
import glorp.translate  # noqa: E402

Address = glorp.address.Address
AddressRange = glorp.address.AddressRange
ast = glorp.lexparse.ast
to_snes = glorp.gbc.to_snes

SOURCE_START:Any = Address("gb", None, 0x0200)
"""
Where the made-up SM83 function is.
"""

TARGET_START:Any = Address("snes", None, 0xC08000)
"""
Where the translation is put.
"""

TARGET_FACTS:dict[str, int] = {"m": 1, "x": 1}
"""
The 65816 runs with 8 bit registers.
"""

POINTER_PAGE:int = 0x04
"""
The high byte of every pointer the states hold, so that they point at
memory the trace has.
"""

POPS:tuple[int, ...] = (0xC1, 0xD1, 0xE1)
"""
The opcodes of pop bc, de and hl.
"""

LIVE_TAIL:bytes = bytes.fromhex("2800" "3800" "c9")
"""
A jump on z, a jump on c and a return, which read Z and C and, by the
return, every register. A function's flags are only live where it names
them.
"""

DEAD_TAIL:bytes = bytes.fromhex("af" "c9")
"""
An xor a and a return, after which no flag is read.
"""

EDGES:tuple[int, ...] = (0, 1, 0x0F, 0x10, 0x7F, 0x80, 0xFF)
"""
Byte values at the edges of carry, half carry and sign.
"""

SEEDS:int = 12
"""
How many random states each case is run from.
"""


def decoded(code:bytes) -> Any:
    """
    Decode a made-up function.

    Args:
        code: its bytes

    Returns:
        the tree
    """
    span:Any = AddressRange(SOURCE_START, SOURCE_START.offset + len(code))

    def read(wanted:Any) -> bytes|None:
        """
        Read the made-up bytes.

        Args:
            wanted: the range

        Returns:
            its bytes, or None outside the function
        """
        ret:bytes|None = None

        if ((span.contains(wanted.start)) and (wanted.end <= span.end)):
            first:int = wanted.start.offset - SOURCE_START.offset
            ret = code[first:first + wanted.length]

        return ret

    ret:Any = glorp.decoder.Decoder(
        glorp.isa.sm83.Reader(),
        read,
    ).decode("made_up", span, said=None)

    return ret


def translated(code:bytes) -> tuple[Any, bytes]:
    """
    Translate a made-up function and build it where the trace runs it.

    Args:
        code: the SM83's bytes

    Returns:
        the translation and its bytes
    """
    target:Any = glorp.snes.platform.Platform().instruction_set
    translator:Any = glorp.translate.Translator(
        glorp.isa.sm83.Reader(),
        target,
        to_snes.rules(),
    )
    result:Any = translator.translate(
        decoded(code),
        None,
        TARGET_FACTS,
    )
    layout:Any = glorp.layout.Layout([target])
    layout.add(result.function, TARGET_START, entry=TARGET_FACTS)
    ret:tuple[Any, bytes] = (result, layout.build()[0]["code"])

    return ret


def state_of(random_:random.Random, pairs:str) -> Any:
    """
    Make a state at random whose pointers point at the page the trace has.

    Args:
        random_: where chance comes from
        pairs: the pairs that are pointers, as their names run together

    Returns:
        the state
    """
    registers:dict[str, int] = {}

    for name in model.REGISTERS:
        registers[name] = random_.randrange(256)

        if (random_.random() < 0.3):
            registers[name] = random_.choice(EDGES)

    registers["sp"] = 0xFFF0
    flags:dict[str, int] = {name: random_.randrange(2) for name in model.FLAGS}

    for start in range(0, len(pairs), 2):
        high, low = {
            "bc": ("b", "c"),
            "de": ("d", "e"),
            "hl": ("h", "l"),
        }[pairs[start:start + 2]]
        registers[high] = POINTER_PAGE
        registers[low] = random_.randrange(2, 0xFD)

    ret:Any = model.State(registers, flags, random_.randrange(256))

    return ret


def run_translated(code:bytes, built:bytes, state:Any) -> Any:
    """
    Run a translation on the trace from a state.

    Args:
        code: the SM83's bytes, for how long the page of memory is
        built: the translation's bytes
        state: the SM83's state, which is put where the rules keep it

    Returns:
        the trace after the return
    """
    ret:Any = trace.Trace(
        TARGET_START.offset,
        0x1FFF,
        trace.hirom_spot,
    )
    ret.poke(TARGET_START.offset, built)
    ret.poke(0, bytes(16))
    ret.poke(POINTER_PAGE * 0x100, bytes(0x100))

    for address in range(POINTER_PAGE * 0x100, (POINTER_PAGE + 1) * 0x100):
        ret.poke(address, bytes((state.read_byte(address),)))

    for name, offset in to_snes.OFFSETS.items():
        ret.poke(offset, bytes((state.registers[name],)))

    # The function's return lands just past it, as a caller's would.
    ret.push(TARGET_START.offset + len(built) - 1, 2)

    # What a pop takes is what the model's memory holds at the stack.
    if (code[0] in POPS):
        pointer:int = state.registers["sp"]
        ret.push(
            state.read_byte(pointer) | (state.read_byte(pointer + 1) << 8),
            2,
        )

    ret.a = state.registers["a"]
    ret.set_status(trace.M | trace.X)
    ret.set_flag(trace.Z, state.flags["z"] == 1)
    ret.set_flag(trace.C, state.flags["c"] == 1)
    ret.run(TARGET_START.offset + len(built))

    return ret


def ran_on_model(state:Any, code:bytes) -> Any:
    """
    Run each instruction of some bytes on the model, one after another.

    Args:
        state: the state before
        code: the instructions' bytes

    Returns:
        the last one's result, with what all of them wrote
    """
    reader:Any = glorp.isa.sm83.Reader()
    ret:Any = None
    here:Any = state
    written:set[int] = set()
    done:int = 0

    while (done < len(code)):
        _, length = reader.decode(
            code[done:] + bytes(3),
            SOURCE_START,
            glorp.isa.sm83.reader.UNKNOWN,
            lambda _address: None,
        )
        ret = model.run(here, code[done:done + length])
        here = ret.state
        written |= ret.written_any
        done += length

    ret.written_any = written

    return ret


def compare(
    code:bytes,
    tail:bytes,
    state:Any,
    flags_read:bool,
    label:str,
) -> None:
    """
    Translate an instruction, run it from a state on the trace and the
    model, and compare what is left.

    Args:
        code: the instruction's bytes
        tail: what follows it
        state: the SM83's state
        flags_read: whether the tail reads the flags
        label: what to call the case
    """
    result, built = translated(code + tail)
    after:Any = ran_on_model(state, code)
    got:Any = run_translated(code, built, state)
    expected:Any = after.state
    where:str = f"{label} {code.hex()} from {state.registers} {state.flags}"

    for name, offset in to_snes.OFFSETS.items():
        assert (got.peek(offset, 1) == expected.registers[name]), (
            f"{name}: {where}"
        )

    # The dead tail is an xor a, which sets a and the flags itself.
    if (flags_read):
        assert (got.a == expected.registers["a"]), f"a: {where}"
        assert (got.has(trace.Z) == (expected.flags["z"] == 1)), f"z: {where}"
        assert (got.has(trace.C) == (expected.flags["c"] == 1)), f"c: {where}"

    for address in after.written_any:
        assert (
            got.peek(address, 1) == expected.read_byte(address)
        ), f"memory {address:#x}: {where}"

    assert (len(result.function.body) > 0)


def families() -> list[tuple[bytes, str]]:
    """
    List every instruction the rules translate, in its bytes, with the
    pairs it uses as pointers.

    Returns:
        each case: the bytes and the pairs
    """
    ret:list[tuple[bytes, str]] = []
    immediates:tuple[int, ...] = (0x00, 0x01, 0x0F, 0x45, 0x80, 0xFF)

    for opcode in range(0x40, 0x80):
        if (opcode != 0x76):
            ret.append((bytes((opcode,)), "hl"))

    for opcode in (0x02, 0x0A):
        ret.append((bytes((opcode,)), "bc"))

    for opcode in (0x12, 0x1A):
        ret.append((bytes((opcode,)), "de"))

    for opcode in (0x22, 0x2A, 0x32, 0x3A):
        ret.append((bytes((opcode,)), "hl"))

    for opcode in (0x06, 0x0E, 0x16, 0x1E, 0x26, 0x2E, 0x36, 0x3E):
        for value in immediates:
            ret.append((bytes((opcode, value)), "hl"))

    for opcode in (0x01, 0x11, 0x21):
        for value in (0x0000, 0x0100, 0x00FF, 0x1234):
            ret.append((bytes((opcode,)) + value.to_bytes(2, "little"), ""))

    for opcode in range(0x04, 0x40, 8):
        ret.append((bytes((opcode,)), "hl"))
        ret.append((bytes((opcode + 1,)), "hl"))

    for opcode in (0x03, 0x13, 0x23, 0x0B, 0x1B, 0x2B):
        ret.append((bytes((opcode,)), ""))

    for opcode in range(0x80, 0xC0):
        ret.append((bytes((opcode,)), "hl"))

    for opcode in (0xC6, 0xCE, 0xD6, 0xDE, 0xE6, 0xEE, 0xF6, 0xFE):
        for value in immediates:
            ret.append((bytes((opcode, value)), ""))

    ret.append((bytes((0x00,)), ""))
    ret += more_families()

    return ret


def more_families() -> list[tuple[bytes, str]]:
    """
    List the instructions of the second slice: the shifts and bit
    instructions, the rotates of a, the flag instructions, add hl, and the
    stack.

    Returns:
        each case: the bytes and the pairs
    """
    ret:list[tuple[bytes, str]] = []

    for opcode in range(0x100):
        ret.append((bytes((0xCB, opcode)), "hl"))

    for opcode in (0x07, 0x0F, 0x17, 0x1F, 0x2F, 0x37, 0x3F):
        ret.append((bytes((opcode,)), ""))

    for opcode in (0x09, 0x19, 0x29):
        ret.append((bytes((opcode,)), ""))

    for opcode in (0xC1, 0xD1, 0xE1):
        ret.append((bytes((opcode,)), ""))

    for pushed in (0xC5, 0xD5, 0xE5):
        for popped in (0xC1, 0xD1, 0xE1):
            ret.append((bytes((pushed, popped)), ""))

    return ret


CASES:list[tuple[bytes, str]] = families()
"""
Every instruction under test.
"""


@pytest.mark.parametrize(("code", "pairs"), CASES)
def test_an_instruction_runs_as_the_model_says(
    code:bytes,
    pairs:str,
) -> None:
    """
    From many states, the translation of each instruction leaves the
    registers, Z, C and memory as the model of the SM83 does, with every
    flag read after it and with none.
    """
    random_:random.Random = random.Random(code.hex())

    for _ in range(SEEDS):
        state:Any = state_of(random_, pairs)
        compare(code, LIVE_TAIL, state, True, "live")
        compare(code, DEAD_TAIL, state, False, "dead")


PREFIXES:list[tuple[str, bytes]] = [
    ("nothing", b""),
    ("cp d8", bytes.fromhex("fe05")),
    ("sub d8", bytes.fromhex("d605")),
    ("cp b", bytes.fromhex("b8")),
    ("sub b", bytes.fromhex("90")),
    ("add b", bytes.fromhex("80")),
    ("and b", bytes.fromhex("a0")),
]
"""
What comes before a conditional jump, to set the flags it reads.
"""

CONDITIONS:dict[str, int] = {"nz": 0, "z": 1, "nc": 2, "c": 3}
"""
Each condition's number in the opcodes.
"""

AFTER_LIVE:bytes = bytes.fromhex("3800" "c9")
"""
Where both ways meet, with the carry read afterwards.
"""

AFTER_DEAD:bytes = bytes.fromhex("af" "c9")
"""
Where both ways meet, with every flag written before it is read.
"""


def jump_program(
    kind:str,
    condition:str,
    prefix:bytes,
    after:bytes,
) -> tuple[bytes, list[bytes]]:
    """
    Make a small program around a conditional jump, call or return: the
    prefix, the jump over one `inc b`, and what follows where they meet.

    Args:
        kind: jr, jp, call or ret
        condition: nz, z, nc or c
        prefix: what sets the flags
        after: what follows

    Returns:
        the program's bytes, and the instructions the model runs when the
        jump is taken, then when it is not
    """
    number:int = CONDITIONS[condition]
    inc_b:bytes = bytes.fromhex("04")
    here:int = SOURCE_START.offset + len(prefix)
    jump:bytes
    taken:list[bytes]
    ret:tuple[bytes, list[bytes]]

    if (kind == "jr"):
        jump = bytes((0x20 + (number * 8), len(inc_b)))
        program:bytes = prefix + jump + inc_b + after
        taken = []
    elif (kind == "jp"):
        where:int = here + 3 + len(inc_b)
        jump = bytes((0xC2 + (number * 8),)) + where.to_bytes(2, "little")
        program = prefix + jump + inc_b + after
        taken = []
    elif (kind == "call"):
        # The routine is after the return: inc c, ret.
        routine:int = here + 3 + len(inc_b) + len(after)
        jump = bytes((0xC4 + (number * 8),)) + routine.to_bytes(2, "little")
        program = prefix + jump + inc_b + after + bytes.fromhex("0c" "c9")
        taken = [bytes.fromhex("0c")]
    else:
        jump = bytes((0xC0 + (number * 8),))
        program = prefix + jump + inc_b + after
        taken = []

    ret = (program, taken)

    return ret


def expected_after(
    kind:str,
    prefix:bytes,
    state:Any,
    condition:str,
    routine:list[bytes],
) -> Any:
    """
    Run the program's instructions on the model.

    Args:
        kind: jr, jp, call or ret
        prefix: what sets the flags
        state: the state before
        condition: the jump's
        routine: what runs when a call is taken

    Returns:
        the state after
    """
    here:Any = state

    if (len(prefix) > 0):
        here = model.run(here, prefix).state

    number:int = CONDITIONS[condition]
    opcode:int = {"jr": 0x20, "jp": 0xC2, "call": 0xC4, "ret": 0xC0}[kind]
    jumped:Any = model.run(here, bytes((opcode + (number * 8), 0, 0)))
    here = jumped.state

    if (jumped.taken):
        for code in routine:
            here = model.run(here, code).state

    if ((not jumped.taken) or (kind == "call")):
        here = model.run(here, bytes.fromhex("04")).state

    return here


@pytest.mark.parametrize("kind", ["jr", "jp", "call", "ret"])
@pytest.mark.parametrize("condition", list(CONDITIONS))
@pytest.mark.parametrize(("prefix_name", "prefix"), PREFIXES)
def test_a_conditional_jump_goes_where_the_model_says(
    kind:str,
    condition:str,
    prefix_name:str,
    prefix:bytes,
) -> None:
    """
    A jump, call or return on each condition goes the way the model's does
    after each way of setting the flags, with the carry read afterwards and
    not; where it is not read, the compare and the jump are one run and the
    carry is left the other way up.
    """
    random_:random.Random = random.Random(f"{kind}{condition}{prefix_name}")

    for after, is_live in ((AFTER_LIVE, True), (AFTER_DEAD, False)):
        program, routine = jump_program(kind, condition, prefix, after)
        result, built = translated(program)
        fused:list[int] = [run.taken for run in result.runs if run.taken == 2]

        for _ in range(SEEDS):
            state:Any = state_of(random_, "")
            got:Any = run_translated(program, built, state)
            expected:Any = expected_after(
                kind,
                prefix,
                state,
                condition,
                routine,
            )

            for name, offset in to_snes.OFFSETS.items():
                assert (got.peek(offset, 1) == expected.registers[name]), (
                    f"{name} {kind} {condition} {prefix_name} {state}"
                )

            if (is_live):
                assert (got.has(trace.C) == (expected.flags["c"] == 1))

        # Only a subtraction or compare, and a jr or jp on c or nc whose
        # carry nothing else reads, is one run; a call is read by what it
        # calls, and a ret leaves the function.
        is_borrow:bool = (prefix_name in ("cp d8", "sub d8", "cp b", "sub b"))
        is_carry:bool = (condition in ("c", "nc"))
        wanted:bool = ((is_borrow) and (is_carry) and (not is_live))

        if (kind in ("ret", "call")):
            wanted = False

        assert ((len(fused) > 0) == wanted), (kind, condition, prefix_name)


def test_a_target_that_is_a_number_has_no_rule() -> None:
    """
    A call or jump to an address that is no label of the function and has
    no name is not translated, so the translation stops there.
    """
    for code in ("cd0003", "c30003", "c40003", "c9" "c30003"):
        with pytest.raises(ValueError):
            translated(bytes.fromhex(code) + LIVE_TAIL)


def test_what_reads_the_flags_that_are_not_kept_is_refused() -> None:
    """
    Decimal adjust reads n and h, so it says so and nothing is made.
    """
    with pytest.raises(ValueError, match="not kept"):
        translated(bytes.fromhex("27") + LIVE_TAIL)


@pytest.mark.parametrize(("code", "leaves"), [
    ("c9", False),      # ret: not conditional, so it goes nowhere on
    ("c8", True),       # ret z
    ("2800", False),    # jr z, to the next instruction
    ("c20003", True),   # jp nz, 0x0300: outside the function
    ("00", False),
])
def test_a_condition_that_leaves_the_function_is_known(
    code:str,
    leaves:bool,
) -> None:
    """
    A conditional return, or a jump on a condition to a place that is not
    a label, may leave the function, which what is read after it counts.
    """
    function:Any = decoded(bytes.fromhex(code) + bytes.fromhex("c9"))
    first:Any = function.body[0]
    reader:Any = glorp.isa.sm83.Reader()

    assert (reader.leaves(first) == leaves)


@pytest.mark.parametrize("code", ["f5", "f1"])
def test_push_and_pop_of_af_are_refused(code:str) -> None:
    """
    The flags n and h are not kept, so the pair that holds them is not
    pushed or popped, and it says so.
    """
    with pytest.raises(ValueError, match="not kept"):
        translated(bytes.fromhex(code) + LIVE_TAIL)
