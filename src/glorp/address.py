"""
The one address type, and ranges of it. See docs/internals/layout.md, "The one
address type".

Nothing here knows a machine. Whether two addresses reach the same place,
and where one is in a file, are asked of that machine's address space.
"""

import dataclasses
from collections.abc import Container

BANK_SEPARATOR:str = ":"
"""
What goes between an image's name and a switched ROM bank's number in the
bank of an address, as "game:3": a machine whose images hold banks that the
processor switches names each so, and what is before the last separator is
the image.
"""


def image_of(bank:str|None, images:Container[str]) -> str|None:
    """
    Find the image a bank is of: the image itself, or the image a ROM bank
    named "image:number" is in.

    Args:
        bank: an address's bank, or None
        images: the names of the images there are

    Returns:
        the image's name, or None when the bank is no image's
    """
    ret:str|None = None

    if (bank is not None):
        if (bank in images):
            ret = bank
        elif (BANK_SEPARATOR in bank):
            head, _, tail = bank.rpartition(BANK_SEPARATOR)

            if ((tail.isdigit()) and (head in images)):
                ret = head

    return ret


@dataclasses.dataclass(frozen=True)
class Address:
    """
    A place: whose numbering, what is switched in there, and the number.

    Attributes:
        space: whose numbering the number is in, such as "psx"
        bank: what is switched or loaded in there where the number does not
              say, such as an overlay's name, or None
        offset: the number as that space writes it
    """

    space:str
    bank:str|None
    offset:int

    def __post_init__(self) -> None:
        """
        Refuse what cannot be an address.

        Raises:
            ValueError: when the offset is below zero
        """
        # No space numbers anything below zero.
        if (self.offset < 0):
            raise ValueError(f"An address cannot be at {self.offset:#x}")

    def __str__(self) -> str:
        """
        Write the address for a person to read.

        Returns:
            the space, the bank if there is one, and the number
        """
        ret:str = f"{self.space} {self.offset:#x}"

        # A bank goes with the space it is in.
        if (self.bank is not None):
            ret = f"{self.space}/{self.bank} {self.offset:#x}"

        return ret

    def plus(self, distance:int) -> "Address":
        """
        Find the address some way along from this one.

        Args:
            distance: how far, in either direction

        Returns:
            that address, in the same space and bank

        Raises:
            ValueError: when that is below zero
        """
        ret:Address = Address(self.space, self.bank, self.offset + distance)

        return ret


@dataclasses.dataclass(frozen=True)
class AddressRange:
    """
    A run of addresses in one space and one bank.

    Attributes:
        start: the first address
        end: the number one past the last
    """

    start:Address
    end:int

    def __post_init__(self) -> None:
        """
        Refuse a range that ends before it starts.

        Raises:
            ValueError: when it does
        """
        # A range with nothing in it is allowed, and is empty.
        if (self.end < self.start.offset):
            raise ValueError(f"{self.start} cannot run back to {self.end:#x}")

    def __str__(self) -> str:
        """
        Write the range for a person to read.

        Returns:
            its start and its exclusive end
        """
        ret:str = f"{self.start} to {self.end:#x}"

        return ret

    @property
    def length(self) -> int:
        """
        How many addresses are in the range.

        Returns:
            the count
        """
        ret:int = self.end - self.start.offset

        return ret

    def contains(self, address:Address) -> bool:
        """
        Say whether an address is in the range, by the number as written.

        Args:
            address: the address

        Returns:
            True when it has the same space and bank, and is inside
        """
        ret:bool = (
            (address.space == self.start.space) and
            (address.bank == self.start.bank) and
            (address.offset >= self.start.offset) and
            (address.offset < self.end)
        )

        return ret

    def overlaps(self, other:"AddressRange") -> bool:
        """
        Say whether two ranges share an address, by the numbers as written.

        Args:
            other: the other range

        Returns:
            True when they share at least one
        """
        first:int = max(other.start.offset, self.start.offset)
        end:int = min(other.end, self.end)

        # They have to be in the same numbering to share anything.
        ret:bool = (
            (other.start.space == self.start.space) and
            (other.start.bank == self.start.bank) and
            (first < end)
        )

        return ret
