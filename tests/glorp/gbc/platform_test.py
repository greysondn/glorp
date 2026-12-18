"""
Tests of the Game Boy as a machine code is read from: its addresses with
ROM banks named, a cartridge file's banks and entries, and a made-up program
followed across banks in a project built for the SNES (M7c, step 9b).

Every address, name and byte is invented.
"""

import pathlib
from typing import Any

import pytest

from ... import context

glorp = context.glorp

# Nothing else brings it in: it is for programs, not the command.
import glorp.analysis  # noqa: E402

Address = glorp.address.Address
AddressRange = glorp.address.AddressRange
BANK:int = glorp.gbc.header.ROM_BANK_SIZE

CODE:dict[int, str] = {
    # Bank 0, the fixed bank.
    0x0040: "d9",                                  # vertical blank: reti
    0x0100: "c35001",                              # entry: jp 0x0150
    0x0150: "cd0003" "cd0040" "c9",                # main: call, call, ret
    0x0300: "3e07" "c9",                           # helper: ld a,7; ret
    # Bank 1, at file 0x4000: calls the fixed helper, then is a chain.
    BANK + 0x0000: "cd0003" "c31040",
    BANK + 0x0010: "c9",
    # Bank 2, at file 0x8000.
    2 * BANK + 0x0000: "3e01" "c9",
}
"""
The program's code by its place in the file.
"""


def cartridge(banks:int=4) -> bytes:
    """
    Make up a cartridge of some ROM banks, padded with 0xFF, with a header
    whose checksum is right.

    Args:
        banks: how many 16 KB banks

    Returns:
        its bytes
    """
    image:bytearray = bytearray(b"\xff" * (banks * BANK))

    for offset, code in CODE.items():
        held:bytes = bytes.fromhex(code)
        image[offset:offset + len(held)] = held

    image[glorp.gbc.header.TITLE_START:glorp.gbc.header.TITLE_START + 4] = (
        b"MADE"
    )
    image[glorp.gbc.header.TYPE_OFFSET] = 0x01
    image[glorp.gbc.header.ROM_SIZE_OFFSET] = 0x01
    glorp.gbc.header.write_checksums(image)

    return bytes(image)

MAP:str = """
meta:
    game: made up
    platform: snes
    versions:
        usa:
            files:
                main: {sha1}
    images:
        -   name: game
            file: main
            platform: gb
        -   name: target
            made: {{size: 0x10000, fill: 0xFF, layout: HiROM}}
{more}
"""
"""
The project: the Game Boy program as a source, and a made SNES target.
"""


def project_of(folder:pathlib.Path, more:str="") -> Any:
    """
    Read the project over the made-up file.

    Args:
        folder: where to write it
        more: what to add to the map

    Returns:
        the project
    """
    data:bytes = cartridge()
    path:pathlib.Path = folder / "game.yaml"
    path.write_text(
        MAP.format(sha1=glorp.image.checksum(data), more=more),
        encoding="utf-8",
    )
    ret:Any = glorp.analysis.Analysis(path, [data]).project

    return ret

def at(bank:int|None, offset:int) -> Any:
    """
    Name a place in the source image.

    Args:
        bank: the ROM bank, or None for an address with none
        offset: where on the bus

    Returns:
        the address
    """
    name:str|None = None

    if (bank is not None):
        name = f"game:{bank}"

    ret:Any = Address("gb", name, offset)

    return ret

