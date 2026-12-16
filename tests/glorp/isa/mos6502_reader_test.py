"""
Tests of the 6502 reader, which reads through the 65816's back end with
the 6502's own opcodes, cycles and registers.

Every address and byte is invented.
"""

from typing import Any

import pytest

from ... import context

glorp = context.glorp

START:Any = glorp.address.Address("nes", None, 0x8000)
"""
Where the made-up code is.
"""


def reader() -> Any:
    """
    Make a reader.

    Returns:
        it
    """
    ret:Any = glorp.isa.mos6502.Reader()

    return ret

def read_one(code:str) -> tuple[Any, int]:
    """
    Decode one instruction.

    Args:
        code: its bytes, in hex, with what follows

    Returns:
        the instruction and its length
    """
    found:Any = reader()
    ret:tuple[Any, int] = found.decode(
        bytes.fromhex(code),
        START,
        found.initial_state(),
        lambda _: None,
    )

    return ret

@pytest.mark.parametrize(
    "operation",
    glorp.isa.mos6502.ISA.operations,
    ids=lambda operation: f"{operation['opcode']:02X}",
)
def test_every_documented_opcode_reads_as_the_6502(operation:Any) -> None:
    """
    Each of the 151 opcodes decodes to its mnemonic, at the 6502's length
    (brk with the byte it skips), with effects and the table's cycles.

    Args:
        operation: the opcode
    """
    found:Any = reader()
    node, length = read_one(f"{operation['opcode']:02x}1020")
    state:Any = found.initial_state()
    effects:Any = found.effects(node, state)
    fewest, most = found.cycles(node, state)
    expected:int = operation["length"]

    if (operation["mnemonic"] == "brk"):
        expected = 2

    assert (node.mnemonic == operation["mnemonic"])
    assert (node.isa == "mos6502")
    assert (length == expected)
    assert (fewest == operation["cycles"])
    assert (most >= fewest)
    assert (not (effects.reads | effects.writes) &
            glorp.isa.mos6502.reader.ABSENT)

def test_what_is_not_the_6502_is_refused() -> None:
    """
    An opcode only the 65816 has is no 6502 opcode.
    """
    with pytest.raises(LookupError):
        read_one("eb")

def test_brk_leaves_decimal_mode() -> None:
    """
    The 6502's brk does not clear the decimal flag, as the 65816's does.
    """
    found:Any = reader()
    node, _ = read_one("0000")

    assert ("p.d" not in found.effects(node, found.initial_state()).writes)

def test_nothing_is_said_of_its_state() -> None:
    """
    The 6502 has one state, so an entry_state saying anything is refused.
    """
    with pytest.raises(ValueError, match="says nothing"):
        reader().initial_state({"m": 1})

@pytest.mark.parametrize(("code", "count"), [
    ("6cff02", 1),
    ("6c0003", 0),
    ("eaeafe", 0),
])
def test_a_jump_through_a_page_end_is_a_problem(code:str, count:int) -> None:
    """
    jmp through a pointer on a page's last byte reads otherwise on the
    65816, so it is a broken rule.

    Args:
        code: the bytes
        count: how many problems
    """
    span:Any = glorp.address.AddressRange(START, START.offset + 3)
    problems:list[Any] = reader().check(
        [span],
        [],
        lambda _: bytes.fromhex(code),
    )

    assert (len(problems) == count)
