"""
Tests of the Game Boy's cartridge on the SNES (M7c, step 12): after
sequences of writes to ROM, the bank a read of ROM shows and the RAM a
read or write of the cartridge's RAM reaches are what a model of each board
says, from the board's documented registers.

Every address and byte is invented.
"""

import random
from typing import Any

import pytest

from ... import context
from .. import w65816_trace as trace

glorp = context.glorp
Address = glorp.address.Address
cartridge = glorp.gbc.cartridge

BASE:int = 0xC0
"""
The SNES bank the ROM file starts at.
"""

START:int = 0xC1F000
"""
Where the first routine is laid out, the rest each 0x400 on. They are above
the ROM, which is below 0xC10000 in these tests.
"""

WORK:int = 0x7E0000
"""
Where bank 0x7E is on the bus.
"""


def flat(address:int) -> int:
    """
    Give a place on the bus as itself, which keeps each bank apart.

    Args:
        address: the place

    Returns:
        the same
    """
    return address & 0xFFFFFF


class Cartridge:
    """
    A made-up cartridge on a trace, with the routines laid out.
    """

    def __init__(self, board:str) -> None:
        """
        Lay out the routines for a board.

        Args:
            board: none, mbc1, mbc3 or mbc5
        """
        target:Any = glorp.snes.platform.Platform().instruction_set
        layout:Any = glorp.layout.Layout([target])
        functions:dict[str, Any] = {
            "write_rom": cartridge.write_rom_function(board),
            "read_rom": cartridge.read_rom_function(BASE),
            "write_sram": cartridge.write_sram_function(),
            "read_sram": cartridge.read_sram_function(),
        }
        self.start:dict[str, int] = {}
        self.length:dict[str, int] = {}
        self.running:Any = trace.Trace(START, 0x1FFF, flat)
        self.running.db = 0x7E
        self.running.set_status(trace.M | trace.X)
        self.running.poke(WORK + cartridge.STATE, bytes(8))
        self.running.poke(WORK, bytes(0x100))

        for number, (name, function) in enumerate(functions.items()):
            self.start[name] = START + (number * 0x400)
            layout.add(
                function,
                Address("snes", None, self.start[name]),
                entry={"m": 1, "x": 1},
            )

        for built, name in zip(layout.build(), functions):
            self.length[name] = len(built["code"])
            self.running.poke(self.start[name], built["code"])

        self.running.poke(WORK + cartridge.ROM_BANK, bytes((1,)))
        self.running.poke(WORK + cartridge.LOW, bytes((1,)))

    def call(self, name:str, address:int, a:int=0) -> int:
        """
        Call a routine.

        Args:
            name: which
            address: the Game Boy address in the two bytes
            a: A

        Returns:
            A after it
        """
        running:Any = self.running
        running.poke(
            cartridge.ADDRESS,
            bytes((address & 0xFF, address >> 8)),
        )
        running.a = a
        running.y = 0x5A
        running.pc = self.start[name]
        end:int = self.start[name] + self.length[name]
        running.push(end - 1, 2)
        running.run(end)

        assert (running.y == 0x5A)

        return running.a & 0xFF


class Board:
    """
    A model of a board's registers, from its documentation.
    """

    def __init__(self, name:str) -> None:
        """
        Make one at power on.

        Args:
            name: none, mbc1, mbc3 or mbc5
        """
        self.name:str = name
        self.rom:int = 1
        self.ram:int = 0
        self.enabled:bool = False
        self.low:int = 1
        self.high:int = 0
        self.mode:int = 0
        self.clock:bool = False

    def write(self, address:int, value:int) -> None:
        """
        Take a write to ROM.

        Args:
            address: 0 to 0x7FFF
            value: the byte
        """
        method:Any = getattr(self, self.name, None)

        if (method is not None):
            method(address, value)

    def mbc1(self, address:int, value:int) -> None:
        """
        MBC1's four registers.

        Args:
            address: where
            value: what
        """
        if (address < 0x2000):
            self.enabled = ((value & 0x0F) == 0x0A)
        elif (address < 0x4000):
            self.low = (value & 0x1F) or 1
        elif (address < 0x6000):
            self.high = value & 3
        else:
            self.mode = value & 1

        self.rom = (self.high << 5) | self.low
        self.ram = self.high * self.mode

    def mbc3(self, address:int, value:int) -> None:
        """
        MBC3's registers.

        Args:
            address: where
            value: what
        """
        if (address < 0x2000):
            self.enabled = ((value & 0x0F) == 0x0A)
        elif (address < 0x4000):
            self.rom = (value & 0x7F) or 1
        elif (address < 0x6000):
            if (value < 4):
                self.ram, self.clock = value, False
            elif (0x08 <= value <= 0x0C):
                self.clock = True

    def mbc5(self, address:int, value:int) -> None:
        """
        MBC5's registers.

        Args:
            address: where
            value: what
        """
        if (address < 0x2000):
            self.enabled = (value == 0x0A)
        elif (address < 0x3000):
            self.rom = (self.rom & 0x100) | value
        elif (address < 0x4000):
            self.rom = (self.rom & 0xFF) | ((value & 1) << 8)
        elif (address < 0x6000):
            self.ram = value & 0x0F


