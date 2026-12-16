"""
The SNES's sound processor as a machine of its own (see glorp.contract).

The SPC700 sees 64 KB of sound RAM, which a program is copied into before it
runs. A project for one is a made image of that RAM: what is built into it
is the program, to be copied in by the main processor's code. Its addresses
are the numbers the SPC700 uses. Its registers, at 0xF0 to 0xFF, and the
boot ROM over the top 64 bytes are the hardware's, not the image's: nothing
here stops a build writing there, as a program may be meant to be copied
in below them.
"""

from typing import Optional

from glorp.address import (
    Address,
    AddressRange,
)
from glorp.isa.spc700.instruction_set import InstructionSet

NAME:str = "snes_apu"
"""
The platform's name, as meta's platform says it.
"""

SPACE:str = "apu"
"""
The space its addresses are in: sound RAM.
"""

SPACE_WORDS:frozenset[str] = frozenset((NAME, SPACE))
"""
What data may call its space, in lowercase.
"""

MADE_EXTENSION:str = ".bin"
"""
What a made image's file ends with: sound RAM, as it is copied in.
"""

POINTER_BYTES:int = 2
"""
How long an address is.
"""

RAM_BYTES:int = 0x10000
"""
How much sound RAM there is, which is all it can address.
"""

LAYOUT_WORDS:frozenset[str] = frozenset(("ram",))
"""
The layouts a made image may say, in lowercase: sound RAM from 0.
"""


class Platform:
    """
    The SNES's sound processor: the SPC700 and its RAM.
    """

    def __init__(self) -> None:
        """
        Make one, with a processor of its own.
        """
        self.name:str = NAME
        self.pointer_bytes:int = POINTER_BYTES
        self.made_extension:str = MADE_EXTENSION
        self.instruction_set:InstructionSet = InstructionSet()

    def address(
        self,
        number:int,
        space:Optional[str]=None,
        bank:Optional[str]=None,
    ) -> Address:
        """
        Read an address as a data file writes it.

        Args:
            number: the number, as the SPC700 uses it
            space: what it says it is in, or None for sound RAM
            bank: the image it is in, or None

        Returns:
            the address

        Raises:
            NotImplementedError: for a space that is not built
            ValueError: when it is no address in sound RAM
        """
        if ((space is not None) and (space.lower() not in SPACE_WORDS)):
            raise NotImplementedError(
                f"The space {space!r} is not built: the sound processor " +
                f"has only {SPACE}"
            )

        if ((number < 0) or (number >= RAM_BYTES)):
            raise ValueError(f"{number:#x} is not in sound RAM")

        ret:Address = Address(SPACE, bank, number)

        return ret

    def entries(
        self,
        data:bytes,
        bank:Optional[str]=None,
    ) -> list[tuple[Address, str]]:
        """
        Find where a file says the processor enters it: a copy of sound RAM
        says nothing, as the main processor says where to start.

        Args:
            data: all of the file
            bank: the image's name, or None

        Returns:
            none
        """
        ret:list[tuple[Address, str]] = []

        return ret

    def loaded(
        self,
        data:bytes,
        bank:Optional[str]=None,
        layout:Optional[str]=None,
    ) -> list[tuple[int, AddressRange]]:
        """
        Say where a copy of sound RAM shows: all of it, from 0.

        Args:
            data: all of the file
            bank: the image's name, put in every address, or None
            layout: "ram" for a made image, or None for a file

        Returns:
            the one run, from the start of the file

        Raises:
            ValueError: for a layout that is no layout, or a file larger
                        than sound RAM
        """
        if ((layout is not None) and (layout.lower() not in LAYOUT_WORDS)):
            raise ValueError(
                f"{layout!r} is no layout of sound RAM: say " +
                " or ".join(sorted(LAYOUT_WORDS))
            )

        if (len(data) > RAM_BYTES):
            raise ValueError(
                f"{len(data):#x} bytes is more than sound RAM's " +
                f"{RAM_BYTES:#x}"
            )

        ret:list[tuple[int, AddressRange]] = [
            (0, AddressRange(Address(SPACE, bank, 0), len(data))),
        ]

        return ret
