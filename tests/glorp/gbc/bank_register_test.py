"""
Tests of the Game Boy's ROM bank register being found in code (M7c): what
each board's register takes, and the reader following a program's loads and
stores to tell a bank switch from any other store.
"""

from typing import Any

import pytest

from ... import context
from . import platform_test

glorp = context.glorp
Address = glorp.address.Address
mappers = glorp.gbc.mappers
tracking = glorp.isa.sm83.tracking
reader_module = glorp.isa.sm83.reader

HERE:Any = Address("gb", "game:0", 0x0150)
"""
Where the made-up code is.
"""


@pytest.mark.parametrize(
    ("mapper", "banks", "address", "value", "current", "selects", "bank"),
    [
        (mappers.MBC1, 16, 0x2000, 3, None, True, 3),
        (mappers.MBC1, 16, 0x3FFF, 0, None, True, 1),
        (mappers.MBC1, 16, 0x2000, 0x23, None, True, 3),
        (mappers.MBC1, 8, 0x2000, 9, None, True, 1),
        (mappers.MBC1, 16, 0x2000, None, 5, True, None),
        (mappers.MBC1, 64, 0x2000, 3, None, True, None),
        (mappers.MBC1, 16, 0x1FFF, 3, 5, False, None),
        (mappers.MBC1, 16, 0x4000, 3, 5, False, None),
        (mappers.MBC2, 16, 0x2100, 5, None, True, 5),
        (mappers.MBC2, 16, 0x2000, 5, None, False, None),
        (mappers.MBC2, 16, 0x0100, 0x15, None, True, 5),
        (mappers.MBC3, 64, 0x2000, 0x45, None, True, 5),
        (mappers.MBC3, 64, 0x2000, 0, None, True, 1),
        (mappers.MBC5, 64, 0x2000, 0, None, True, 0),
        (mappers.MBC5, 64, 0x2FFF, 7, None, True, 7),
        (mappers.MBC5, 64, 0x3000, 1, 7, True, 7),
        (mappers.MBC5, 512, 0x2000, 7, 0x105, True, 0x107),
        (mappers.MBC5, 512, 0x3000, 1, 7, True, 0x107),
        (mappers.MBC5, 512, 0x3000, 0, 0x107, True, 7),
        (mappers.MBC5, 512, 0x3000, 1, None, True, None),
        (mappers.MBC5, 64, 0x4000, 1, 7, False, None),
        (None, 64, 0x2000, 1, 7, False, None),
    ],
)
def test_a_boards_bank_register(
    mapper:Any,
    banks:int,
    address:int,
    value:int|None,
    current:int|None,
    selects:bool,
    bank:int|None,
) -> None:
    """
    A write is to the register where the board has it, and the bank that
    shows is the number the board keeps of what is written.
    """
    assert (
        mappers.select(mapper, banks, address, value, current) ==
        (selects, bank)
    )


def run(code:str, board:Any, state:Any=None) -> Any:
    """
    Read made-up code from the fixed bank, and give the state it leaves.

    Args:
        code: its bytes in hex
        board: the cartridge's board
        state: what reaches it, or None for nothing known

    Returns:
        the state after the last instruction
    """
    reader:Any = reader_module.Reader(banked=True)
    reader.set_board(board)
    held:bytes = bytes.fromhex(code)
    ret:Any = state

    if (ret is None):
        ret = tracking.UNKNOWN

    done:int = 0

    while (done < len(held)):
        node, length = reader.decode(
            held[done:] + bytes(3),
            Address("gb", "game:0", 0x0150 + done),
            ret,
            lambda _address: None,
        )
        ret = reader.next_state(node, ret)
        done += length

    return ret


MBC1_BOARD:Any = tracking.Board(mappers.MBC1, 16)
"""
A board with MBC1 and 256 KB of ROM.
"""

MBC5_BOARD:Any = tracking.Board(mappers.MBC5, 512)
"""
A board with MBC5 and 8 MB of ROM.
"""


