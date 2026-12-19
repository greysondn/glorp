"""
Tests of `x = x + y` on a byte or a word of memory: it is lowered as the
smallest form there is, and of those the fastest, and still does what it
means on the trace.

Every variable and number here is made up.
"""

from typing import Any

import pytest

from . import w65816_lowering_test as lowering

BYTE:int = 0x7E1234
"""
Where the made-up byte is.
"""

WORD:int = 0x7E3FFF
"""
Where the made-up word is, over the end of a page.
"""


def run(source:str, byte:int, word:int) -> tuple[str, int, int, int]:
    """
    Lower a body, run it, and read what it left.

    Args:
        source: the statement
        byte: what the byte holds before
        word: what the word holds before

    Returns:
        the machine level text, the bytes of the code, and the byte and
        the word as they are after
    """
    machine:Any = lowering.lowered(f"def tried():\n    {source}\n", "jsl")
    code:bytes = lowering.built(machine)
    memory:dict[int, int] = {
        BYTE: byte,
        WORD: word & 0xFF,
        WORD + 1: word >> 8,
    }
    trace, _ = lowering.ran(code, [0, 0, 0], memory, 0, True, 1)
    ret:tuple[str, int, int, int] = (
        lowering.printed(machine),
        len(code),
        trace.peek(BYTE, 1),
        trace.peek(WORD, 2),
    )

    return ret


@pytest.mark.parametrize("source, byte, word, after_byte, after_word", [
    ("seen_u8 = seen_u8 + 1", 255, 0, 0, 0),
    ("seen_u8 = seen_u8 - 1", 0, 0, 255, 0),
    ("seen_u8 = seen_u8 + 200", 100, 0, 44, 0),
    ("seen_u8 = seen_u8 & 15", 0x7C, 0, 0x0C, 0),
    ("seen_u8 = seen_u8 | 4", 0x01, 0, 0x05, 0),
    ("seen_u8 = seen_u8 ^ 255", 0x0F, 0, 0xF0, 0),
    ("seen_u16 = seen_u16 + 1", 0, 0xFFFF, 0, 0),
    ("seen_u16 = seen_u16 - 3", 0, 2, 0, 0xFFFF),
    ("seen_u16 = seen_u16 + 1000", 0, 65000, 0, 464),
    ("seen_u16 = seen_u16 & 0xFF00", 0, 0x1234, 0, 0x1200),
    ("seen_u16 = seen_u16 + seen_u16", 0, 0x4321, 0, 0x8642),
    ("seen_u16 = seen_u16 - seen_u16", 0, 0x4321, 0, 0),
    ("seen_u16 = seen_u16 | seen_u16", 0, 0x4321, 0, 0x4321),
])
def test_a_variable_worked_in_place_does_what_it_means(
    source:str,
    byte:int,
    word:int,
    after_byte:int,
    after_word:int,
) -> None:
    """
    Checks that each shape leaves the byte and the word as the sum says,
    wrapping at their width, and that the other is not touched.
    """
    _, _, got_byte, got_word = run(source, byte, word)
    expected_byte:int = after_byte if ("seen_u8" in source) else byte
    expected_word:int = after_word if ("seen_u16" in source) else word

    assert (got_byte == expected_byte), source
    assert (got_word == expected_word), source


def test_it_is_a_load_the_operation_and_a_store_and_nothing_else() -> None:
    """
    Checks that a byte is worked in byte mode with no widening and masking,
    and a word with no copy to the frame.
    """
    byte:str = run("seen_u8 = seen_u8 | 4", 1, 0)[0]
    word:str = run("seen_u16 = seen_u16 + seen_u16", 0, 1)[0]

    assert ("asm.and_(" not in byte), byte
    assert ("asm.ora(imm8(4))" in byte), byte
    assert ("stack(" not in word), word
    assert (word.count("asm.lda(") == 1), word
    assert (word.count("asm.sta(") == 1), word


def test_a_few_steps_are_increments_where_that_is_smaller() -> None:
    """
    Checks the choice between forms: of equal meaning the smallest, so a
    step of three on a word is three decrements of A and a step of 1000 is
    the subtract, and for a byte the steps cost the same size up to two.
    """
    small:str = run("seen_u16 = seen_u16 - 3", 0, 5)[0]
    large:str = run("seen_u16 = seen_u16 - 1000", 0, 5)[0]
    byte_two:str = run("seen_u8 = seen_u8 + 2", 0, 0)[0]
    byte_three:str = run("seen_u8 = seen_u8 + 3", 0, 0)[0]

    assert (small.count("asm.dec(reg.a)") == 3), small
    assert ("asm.sbc(" not in small), small
    assert ("asm.sbc(imm16(0x3e8))" in large), large
    assert (byte_two.count("asm.inc(reg.a)") == 2), byte_two
    assert ("asm.adc(imm8(3))" in byte_three), byte_three


def test_where_a_16_bit_address_reaches_it_is_an_increment_of_memory() -> None:
    """
    Checks that with the data bank known, a step of one on a word is one
    `inc` of memory, three bytes and no load or store, and that the byte
    in the same bank is one too.
    """
    for source, step in (
        ("seen_u16 = seen_u16 + 1", "inc"),
        ("seen_u16 = seen_u16 - 1", "dec"),
        ("seen_u8 = seen_u8 + 1", "inc"),
    ):
        machine:Any = lowering.lowered(
            f"def tried():\n    {source}\n",
            "jsl",
            {"db": 0x7E},
        )
        shown:str = lowering.printed(machine)

        assert (f"asm.{step}(absolute(" in shown), shown
        assert ("asm.lda(" not in shown), shown
        assert ("asm.sta(" not in shown), shown