def offset_of(board:Board, address:int) -> int:
    """
    Say where in the file a ROM address is, from the bank the board shows.

    Args:
        board: the model
        address: 0 to 0x7FFF

    Returns:
        the file offset, of a bank under 256
    """
    bank:int = 0

    if (address >= 0x4000):
        bank = board.rom & 0xFF

    return (bank * 0x4000) + (address & 0x3FFF)


def marker(offset:int) -> int:
    """
    Make the byte the made-up ROM holds at an offset.

    Args:
        offset: the file offset

    Returns:
        the byte
    """
    return ((offset * 7) + 3) & 0xFF


@pytest.mark.parametrize("name", ["none", "mbc1", "mbc3", "mbc5"])
@pytest.mark.parametrize("seed", range(12))
def test_a_read_of_rom_shows_the_bank_the_writes_chose(
    name:str,
    seed:int,
) -> None:
    """
    After writes at random places in 0 to 0x7FFF, a read at any address
    comes from the file offset the board's registers say: bank 0 below
    0x4000, the chosen bank above.
    """
    random_:random.Random = random.Random(seed)
    made:Cartridge = Cartridge(name)
    board:Board = Board(name)

    for _ in range(12):
        address:int = random_.randrange(0x8000)
        value:int = random_.choice([0, 1, 2, 0x0A, 0x1F, 0x20, 0x21, 0x7F,
                                    0x80, 0xFF, random_.randrange(256)])
        made.call("write_rom", address, value)
        board.write(address, value)

        assert (made.running.a & 0xFF == value)

    for _ in range(8):
        address = random_.randrange(0x8000)
        offset:int = offset_of(board, address)
        made.running.poke(0xC00000 + offset, bytes((marker(offset),)))

        assert (made.call("read_rom", address) == marker(offset))


@pytest.mark.parametrize("name", ["mbc1", "mbc3", "mbc5"])
@pytest.mark.parametrize("seed", range(12))
def test_cartridge_ram_follows_its_bank_and_switch(
    name:str,
    seed:int,
) -> None:
    """
    A write of RAM lands in the SNES bank of the board's RAM bank at 0x6000
    and up when RAM is on and is dropped when off; a read is 0xFF with RAM
    off, 0 for the clock, else what was written.
    """
    random_:random.Random = random.Random(seed)
    made:Cartridge = Cartridge(name)
    board:Board = Board(name)
    ram:dict[int, int] = {}

    for _ in range(40):
        if (random_.random() < 0.4):
            address:int = random_.choice([0x0000, 0x4000, 0x6000])
            value:int = random_.choice([0x0A, 0x00, 1, 2, 3, 0x08, 0x0C, 0x0D])
            made.call("write_rom", address + random_.randrange(0x1000), value)
            board.write(address, value)
            continue

        place:int = 0xA000 + random_.randrange(0x2000)
        spot:int = ((0x20 + board.ram) << 16) | 0x6000 | (place & 0x1FFF)
        value = random_.randrange(256)

        if (spot not in ram):
            ram[spot] = 0
            made.running.poke(spot, bytes((0,)))

        made.call("write_sram", place, value)

        if (board.enabled and (not board.clock)):
            ram[spot] = value

        held:int = ram[spot]
        expected:int = 0xFF

        if (board.enabled):
            expected = held

            if (board.clock):
                expected = 0

        assert (made.call("read_sram", place) == expected)
        assert (made.running.peek(spot, 1) == held)


def test_a_board_with_no_routine_is_refused() -> None:
    """
    MBC2 has registers of its own that are not made.
    """
    with pytest.raises(ValueError, match="mbc2"):
        cartridge.write_rom_function("mbc2")
