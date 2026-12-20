"""
A game's files as memory: which file is which, and where each lands.

A file is known by its SHA-1 and never by its name. See docs/why/actions.md,
"Which game this is".
"""

import hashlib
import pathlib
import re
from collections.abc import Mapping
from typing import TypedDict

from glorp.address import (
    Address,
    AddressRange,
)

SHA1_FORM:re.Pattern[str] = re.compile(r"[0-9a-f]{40}")
"""
What a SHA-1 is written as.
"""


class Segment(TypedDict):
    """
    A run of a file, and where it is in memory.

    Keys:
        sha1: the file, by the checksum of the original
        position: where the run starts in the file
        span: where it is in memory
    """

    sha1:str
    position:int
    span:AddressRange


class Place(TypedDict):
    """
    A run of bytes in a file.

    Keys:
        sha1: the file, by the checksum of the original
        start: the first byte
        end: one past the last
    """

    sha1:str
    start:int
    end:int


class Image:
    """
    Some files, read by address.
    """

    def __init__(
        self,
        contents:Mapping[str, bytes|bytearray],
        segments:list[Segment],
    ) -> None:
        """
        Make a view of some files.

        Args:
            contents: each file's bytes, by the original's checksum
            segments: where their runs are in memory. The list is kept.
        """
        self.contents:Mapping[str, bytes|bytearray] = contents
        self.segments:list[Segment] = segments

    def place_of(self, span:AddressRange) -> Place|None:
        """
        Find where a range is in the files.

        Args:
            span: the range

        Returns:
            the run of a file, or None when all of it is not in one
        """
        ret:Place|None = None

        for segment in self.segments:
            held:AddressRange = segment["span"]

            if ((held.contains(span.start)) and (span.end <= held.end)):
                start:int = (
                    segment["position"] +
                    (span.start.offset - held.start.offset)
                )

                ret = Place(
                    sha1=segment["sha1"],
                    start=start,
                    end=start + span.length,
                )

        return ret

    def read(self, span:AddressRange) -> bytes|None:
        """
        Read a range.

        Args:
            span: the range

        Returns:
            its bytes, or None when no file given has them
        """
        ret:bytes|None = None
        place:Place|None = self.place_of(span)

        if (place is not None):
            data:bytes|bytearray|None = self.contents.get(place["sha1"])

            # A bank can claim more than its file has.
            if (data is not None):
                if (place["end"] <= len(data)):
                    ret = bytes(data[place["start"]:place["end"]])

        return ret


def checksum(data:bytes|bytearray) -> str:
    """
    Work out what a file is known by.

    Args:
        data: all of it

    Returns:
        its SHA-1, in hex
    """
    ret:str = hashlib.sha1(data, usedforsecurity=False).hexdigest()

    return ret

def is_checksum(text:object) -> bool:
    """
    Say whether something is written as a SHA-1.

    Args:
        text: what was written

    Returns:
        True if it is 40 hex digits in lowercase
    """
    ret:bool = False

    if (isinstance(text, str)):
        ret = (SHA1_FORM.fullmatch(text) is not None)

    return ret

def read_file(path:pathlib.Path) -> tuple[str, bytes]:
    """
    Read a file and work out what it is known by.

    Args:
        path: the file

    Returns:
        its checksum and its bytes
    """
    data:bytes = path.read_bytes()
    ret:tuple[str, bytes] = (checksum(data), data)

    return ret

def overlaps(first:Place, second:Place) -> bool:
    """
    Say whether two runs share a byte of one file.

    Args:
        first: one run
        second: the other

    Returns:
        True when they share at least one
    """
    ret:bool = (
        (first["sha1"] == second["sha1"]) and
        (max(first["start"], second["start"]) <
         min(first["end"], second["end"]))
    )

    return ret

def add_segments(known:list[Segment], new:list[Segment]) -> None:
    """
    Add runs to those known, refusing two files at one address.

    Args:
        known: what is known, which is changed
        new: what to add

    Raises:
        ValueError: when they disagree about what is at an address
    """
    for segment in new:
        span:AddressRange = segment["span"]

        for other in known:
            if (span.overlaps(other["span"])):
                if (_base_of(segment) != _base_of(other)):
                    raise ValueError(
                        f"{span} and {other['span']} come from different " +
                        "places in the files. An overlay has to be a bank " +
                        "of its own"
                    )

        if (segment not in known):
            known.append(segment)

def _base_of(segment:Segment) -> tuple[str, Address, int]:
    """
    Say what maps a segment's addresses to its file.

    Args:
        segment: the segment

    Returns:
        what is equal for two that map an address alike
    """
    start:Address = segment["span"].start
    ret:tuple[str, Address, int] = (
        segment["sha1"],
        Address(start.space, start.bank, 0),
        segment["position"] - start.offset,
    )

    return ret