@pytest.mark.parametrize(("number", "bank", "place", "named"), [
    (0x0100, "game", 0x0100, "game:0"),
    (0x0100, "game:3", 0x0100, "game:0"),
    (0x0100, "game:0", 0x0100, "game:0"),
    (0x4000, "game:3", 0x4000, "game:3"),
    (0x7FFF, "game:1", 0x7FFF, "game:1"),
    (0x8000, "game", 0x8000, None),
    (0xC123, "game", 0xC123, None),
    (0xC123, None, 0xC123, None),
    (0xE123, None, 0xC123, None),
    (0xFDFF, None, 0xDDFF, None),
    (0xFE00, None, 0xFE00, None),
    (0xFF40, "game:2", 0xFF40, None),
    (0x4000, None, 0x4000, None),
])
def test_an_address_is_in_the_bank_that_shows_it(
    number:int,
    bank:str|None,
    place:int,
    named:str|None,
) -> None:
    """
    The fixed bank shows below 0x4000 whatever bank is said, the switched
    area is the bank said, nothing above 0x8000 is banked, and echo RAM is
    work RAM's one spelling.

    Args:
        number: as written
        bank: the bank said
        place: the number it is spelled with
        named: the bank it is in
    """
    found:Any = glorp.gbc.platform.Platform().address(number, bank=bank)

    assert (found == Address("gb", named, place))

@pytest.mark.parametrize(("number", "bank", "message"), [
    (0x4000, "game", "which: bank: game:NUMBER"),
    (0x4000, "game:0", "not shown from bank 0"),
    (0x10000, None, "past the Game Boy's 16 bit bus"),
    (-1, None, "past"),
])
def test_what_no_bank_shows_is_refused(
    number:int,
    bank:str|None,
    message:str,
) -> None:
    """
    An address in the switched area has to say which bank, and bank 0 is
    not shown there.

    Args:
        number: as written
        bank: the bank said
        message: what the refusal says
    """
    with pytest.raises(ValueError, match=message):
        glorp.gbc.platform.Platform().address(number, bank=bank)

def test_a_space_that_is_not_the_bus_is_refused() -> None:
    """
    The processor's bus is the one space.
    """
    platform:Any = glorp.gbc.platform.Platform()

    assert (platform.address(0x100, "cpu", "game").space == "gb")

    with pytest.raises(ValueError, match="no space of the Game Boy"):
        platform.address(0x100, "psx", "game")

def test_each_rom_bank_shows_in_a_bank_of_its_own() -> None:
    """
    A 64 KB file is bank 0 at 0x0000 and each other at 0x4000, each by its
    place in the file, and a short last bank is only as long as it is.
    """
    platform:Any = glorp.gbc.platform.Platform()
    data:bytes = cartridge()

    assert (platform.loaded(data, "game") == [
        (0 * BANK, AddressRange(at(0, 0x0000), 0x4000)),
        (1 * BANK, AddressRange(at(1, 0x4000), 0x8000)),
        (2 * BANK, AddressRange(at(2, 0x4000), 0x8000)),
        (3 * BANK, AddressRange(at(3, 0x4000), 0x8000)),
    ])

    shorter:list[Any] = platform.loaded(data[:BANK + 0x100], "game")

    assert (shorter[-1] == (
        BANK,
        AddressRange(at(1, 0x4000), 0x4100),
    ))

def test_a_file_that_is_no_cartridge_says_nothing() -> None:
    """
    Bytes whose header checksum is wrong, or that are too short for a
    header, load nowhere and enter nowhere; a layout is refused.
    """
    platform:Any = glorp.gbc.platform.Platform()
    broken:bytearray = bytearray(cartridge())
    broken[glorp.gbc.header.HEADER_CHECKSUM_OFFSET] ^= 0xFF

    assert (platform.loaded(bytes(broken), "game") == [])
    assert (platform.entries(bytes(broken), "game") == [])
    assert (platform.loaded(b"\x00" * 100, "game") == [])

    with pytest.raises(ValueError, match="no made images"):
        platform.loaded(cartridge(), "game", "ram")

def test_the_entry_point_and_vectors_in_use_are_entries() -> None:
    """
    The entry point is one, and so is an interrupt vector that is not
    erased; the rest read as 0xFF and are not.
    """
    found:list[Any] = glorp.gbc.platform.Platform().entries(
        cartridge(),
        "game",
    )

    assert (found == [
        (at(0, 0x0100), "the entry point"),
        (at(0, 0x0040), "the vertical blank vector"),
    ])

