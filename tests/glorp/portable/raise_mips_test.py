"""
Tests of raising a decoded MIPS I function by following what its registers
hold: an address built in a register is the variable there, and what is
loaded, worked and stored is a statement of variables. The raised function,
lowered again, does what the instructions did on the trace.

Every function and address here is made up.
"""

import functools
import struct
from typing import Any

import pytest

from ... import context
from .. import goto_test
from . import (
    lowering_test as lowering,
    random_program,
)

glorp = context.glorp
Address = glorp.address.Address
AddressRange = glorp.address.AddressRange

U8:int = random_program.VARIABLES["seen_u8"][1]
"""
Where the made-up byte is.
"""

U16:int = random_program.VARIABLES["seen_u16"][1]
"""
Where the made-up half word is.
"""

U32:int = random_program.VARIABLES["seen_u32"][1]
"""
Where the made-up word is.
"""

NAMES:dict[Any, str] = {
    Address("psx", None, U8): "main.seen_u8",
    Address("psx", None, U16): "main.seen_u16",
    Address("psx", None, U32): "main.seen_u32",
}
"""
What each is called where the decoder finds it.
"""

WIDTHS:dict[str, int] = {
    "main.seen_u8": 8,
    "main.seen_u16": 16,
    "main.seen_u32": 32,
}
"""
How many bits each is.
"""

END:tuple[int, ...] = (0x03E00008, 0)
"""
`jr ra` and its delay slot, which is a nop.
"""


def words(*held:int) -> bytes:
    """
    Write MIPS words as their bytes.

    Args:
        held: the words

    Returns:
        the bytes
    """
    ret:bytes = b"".join(struct.pack("<I", word) for word in held)

    return ret


def raised(code:bytes) -> tuple[str, bool]:
    """
    Decode a made-up function, lift its jumps, and try to raise it.

    Args:
        code: its bytes

    Returns:
        its source, with names as written there, and whether it was raised
    """
    isa:Any = glorp.isa.mips_i.InstructionSet()
    start:Any = goto_test.PSX_START
    function:Any = glorp.decoder.Decoder(
        isa,
        functools.partial(goto_test.copy_read, {start: code}),
    ).decode("tried", AddressRange(start, start.offset + len(code)), "main")

    glorp.decoder.lift_jumps(function, isa)

    was:bool = glorp.decoder.raise_function(function, isa, WIDTHS, NAMES)
    tree:Any = glorp.lexparse.ast.AST()

    tree.add_node(function)

    ret:tuple[str, bool] = (
        glorp.lexparse.Printer().print_tree(tree).replace("main.", ""),
        was,
    )

    return ret


def address_of(address:int, register:int=8) -> tuple[int, ...]:
    """
    Build an address in a register: `lui` and then `ori`.

    Args:
        address: the address
        register: the register

    Returns:
        the two instructions
    """
    ret:tuple[int, ...] = (
        0x3C000000 | (register << 16) | (address >> 16),
        0x34000000 | (register << 21) | (register << 16) | (address & 0xFFFF),
    )

    return ret


BYTE_LOAD:int = 0x91090000
"""
`lbu t1, 0(t0)`.
"""

BYTE_STORE:int = 0xA1090000
"""
`sb t1, 0(t0)`.
"""

HALF_LOAD:int = 0x95090000
"""
`lhu t1, 0(t0)`.
"""

HALF_STORE:int = 0xA5090000
"""
`sh t1, 0(t0)`.
"""

WORD_LOAD:int = 0x8D090000
"""
`lw t1, 0(t0)`.
"""

WORD_STORE:int = 0xAD090000
"""
`sw t1, 0(t0)`.
"""

