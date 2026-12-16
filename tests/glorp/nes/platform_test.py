"""
Tests of the NES as a machine code is read from: its addresses, an NROM
file's banks and vectors, and a made-up program followed from them in a
project built for the SNES (M7b, step 4).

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

PROGRAM:dict[int, str] = {
    0x0000: "78" "a2ff" "9a" "201080" "4c0780",   # reset
    0x0010: "a900" "8d0020" "60",                 # a call
    0x0020: "40",                                  # nmi
    0x0030: "6c0003",                              # irq: through a pointer
    0x0040: "a8" "b9ff80" "48" "60",               # a table's owner
    0x0050: "1080" "2080",                         # the table
}
"""
The program's code, by where it is in the bank.
"""

VECTORS:str = "2080" "0080" "3080"
"""
The vectors: nmi 0x8020, reset 0x8000, irq 0x8030.
"""


def cartridge() -> bytes:
    """
    Make up an NROM file of one program bank and no character ROM.

    Returns:
        its bytes
    """
    bank:bytearray = bytearray(b"\xea" * glorp.nes.header.PRG_BANK_SIZE)

    for offset, code in PROGRAM.items():
        held:bytes = bytes.fromhex(code)
        bank[offset:offset + len(held)] = held

    vectors:bytes = bytes.fromhex(VECTORS)
    bank[-len(vectors):] = vectors
    ret:bytes = glorp.nes.header.build_header(1, 0) + bytes(bank)

    return ret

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
            platform: nes
        -   name: target
            made: {{size: 0x10000, fill: 0xFF, layout: HiROM}}
{more}
"""
"""
The project: the NES program as a source, and a made SNES target.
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

def at(offset:int) -> Any:
    """
    Name a place in the source image.

    Args:
        offset: where on the bus

    Returns:
        the address
    """
    ret:Any = Address("nes", "game", offset)

    return ret

@pytest.mark.parametrize(("number", "place"), [
    (0x0010, 0x0010),
    (0x0810, 0x0010),
    (0x1FFF, 0x07FF),
    (0x2008, 0x2000),
    (0x3FFF, 0x2007),
    (0x4016, 0x4016),
    (0xC000, 0xC000),
])
def test_mirrors_are_one_spelling(number:int, place:int) -> None:
    """
    Work RAM and the picture registers are read as their one place.

    Args:
        number: as written
        place: the place
    """
    platform:Any = glorp.nes.platform.Platform()

    assert (platform.address(number).offset == place)

def test_one_bank_shows_twice_and_the_vectors_are_entries() -> None:
    """
    An NROM file of one bank shows at 0x8000 and at 0xC000, and its three
    vectors are entries.
    """
    platform:Any = glorp.nes.platform.Platform()
    loaded:list[Any] = platform.loaded(cartridge(), "game")
    entries:list[Any] = platform.entries(cartridge(), "game")

    assert ([span.start.offset for _, span in loaded] == [0x8000, 0xC000])
    assert ({position for position, _ in loaded} == {16})
    assert (entries == [
        (at(0x8020), "the nmi vector"),
        (at(0x8000), "the reset vector"),
        (at(0x8030), "the irq vector"),
    ])

def test_a_board_that_switches_banks_is_refused() -> None:
    """
    A mapper other than NROM is refused by its number.
    """
    data:bytes = glorp.nes.header.build_header(1, 0, mapper=1) + bytes(
        glorp.nes.header.PRG_BANK_SIZE,
    )

    with pytest.raises(NotImplementedError, match="Mapper 1"):
        glorp.nes.platform.Platform().loaded(data)

def test_the_nes_is_no_build_target(tmp_path:pathlib.Path) -> None:
    """
    A project for the NES itself is refused: it is only read from.
    """
    path:pathlib.Path = tmp_path / "game.yaml"
    path.write_text(
        "meta:\n    game: made up\n    platform: nes\n" +
        "    versions:\n        built: {files: {}}\n",
        encoding="utf-8",
    )

    with pytest.raises(NotImplementedError, match="'nes' is not built"):
        glorp.analysis.Analysis(path, [])

def test_code_is_followed_from_the_vectors(tmp_path:pathlib.Path) -> None:
    """
    From the vectors, the reset code, what it calls and the nmi are known
    instruction by instruction, and the irq's jump through a pointer is
    left unsure, as no table is said.
    """
    graph:Any = project_of(tmp_path).source_code("game")
    starts:frozenset[Any] = graph.starts()

    for offset in (0x8000, 0x8001, 0x8003, 0x8004, 0x8007, 0x8010, 0x8015,
                   0x8020, 0x8030):
        assert (at(offset) in starts)

    assert (at(0x8002) not in starts)
    assert (not graph.is_whole())

def test_a_table_said_is_followed(tmp_path:pathlib.Path) -> None:
    """
    A jump table in the source image, two bytes an entry as the NES has,
    is followed from, and only the irq, which owns no table, is unsure.
    """
    more:str = (
        "functions:\n"
        "    -   {name: irq, address: 0x8030, bank: game, length: 3}\n"
        "    -   {name: dispatch, address: 0x8040, bank: game, length: 6}\n"
        "annotations:\n"
        "    -   {kind: jump_table, address: 0x8050, bank: game, count: 2,\n"
        "         owner: dispatch}\n"
    )
    found:Any = project_of(tmp_path, more)
    graph:Any = found.source_code("game")

    assert ([f["name"] for f in found.source_functions["game"]] ==
            ["irq", "dispatch"])
    assert (found.functions == [])
    assert (at(0x8010) in graph.starts())
    assert (graph.found_at(at(0x8002)) == glorp.jumps.Found.INSIDE)
    assert (graph.unfollowed() == [
        glorp.address.AddressRange(at(0x8030), 0x8033),
    ])

def test_a_source_function_is_not_replaced(tmp_path:pathlib.Path) -> None:
    """
    A function in the source image is used, never replaced where it is.
    """
    more:str = (
        "functions:\n"
        "    -   {name: irq, address: 0x8030, bank: game, length: 3,\n"
        "         action: {type: replace, body: better.irq}}\n"
    )

    with pytest.raises(ValueError, match="only used"):
        project_of(tmp_path, more)
