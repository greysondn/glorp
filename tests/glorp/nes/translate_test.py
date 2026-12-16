"""
Tests of the identity and site rules (M7b, step 5): a made-up NES program
translated from the 6502 to the 65816 in emulation mode, each hardware
access a call to a shim of the same length, so that nothing moves.

The program is laid out where a HiROM image shows it in bank 0x01: the
upper half of bank 0xC1, as snesai's LoROM bank 0x01 does, so that every
NES address is still right and work RAM and the registers show. Every
address, name and byte is invented.
"""

import pathlib
from typing import Any

import pytest

from ... import context

glorp = context.glorp

# Nothing else brings them in.
import glorp.analysis  # noqa: E402
import glorp.translate  # noqa: E402

Address = glorp.address.Address
ast = glorp.lexparse.ast

CODE:str = (
    "78"        # C000 sei
    "a980"      # C001 lda #$80
    "8d0020"    # C003 sta $2000: a site
    "ad0220"    # C006 lda $2002: a site
    "10fb"      # C009 bpl C006
    "8d0003"    # C00B sta $0300: work RAM, kept
    "4c0ec0"    # C00E jmp C00E
)
"""
The reset code: the picture turned on, a wait for the vertical blank.
"""

PLACES:dict[int, str] = {0x2000: "ppuctrl", 0x2002: "ppustatus"}
"""
The NES hardware these sites name.
"""

SHIMS:dict[str, Any] = {
    "shims.ppuctrl_write": Address("snes", None, 0xC18000),
    "shims.ppustatus_read": Address("snes", None, 0xC18003),
}
"""
Where the made-up shims are, in the free lower half of bank 0xC1.
"""

ENTERED:dict[str, int] = {"e": 1, "m": 1, "x": 1, "dp": 0, "db": 0x01}
"""
The 65816's state as the translated code runs: emulation, with the data
bank where work RAM and the registers show.
"""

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
functions:
    -   {{name: reset, address: 0xC000, bank: game, length: 0x11}}
"""
"""
The project: the NES program as a source, with its reset code named.
"""


def cartridge() -> bytes:
    """
    Make up an NROM file of one program bank, its reset vector at 0xC000.

    Returns:
        its bytes
    """
    bank:bytearray = bytearray(b"\xea" * glorp.nes.header.PRG_BANK_SIZE)
    code:bytes = bytes.fromhex(CODE)
    bank[:len(code)] = code
    bank[-6:] = bytes.fromhex("00c0" "00c0" "00c0")
    ret:bytes = glorp.nes.header.build_header(1, 0) + bytes(bank)

    return ret

def decoded_reset(folder:pathlib.Path) -> Any:
    """
    Read the project and decode the reset code with the NES's reader.

    Args:
        folder: where to write the project

    Returns:
        the tree
    """
    data:bytes = cartridge()
    path:pathlib.Path = folder / "game.yaml"
    path.write_text(
        MAP.format(sha1=glorp.image.checksum(data)),
        encoding="utf-8",
    )
    project:Any = glorp.analysis.Analysis(path, [data]).project
    function:Any = project.source_functions["game"][0]
    reader:Any = project.machine_of("game").instruction_set
    ret:Any = glorp.decoder.Decoder(reader, project.original.read).decode(
        "reset",
        function["found"],
    )

    return ret

def shim_of(node:Any, place:str) -> str|None:
    """
    Choose a shim by the register and whether it is written or read.

    Args:
        node: the instruction
        place: the register's name

    Returns:
        the shim's name
    """
    ret:str|None = None

    if (node.mnemonic == "sta"):
        ret = f"shims.{place}_write"
    elif (node.mnemonic == "lda"):
        ret = f"shims.{place}_read"

    return ret

def translator(keep_length:bool=True, call:str="jsr") -> Any:
    """
    Make the translator from the 6502 to the 65816.

    Args:
        keep_length: whether nothing may move
        call: the call each site becomes

    Returns:
        it
    """
    target:Any = glorp.snes.platform.Platform().instruction_set
    kind:str = "absolute"

    if (call == "jsl"):
        kind = "long"

    ret:Any = glorp.translate.Translator(
        glorp.isa.mos6502.Reader(),
        target,
        [
            glorp.translate.site(
                PLACES,
                shim_of,
                ast.ASTInstruction(
                    "w65816",
                    call,
                    [ast.ASTOperand(kind, [ast.ASTReference("shim")])],
                ),
            ),
            glorp.translate.identity("mos6502", "w65816"),
        ],
        keep_length,
    )

    return ret

def test_sites_become_shims_and_nothing_moves(tmp_path:pathlib.Path) -> None:
    """
    The two hardware accesses become calls to their shims, three bytes
    each; every other byte is the program's own, the branch and the jump
    included, laid out where the source was.
    """
    result:Any = translator().translate(
        decoded_reset(tmp_path),
        target_entered=ENTERED,
    )
    target:Any = glorp.snes.platform.Platform().instruction_set
    layout:Any = glorp.layout.Layout([target], symbols=SHIMS)
    placement:Any = layout.add(
        result.function,
        Address("snes", None, 0xC1C000),
        entry=ENTERED,
    )
    built:bytes = layout.build()[0]["code"]
    expected:bytearray = bytearray(bytes.fromhex(CODE))
    expected[0x3:0x6] = bytes.fromhex("200080")
    expected[0x6:0x9] = bytes.fromhex("200380")

    assert (built == bytes(expected))
    assert (result.function.entry_isa == "w65816")

    for run in result.runs:
        assert (run.source_length == run.target_length)

    # Each source place is where it was, a bank over.
    for source, target_place in glorp.translate.address_map(
        placement,
    ).items():
        assert (target_place.offset == 0xC10000 | source.offset)

def test_a_longer_call_is_refused_where_nothing_may_move(
    tmp_path:pathlib.Path,
) -> None:
    """
    A site made a long call is a byte longer than it was, which is refused
    when nothing may move.
    """
    with pytest.raises(ValueError, match="3 bytes and becomes 4"):
        translator(call="jsl").translate(
            decoded_reset(tmp_path),
            target_entered=ENTERED,
        )

def test_a_longer_call_is_counted_where_things_may_move(
    tmp_path:pathlib.Path,
) -> None:
    """
    Where lengths need not be kept, each run says how long it was and is.
    """
    result:Any = translator(keep_length=False, call="jsl").translate(
        decoded_reset(tmp_path),
        target_entered=ENTERED,
    )
    lengths:list[tuple[int, int]] = []

    for run in result.runs:
        lengths.append((run.source_length, run.target_length))

    assert (lengths == [(1, 1), (2, 2), (3, 4), (3, 4), (2, 2), (3, 3),
                        (3, 3)])