def test_the_gb_is_no_build_target(tmp_path:pathlib.Path) -> None:
    """
    A project for the Game Boy itself is refused: it is only read from.
    """
    path:pathlib.Path = tmp_path / "game.yaml"
    path.write_text(
        "meta:\n    game: made up\n    platform: gb\n" +
        "    versions:\n        built: {files: {}}\n",
        encoding="utf-8",
    )

    with pytest.raises(NotImplementedError, match="'gb' is not built"):
        glorp.analysis.Analysis(path, [])

def test_code_is_followed_across_banks(tmp_path:pathlib.Path) -> None:
    """
    From the entry point and the vector, the fixed bank's code is followed,
    its call into the fixed helper from another bank goes to bank 0, and a
    jump inside a switched bank stays in it.
    """
    more:str = (
        "annotations:\n"
        "    -   {address: 0x4000, bank: 'game:1', kind: inner_entry}\n"
    )
    graph:Any = project_of(tmp_path, more).source_code("game")
    starts:frozenset[Any] = graph.starts()

    for place in ((0, 0x0100), (0, 0x0150), (0, 0x0040), (0, 0x0300),
                  (0, 0x0302), (1, 0x4000), (1, 0x4003), (1, 0x4010)):
        assert (at(*place) in starts), place

    # The switched area is not followed from the fixed bank unsaid.
    assert (at(2, 0x4000) not in starts)

def test_a_bank_said_for_the_fixed_code_is_followed(
    tmp_path:pathlib.Path,
) -> None:
    """
    The fixed bank's main calls 0x4000, which is only a bank once it is
    said which is switched in; with it said, bank 2's code is followed.
    """
    more:str = (
        "functions:\n"
        "    -   {name: main, address: 0x0150, bank: 'game:0', length: 7}\n"
        "annotations:\n"
        "    -   {address: 0x0150, bank: 'game:0', kind: entry_state,\n"
        "         state: {rom_bank: 2}}\n"
    )
    graph:Any = project_of(tmp_path, more).source_code("game")
    starts:frozenset[Any] = graph.starts()

    assert (at(2, 0x4000) in starts)
    assert (at(2, 0x4002) in starts)
    assert (at(1, 0x4000) not in starts)

def test_a_source_function_is_not_replaced(tmp_path:pathlib.Path) -> None:
    """
    A function in the source image is used, never replaced where it is.
    """
    more:str = (
        "functions:\n"
        "    -   {name: helper, address: 0x0300, bank: 'game:0', length: 2,\n"
        "         action: {type: replace, body: better.helper}}\n"
    )

    with pytest.raises(ValueError, match="only used"):
        project_of(tmp_path, more)

def test_a_function_in_a_switched_bank_is_found(
    tmp_path:pathlib.Path,
) -> None:
    """
    A function that says its bank is read in that bank and is set apart
    with the image's other source code.
    """
    more:str = (
        "functions:\n"
        "    -   {name: chain, address: 0x4000, bank: 'game:1', length: 8}\n"
    )
    found:Any = project_of(tmp_path, more)

    assert ([f["name"] for f in found.source_functions["game"]] == ["chain"])
    assert (found.functions == [])


def test_a_write_to_the_bank_register_is_followed(
    tmp_path:pathlib.Path,
) -> None:
    """
    The fixed bank's main loads 2 and stores it where MBC1's bank register
    is, then calls 0x4000: with no entry_state, bank 2's code is followed.
    """
    data:bytearray = bytearray(cartridge())
    data[0x0150:0x0150 + 11] = bytes.fromhex(
        "3e02" "ea0020" "cd0040" "c9" "000000"
    )
    glorp.gbc.header.write_checksums(data)
    path:pathlib.Path = tmp_path / "game.yaml"
    path.write_text(
        MAP.format(sha1=glorp.image.checksum(bytes(data)), more=""),
        encoding="utf-8",
    )
    found:Any = glorp.analysis.Analysis(path, [bytes(data)]).project
    starts:frozenset[Any] = found.source_code("game").starts()

    assert (at(2, 0x4000) in starts)
    assert (at(1, 0x4000) not in starts)
