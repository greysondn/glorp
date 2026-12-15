"""
Memory maps: what lives at which address of a machine, and what mirrors
what.

A map here is a flat list of regions, which is enough for the NES and the
Game Boy. A region's end is exclusive: one past its last address. The SNES's map depends on the cartridge and has banks, so it has
its own translation functions in glorp.snes.memory.
"""

from enum import Enum
from typing import NotRequired, TypedDict


class RegionKind(Enum):
    """
    What sits behind a region of addresses.
    """

    RAM = "work or battery RAM"
    ROM = "program ROM, banked or not"
    REGISTERS = "hardware registers"
    VIDEO = "video memory"
    AUDIO = "audio memory"
    EXPANSION = "cartridge expansion space"
    UNMAPPED = "nothing, or nothing a program should use"


class MemoryRegion(TypedDict):
    """
    A run of addresses that behave alike.

    Keys:
        name: what the region is called
        start: its first address
        end: one past its last address
        kind: what is behind it
        mirror_of: when the region is a mirror, the start of the run it
                   repeats
        mirror_size: when the region is a mirror, how long the repeating run
                     is. An address in the region reads and writes the
                     address that many bytes along its run, wrapped.
        note: anything a person porting code to or from the machine should
              know
    """

    name:str
    start:int
    end:int
    kind:RegionKind
    mirror_of:NotRequired[int]
    mirror_size:NotRequired[int]
    note:NotRequired[str]


class MemoryMap:
    """
    A machine's address space, as a list of regions that do not overlap.
    """

    def __init__(self, name:str, regions:list[MemoryRegion]) -> None:
        """
        Make a map.

        Args:
            name: what the map is of
            regions: the regions, in any order

        Raises:
            ValueError: when two regions overlap, or a region does not end
                        after it starts
        """
        # Keep the regions in address order, which the overlap check needs.
        self.name:str = name
        self.regions:list[MemoryRegion] = sorted(
            regions,
            key=_region_start,
        )

        # Refuse a map that could give one address two answers.
        previous_end:int = 0

        for region in self.regions:
            if (region["end"] <= region["start"]):
                raise ValueError(
                    f"{name}: {region['name']} does not end after it starts"
                )

            if (region["start"] < previous_end):
                raise ValueError(
                    f"{name}: {region['name']} overlaps another"
                )

            previous_end = region["end"]

    def region_at(self, address:int) -> MemoryRegion:
        """
        Find the region an address is in.

        Args:
            address: the address

        Returns:
            the region

        Raises:
            ValueError: when no region holds the address
        """
        ret:MemoryRegion|None = None

        # Find the one region that holds the address.
        for region in self.regions:
            if ((region["start"] <= address) and (address < region["end"])):
                ret = region

        # An address outside every region is the caller's mistake.
        if (ret is None):
            raise ValueError(
                f"{self.name}: nothing is mapped at {address:#x}"
            )

        return ret

    def canonical(self, address:int) -> int:
        """
        Turn an address into the address that really holds its byte, by
        following mirrors until there are none left.

        Args:
            address: the address

        Returns:
            the address of the byte the address shows. An address that is
            not a mirror is its own answer.

        Raises:
            ValueError: when no region holds the address
        """
        region:MemoryRegion = self.region_at(address)
        ret:int = address

        if ("mirror_of" in region):
            offset:int = (address - region["start"]) % region["mirror_size"]
            ret = self.canonical(region["mirror_of"] + offset)

        return ret

    def is_same_byte(self, first:int, second:int) -> bool:
        """
        Tell whether two addresses are the same byte of memory.

        Args:
            first: one address
            second: the other address

        Returns:
            True when both end up at the same canonical address
        """
        ret:bool = (self.canonical(first) == self.canonical(second))

        return ret


def _region_start(region:MemoryRegion) -> int:
    """
    Give a region's first address, for sorting.

    Args:
        region: the region

    Returns:
        its start
    """
    ret:int = region["start"]

    return ret