@pytest.mark.parametrize(("code", "board", "bank"), [
    # ld a,3; ld (0x2000),a
    ("3e03" "ea0020", MBC1_BOARD, 3),
    # ld b,4; ld a,b; ld (0x3000),a: anywhere in the register's window
    ("0604" "78" "ea0030", MBC1_BOARD, 4),
    # ld hl,0x2000; ld (hl),6
    ("210020" "3606", MBC1_BOARD, 6),
    # ld hl,0x1fff; inc hl; ld a,5; ld (hl),a
    ("21ff1f" "23" "3e05" "77", MBC1_BOARD, 5),
    # ld hl,0x2001; dec hl; ld (hl),7
    ("210120" "2b" "3607", MBC1_BOARD, 7),
    # ld c,9; dec c; ld hl,0x2000; ld (hl),c
    ("0e09" "0d" "210020" "71", MBC1_BOARD, 8),
    # xor a; ld (0x2000),a: bank 0 is 1
    ("af" "ea0020", MBC1_BOARD, 1),
    # ld de,0x2000; ld a,2; ld (de),a
    ("110020" "3e02" "12", MBC1_BOARD, 2),
    # ld a,0x23; ld (0x2000),a: more than the register keeps
    ("3e23" "ea0020", MBC1_BOARD, 3),
    # MBC5: the low byte, then the high bit
    ("3e07" "ea0020" "3e01" "ea0030", MBC5_BOARD, 0x107),
    # a value not known: ld a,(hl); ld (0x2000),a
    ("7e" "ea0020", MBC1_BOARD, None),
    # an address not known: ld a,3; ld (hl),a
    ("3e03" "77", MBC1_BOARD, "kept"),
    # not a register: RAM, and the RAM enable's address
    ("3e03" "ea00c0", MBC1_BOARD, "kept"),
    ("3e0a" "ea0000", MBC1_BOARD, "kept"),
    # a load from the address is no store
    ("3e03" "fa0020", MBC1_BOARD, "kept"),
    # no board is known: nothing is a switch
    ("3e03" "ea0020", tracking.NO_BOARD, "kept"),
    # a register written by anything else is not known afterwards
    ("3e02" "86" "ea0020", MBC1_BOARD, None),
])
def test_a_store_to_the_register_switches_the_bank(
    code:str,
    board:Any,
    bank:Any,
) -> None:
    """
    Loads of constants, copies and steps are followed to the address and
    the byte of a store, and a store to the board's register changes the
    bank that shows.
    """
    before:Any = tracking.State(9)
    after:Any = run(code, board, before)
    expected:Any = bank

    if (bank == "kept"):
        expected = 9

    assert (after.rom_bank == expected)


def test_a_call_forgets_the_registers_and_keeps_the_bank() -> None:
    """
    What a routine does to the registers is not read, so they are not
    known after a call; the bank is kept over the call, and a store of a
    byte that is not known leaves the bank not known.
    """
    called:Any = run("3e03" "cd0003", MBC1_BOARD, tracking.State(9))
    stored:Any = run("3e03" "cd0003" "ea0020", MBC1_BOARD, tracking.State(9))

    assert (called == tracking.State(9))
    assert (stored.rom_bank is None)


def test_the_registers_known_are_joined_by_what_agrees() -> None:
    """
    Where two ways meet the registers and the bank that agree are kept.
    """
    reader:Any = reader_module.Reader(banked=True)
    first:Any = tracking.State(2, (("a", 1), ("b", 2)))
    second:Any = tracking.State(2, (("a", 1), ("b", 3)))
    third:Any = tracking.State(4, (("a", 1),))

    assert (
        reader.joined_state(first, second) ==
        tracking.State(2, (("a", 1),))
    )
    assert (
        reader.joined_state(first, third) ==
        tracking.State(None, (("a", 1),))
    )


def test_an_assume_keeps_the_registers_known() -> None:
    """
    Saying the bank does not make the registers unknown.
    """
    reader:Any = reader_module.Reader(banked=True)
    node:Any = reader.assumed({"rom_bank": 3})
    after:Any = reader.next_state(node, tracking.State(None, (("a", 1),)))

    assert (after == tracking.State(3, (("a", 1),)))


def test_the_platform_learns_the_board_from_the_header() -> None:
    """
    Loading a cartridge says which mapper and how many banks it has.
    """
    platform:Any = glorp.gbc.platform.Platform()
    platform.loaded(platform_test.cartridge(), "game")

    assert (platform.instruction_set.board == tracking.Board(mappers.MBC1, 4))
