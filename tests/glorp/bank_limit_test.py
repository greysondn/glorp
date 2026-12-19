"""
Tests of how an array that asks for a bank is held to its free space.
"""

import pytest

from .. import context

glorp = context.glorp

# Nothing else of the tests names them by this module.
import glorp.address  # noqa: E402
import glorp.patcher  # noqa: E402

address = glorp.address
patcher = glorp.patcher


def _span(start:int, end:int, bank:str|None=None) -> address.AddressRange:
    """
    Make a stretch of free space.

    Args:
        start: its first offset
        end: one past its last
        bank: its bank's name, if it has one

    Returns:
        the stretch
    """
    ret:address.AddressRange = address.AddressRange(
        address.Address("snes", bank, start), end,
    )

    return ret


@pytest.mark.parametrize("wanted, start, end, limit", [
    (None, 0x808000, 0x80C000, 0x80C000),
    ("0x80", 0x808000, 0x80C000, 0x80C000),
    ("0x81", 0x808000, 0x80C000, None),
    # A stretch across two banks is cut at the end of the one asked for.
    ("0x80", 0x80F000, 0x811000, 0x810000),
    ("0x81", 0x80F000, 0x811000, 0x811000),
    ("0x82", 0x80F000, 0x811000, None),
])
def test_a_stretch_is_used_only_as_far_as_the_bank_asked_for(
    wanted:str|None,
    start:int,
    end:int,
    limit:int|None,
) -> None:
    """
    Checks that free space outside the bank is not used, and free space that
    runs on past it is used to its end only.
    """
    assert patcher._bank_limit(wanted, _span(start, end)) == limit


def test_a_named_bank_is_the_stretch_in_that_bank() -> None:
    """
    Checks that a bank by name takes the free space of that bank, and no
    other.
    """
    assert patcher._bank_limit("prg3", _span(0, 8, "prg3")) == 8
    assert patcher._bank_limit("prg3", _span(0, 8, "prg4")) is None


def test_a_body_that_straddles_the_bank_is_not_in_it() -> None:
    """
    Checks that a placed body is in the bank only when all of it is.
    """
    assert patcher._is_in_bank("0x80", _span(0x80FFFE, 0x810002)) is False
    assert patcher._is_in_bank("0x80", _span(0x80FFF0, 0x810000)) is True
    assert patcher._is_in_bank(None, _span(0x80FFFE, 0x810002)) is True
