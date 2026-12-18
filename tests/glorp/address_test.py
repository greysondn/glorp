"""
Tests for the one address type and its ranges.
"""

import pytest

from .. import context

glorp = context.glorp

Address = glorp.address.Address
AddressRange = glorp.address.AddressRange

def test_addresses_are_equal_when_all_three_facts_are() -> None:
    """
    Checks that space, bank and offset each tell two addresses apart.
    """
    here:Address = Address("psx", None, 0x80012340)

    assert (here == Address("psx", None, 0x80012340))
    assert (here != Address("psx.vram", None, 0x80012340))
    assert (here != Address("psx", "title", 0x80012340))

    # A mirror is the same place and not the same address.
    assert (here != Address("psx", None, 0xA0012340))

def test_an_address_moves_within_its_space_and_bank() -> None:
    """
    Checks that a distance is added to the offset and nothing else, and
    that nothing goes below zero.
    """
    here:Address = Address("psx", "title", 0x80100000)

    assert (here.plus(8) == Address("psx", "title", 0x80100008))

    with pytest.raises(ValueError):
        Address("psx", None, 4).plus(-8)

def test_a_range_ends_one_past_its_last_address() -> None:
    """
    Checks a range's length and that its end is outside it.
    """
    start:Address = Address("psx", None, 0x80100000)
    span:AddressRange = AddressRange(start, 0x80100010)

    assert (span.length == 0x10)
    assert (span.contains(start.plus(0xF)))
    assert (not span.contains(start.plus(0x10)))
    assert (not span.contains(Address("psx", "title", 0x80100000)))

    with pytest.raises(ValueError):
        AddressRange(start, 0x800FFFFF)

def test_ranges_overlap_only_in_one_space_and_bank() -> None:
    """
    Checks that ranges which meet do not overlap, and that two banks at
    one number do not.
    """
    start:Address = Address("psx", None, 0x80100000)
    span:AddressRange = AddressRange(start, 0x80100010)
    after:AddressRange = AddressRange(start.plus(0x10), 0x80100020)
    inside:AddressRange = AddressRange(start.plus(0xC), 0x80100020)
    overlay:AddressRange = AddressRange(
        Address("psx", "title", 0x80100000),
        0x80100010,
    )

    assert (not span.overlaps(after))
    assert (span.overlaps(inside))
    assert (not span.overlaps(overlay))

@pytest.mark.parametrize(("bank", "image"), [
    ("game", "game"),
    ("game:3", "game"),
    ("game:12", "game"),
    ("game:x", None),
    ("other:3", None),
    ("game:", None),
    ("a:b:4", "a:b"),
    ("a:b:c:4", None),
    (None, None),
])
def test_a_rom_bank_is_of_its_image(bank:str|None, image:str|None) -> None:
    """
    An image's name is its own, a switched ROM bank "image:number" is of the
    image before the last colon, and anything else is of none.

    Args:
        bank: the bank
        image: the image it is of, or None
    """
    assert glorp.address.image_of(bank, {"game", "a:b"}) == image