CASES:list[tuple[bytes, str, tuple[int, int, int]]] = [
    (words(*address_of(U32), WORD_LOAD, 0, 0x25290001, WORD_STORE, *END),
     "seen_u32 = seen_u32 + 1", (0, 0, 0xFFFFFFFF)),
    (words(*address_of(U8), BYTE_LOAD, 0, 0x25290005, BYTE_STORE, *END),
     "seen_u8 = seen_u8 + 5", (0xFE, 0, 0)),
    (words(*address_of(U8), BYTE_LOAD, 0, 0x2529FFFF, BYTE_STORE, *END),
     "seen_u8 = seen_u8 - 1", (0, 0, 0)),
    (words(*address_of(U16), HALF_LOAD, 0, 0x312900FF, HALF_STORE, *END),
     "seen_u16 = seen_u16 & 0xff", (0, 0x1234, 0)),
    (words(*address_of(U32), WORD_LOAD, 0, 0x01294821, WORD_STORE, *END),
     "seen_u32 = seen_u32 + seen_u32", (0, 0, 0x12345678)),
    (words(*address_of(U32), WORD_LOAD, 0, 0x000948C0, WORD_STORE, *END),
     "seen_u32 = seen_u32 << 3", (0, 0, 0x12345678)),
    (words(*address_of(U8), 0x2409002A, BYTE_STORE, *END),
     "seen_u8 = 0x2a", (7, 0, 0)),
    (words(*address_of(U8, 9), *address_of(U16), HALF_LOAD, 0x00000000,
           0xA1280000, *END),
     None, (0, 0, 0)),
]
"""
Functions of loads, operations and stores, the text each is raised as, and
what the byte, the half word and the word hold before each run. The last
reaches a byte with a half word: it is left as it is.
"""


def memory_of(held:tuple[int, int, int]) -> dict[int, int]:
    """
    Lay out what the variables hold for the trace.

    Args:
        held: the byte, the half word and the word

    Returns:
        each byte of them, by address
    """
    ret:dict[int, int] = {U8: held[0]}

    for number, byte in enumerate(struct.pack("<H", held[1])):
        ret[U16 + number] = byte

    for number, byte in enumerate(struct.pack("<I", held[2])):
        ret[U32 + number] = byte

    return ret


def after(code:bytes, held:tuple[int, int, int]) -> tuple[int, int, int]:
    """
    Run a body, and read the variables after it.

    Args:
        code: the body
        held: what they hold before

    Returns:
        what they hold after
    """
    trace, _ = lowering.ran(code, [], memory_of(held), 1)
    ret:tuple[int, int, int] = (
        trace.peek(U8, 1)[0],
        struct.unpack("<H", trace.peek(U16, 2))[0],
        struct.unpack("<I", trace.peek(U32, 4))[0],
    )

    return ret


@pytest.mark.parametrize("code, text, held", CASES)
def test_a_function_of_loads_and_stores_is_raised_and_does_the_same(
    code:bytes,
    text:str|None,
    held:tuple[int, int, int],
) -> None:
    written, was_raised = raised(code)

    if (text is None):
        assert not was_raised, written
        assert "asm." in written, written

        return

    assert was_raised, written
    assert text in written, written
    assert "asm." not in written, written

    machine:Any = lowering.lowered(written)
    got:tuple[int, int, int] = after(lowering.built(machine), held)

    assert got == after(code, held), written


def test_an_address_that_no_variable_is_at_is_left_as_it_is() -> None:
    written, was_raised = raised(words(
        *address_of(U32 + 0x100),
        WORD_LOAD,
        0,
        0x25290001,
        WORD_STORE,
        *END,
    ))

    assert not was_raised, written


def test_a_function_that_does_not_end_as_a_call_does_is_left_as_it_is() -> None:
    written, was_raised = raised(words(
        *address_of(U32),
        WORD_LOAD,
        0x25290001,
        WORD_STORE,
    ))

    assert not was_raised, written


def test_a_load_is_not_there_for_the_next_instruction() -> None:
    # The add reads t1 as it was before the load, so it is not the load's.
    written, was_raised = raised(words(
        *address_of(U32),
        WORD_LOAD,
        0x25290001,
        WORD_STORE,
        *END,
    ))

    assert not was_raised, written
