"""
Tests of the shims that draw (M7b, step 6b): PPUDATA's nametables, attributes
and palettes, and the sprites' DMA, on the trace. Each checks the SNES's VRAM,
CGRAM and OAM that the writes make against a model of the NES's own
arrangement, written here from the NES's documentation and not from the
shims.
"""

import random
from typing import Any

import pytest

from ... import context
from .. import w65816_trace
from .shims_test import (
    call,
    machine,
    registers,
    state,
)

glorp = context.glorp

Trace = w65816_trace.Trace

VMAIN:int = 0x2115
VMADDL:int = 0x2116
VMADDH:int = 0x2117
VMDATAL:int = 0x2118
VMDATAH:int = 0x2119
CGADD:int = 0x2121
CGDATA:int = 0x2122
MDMAEN:int = 0x420B
OAMADDL:int = 0x2102
OAMADDH:int = 0x2103
OAMDATA:int = 0x2104
"""
The SNES's registers the shims write.
"""

TILEMAP:int = 0x1800
"""
Where BG1's tilemap is, in words.
"""


class Snes:
    """
    The SNES's VRAM, CGRAM and OAM as a program's writes to the registers
    make them.
    """

    def __init__(self) -> None:
        """
        Start with all of it zero.
        """
        self.vram:list[int] = [0] * 0x10000
        self.cgram:list[int] = [0] * 0x200
        self.oam:list[int] = [0] * 0x220
        self.vmain:int = 0
        self.vm_address:int = 0
        self.cg_address:int = 0
        self.cg_latch:int|None = None
        self.oam_address:int = 0
        self.oam_word:int = 0
        self.dma:dict[int, int] = {}
        self.memory:Any = None

    def write(self, writes:list[tuple[Any, ...]]) -> None:
        """
        Do some writes.

        Args:
            writes: each (register, value)
        """
        for register, value in writes:
            self._write_one(register, value)

    def _dma_to_oam(self) -> None:
        """
        Do a DMA of channel 0 from memory to OAMDATA, as a program sets it:
        one register, the address and the count in the channel's registers.
        """
        assert (self.dma[0x4300] == 0)
        assert (self.dma[0x4301] == 0x04)
        source:int = (
            self.dma[0x4302] | (self.dma[0x4303] << 8) |
            (self.dma[0x4304] << 16)
        )
        count:int = self.dma[0x4305] | (self.dma[0x4306] << 8)

        for place in range(count):
            self._write_one(OAMDATA, self.memory.peek(source + place, 1))

    def _dma_to_vram(self) -> None:
        """
        Do a DMA of channel 0 from memory to VMDATAL and VMDATAH, a byte to
        each in turn (mode 1), as boot sets it.
        """
        assert (self.dma[0x4301] == 0x18)
        source:int = (
            self.dma[0x4302] | (self.dma[0x4303] << 8) |
            (self.dma[0x4304] << 16)
        )
        count:int = self.dma[0x4305] | (self.dma[0x4306] << 8)

        for place in range(count):
            register:int = VMDATAL + (place & 1)
            self._write_one(register, self.memory.peek(source + place, 1))

    def _write_one(self, register:int, value:int) -> None:
        """
        Do one write.

        Args:
            register: which
            value: what
        """
        if (0x4300 <= register < 0x4310):
            self.dma[register] = value
        elif (register == MDMAEN):
            if (value & 1):
                if (self.dma[0x4300] == 1):
                    self._dma_to_vram()
                else:
                    self._dma_to_oam()
        elif (register == VMAIN):
            self.vmain = value
        elif (register == VMADDL):
            self.vm_address = (self.vm_address & 0xFF00) | value
        elif (register == VMADDH):
            self.vm_address = (self.vm_address & 0x00FF) | (value << 8)
        elif (register == VMDATAL):
            self.vram[self.vm_address] = (
                (self.vram[self.vm_address] & 0xFF00) | value
            )

            if ((self.vmain & 0x80) == 0):
                self.vm_address += 1
        elif (register == VMDATAH):
            self.vram[self.vm_address] = (
                (self.vram[self.vm_address] & 0x00FF) | (value << 8)
            )

            if ((self.vmain & 0x80) != 0):
                self.vm_address += 1
        elif (register == CGADD):
            self.cg_address = value
            self.cg_latch = None
        elif (register == CGDATA):
            if (self.cg_latch is None):
                self.cg_latch = value
            else:
                self.cgram[self.cg_address] = self.cg_latch | (value << 8)
                self.cg_address += 1
                self.cg_latch = None
        elif (register == OAMADDL):
            self.oam_word = (self.oam_word & 0x100) | value
            self.oam_address = self.oam_word * 2
        elif (register == OAMADDH):
            self.oam_word = (self.oam_word & 0xFF) | ((value & 1) << 8)
            self.oam_address = self.oam_word * 2
        elif (register == OAMDATA):
            self.oam[self.oam_address] = value
            self.oam_address += 1


def set_address(trace:Trace, address:int) -> None:
    """
    Set the PPU's address, as a program does, through the shims.

    Args:
        trace: the processor
        address: the NES's 14 bits
    """
    trace.a = address >> 8
    call(trace, "nes_ppuaddr_sta")
    trace.a = address & 0xFF
    call(trace, "nes_ppuaddr_sta")

def put(trace:Trace, snes:Snes, value:int) -> None:
    """
    Store to PPUDATA, and let the SNES see what that wrote.

    Args:
        trace: the processor
        snes: the SNES
        value: the byte
    """
    trace.a = value
    snes.write(call(trace, "nes_ppudata_sta"))

def test_a_tile_goes_to_the_low_byte_of_its_word() -> None:
    """
    A nametable byte is a tile number, at the word of its row and column in
    BG1's tilemap, the second nametable beside the first.
    """
    trace:Trace = machine()
    snes:Snes = Snes()
    set_address(trace, 0x2123)
    put(trace, snes, 0x45)
    set_address(trace, 0x2543)
    put(trace, snes, 0x46)

    assert (snes.vram[TILEMAP + 0x123] == 0x0045)
    assert (snes.vram[TILEMAP + 0x543] == 0x0046)

@pytest.mark.parametrize(("address", "word"), [
    (0x2123, 0x123),
    (0x2923, 0x123),
    (0x3123, 0x123),
    (0x2523, 0x523),
    (0x2D23, 0x523),
    (0x3523, 0x523),
])
def test_the_nametables_mirror_as_vertical_mirroring_does(
    address:int,
    word:int,
) -> None:
    """
    The third nametable is the first and the fourth the second, and the
    addresses from 0x3000 are the same again.
    """
    trace:Trace = machine()
    snes:Snes = Snes()
    set_address(trace, address)
    put(trace, snes, 0x77)

    assert (snes.vram[TILEMAP + word] == 0x0077)

@pytest.mark.parametrize("step", (1, 32))
def test_the_address_steps_as_ppuctrl_says(step:int) -> None:
    """
    Bit 2 of PPUCTRL makes each access step by a row; the address stays in
    14 bits.
    """
    trace:Trace = machine()
    trace.poke(0x0800, bytes((0x04 if (step == 32) else 0x00,)))
    set_address(trace, 0x2000)
    snes:Snes = Snes()

    for _ in range(3):
        put(trace, snes, 0x11)

    assert (trace.peek(0x0806, 2) == 0x2000 + (3 * step))

    set_address(trace, 0x3FFF)
    put(trace, snes, 0x00)

    assert (trace.peek(0x0806, 2) < 0x4000)

def test_the_attributes_colour_each_tile_by_the_nes_arrangement() -> None:
    """
    A made-up attribute table, in both nametables, gives each tile of the
    32 by 32 the palette that the NES gives it: the byte of its four by
    four tiles, the two bits of its two by two. The tile numbers stay.
    """
    chance:random.Random = random.Random(11)
    trace:Trace = machine()
    snes:Snes = Snes()
    tables:dict[int, list[int]] = {}

    for base in (0x2000, 0x2400):
        set_address(trace, base)

        for _ in range(0x3C0):
            put(trace, snes, 0x80 | (chance.randrange(0x7F)))

        tables[base] = [chance.randrange(256) for _ in range(64)]
        set_address(trace, base + 0x3C0)

        for byte in tables[base]:
            put(trace, snes, byte)

    for screen, base in enumerate((0x2000, 0x2400)):
        for row in range(32):
            for column in range(32):
                byte:int = tables[base][((row // 4) * 8) + (column // 4)]
                square:int = (((row // 2) % 2) * 2) + ((column // 2) % 2)
                palette:int = (byte >> (2 * square)) & 3
                word:int = snes.vram[
                    TILEMAP + (screen * 0x400) + (row * 32) + column
                ]

                assert ((word >> 8) == (palette << 2))

                if (row < 30):
                    assert ((word & 0xFF) >= 0x80)

def test_a_store_to_ppudata_keeps_the_callers_registers() -> None:
    """
    The registers and the flags are as they were, for a tile, an attribute
    and a palette.
    """
    for address in (0x2005, 0x23C5, 0x3F03):
        trace:Trace = machine()
        trace.a, trace.x, trace.y = 0x11, 0x22, 0x33
        trace.p |= w65816_trace.C
        set_address(trace, address)
        before:tuple[int, ...] = registers(trace)
        call(trace, "nes_ppudata_sta")

        assert (registers(trace) == before)

NES_COLOURS:dict[int, int] = {
    0x0F: 0x0000,
    0x30: 0x77BD,
    0x16: 0x1093,
}
"""
A few colours the table says, to check it was put where it is read.
"""

def test_a_palette_entry_goes_to_cgram_as_the_nes_arranges_it() -> None:
    """
    The background's palettes are the SNES's first 16 entries, the sprites'
    are at 128 with 16 to a palette; the entries 4, 8 and 12 of the
    backgrounds' and the sprites' first are not written, and 0x3F10 and the
    like mirror the backdrop.
    """
    trace:Trace = machine()
    snes:Snes = Snes()

    for index in range(32):
        set_address(trace, 0x3F00 + index)
        put(trace, snes, 0x30 if (index % 2 == 0) else 0x16)

    for index in (0, 1, 2, 3, 5, 6, 7, 9, 10, 11, 13, 14, 15):
        assert (snes.cgram[index] != 0 or index == 0)

    assert (snes.cgram[4] == 0)
    assert (snes.cgram[8] == 0)
    assert (snes.cgram[12] == 0)

    # 0x3F10 mirrors 0x3F00, which the sprites' 0x3F11 and the like follow.
    assert (snes.cgram[0] == NES_COLOURS[0x30])

    for sprite_palette in range(4):
        for colour in range(1, 4):
            index = 16 + (sprite_palette * 4) + colour
            expected:int = NES_COLOURS[0x30 if (index % 2 == 0) else 0x16]

            assert (snes.cgram[0x80 + (sprite_palette * 16) + colour] ==
                    expected)

        assert (snes.cgram[0x80 + (sprite_palette * 16)] == 0)

def test_a_write_to_a_pattern_table_is_ignored() -> None:
    """
    The program's CHR is ROM: nothing is written to the SNES, and the
    address steps.
    """
    trace:Trace = machine()
    snes:Snes = Snes()
    set_address(trace, 0x0123)
    trace.a = 0x55
    written:list[tuple[Any, ...]] = call(trace, "nes_ppudata_sta")

    assert (written == [])
    assert (trace.peek(0x0806, 2) == 0x0124)

def nes_sprite_to_snes(entry:list[int], table:int) -> list[int]:
    """
    Say what the SNES's OAM holds for an NES sprite, from the two machines'
    documentation: X, Y, tile and attributes, the NES's palette in bits 0-1
    and the SNES's in 1-3, the NES's behind-background bit 5 and the
    SNES's priority in bits 4-5 (1 behind the background's low tiles, 2
    in front), flips alike, and the pattern table in bit 0.

    Args:
        entry: Y (the NES's), tile, attributes, X
        table: the sprites' pattern table, 0 or 1

    Returns:
        X, Y, tile, attributes
    """
    y, tile, attributes, x = entry
    priority:int = 1
    snes:int = ((attributes & 3) << 1) | table | (attributes & 0xC0)

    if ((attributes & 0x20) == 0):
        priority = 2

    snes |= priority << 4

    # The SNES draws a sprite a line above where the NES does, relative to
    # the background; below the NES's picture it is below the SNES's.
    if (y >= 0xEF):
        y = 0xF0
    else:
        y += 1

    return [x, y, tile, snes]

@pytest.mark.parametrize("page", (0, 2, 7))
@pytest.mark.parametrize("table", (0, 1))
def test_the_dma_notes_a_page_and_the_conversion_makes_the_table(
    page:int,
    table:int,
) -> None:
    """
    The DMA only notes its page of work RAM; the conversion at the end of the
    interrupt makes 64 sprites of the table that is sent to the SNES, from
    that page, and nothing the caller has changes.
    """
    chance:random.Random = random.Random(page + (10 * table))
    trace:Trace = machine()
    entries:list[list[int]] = [
        [chance.randrange(256) for _ in range(4)]
        for _ in range(64)
    ]
    block:bytes = bytes(value for entry in entries for value in entry)
    trace.poke(0x7E0000 + (page * 0x100), block)
    trace.poke(0x0800, bytes((table << 3,)))
    trace.a, trace.x, trace.y = page, 0x22, 0x33
    trace.p |= w65816_trace.C
    before:tuple[int, ...] = registers(trace)
    written:list[tuple[Any, ...]] = call(trace, "nes_oamdma_sta")

    assert (registers(trace)[1:] == before[1:])
    assert (not any(0x2100 <= address < 0x2200 for address, _ in written))

    trace.a, trace.x, trace.y = 0x44, 0x22, 0x33
    call(trace, "nes_oam_convert")

    expected:list[int] = []

    for entry in entries:
        expected.extend(nes_sprite_to_snes(entry, table))

    made:list[int] = [
        trace.peek(0x000C00 + place, 1) for place in range(0x100)
    ]

    for index, entry in enumerate(entries):
        start:int = index * 4

        if (entry[0] >= 0xEF):
            # A sprite below the picture needs only its line: the rest is
            # not looked at, so the conversion does not write it.
            assert (made[start + 1] == 0xF0)
        else:
            assert (made[start:start + 4] == expected[start:start + 4])

    assert (trace.d == 0)

def test_oamaddr_is_taken_and_does_nothing() -> None:
    """
    A store to OAMADDR writes no register and keeps what the caller has.
    """
    trace:Trace = machine()
    trace.a, trace.x, trace.y = 0x11, 0x22, 0x33
    before:tuple[int, ...] = registers(trace)

    assert (call(trace, "nes_oamaddr_sta") == [])
    assert (registers(trace) == before)

def test_boot_uploads_the_pattern_tables_as_the_snes_draws_them() -> None:
    """
    Boot clears the tilemap and sends the program's tiles, made as the SNES
    draws them, to the VRAM by DMA: 8 KB of them for the backgrounds, 2 bits
    a pixel at words 0 and 0x1000, and for the sprites, 4 bits a pixel at
    word 0x4000. It sets the sprites' base and the 239 lines, and puts the
    sprites the NES has not out of sight. The tiles are made up.
    """
    chance:random.Random = random.Random(3)
    chr_rom:bytes = bytes(chance.randrange(256) for _ in range(0x2000))
    trace:Trace = machine()
    trace.poke(0xC10000, glorp.nes.tiles.background(chr_rom))
    trace.poke(0xC12000, glorp.nes.tiles.sprites(chr_rom))
    trace.poke(0xC1FFFA, bytes.fromhex("34c2" "00c0" "78c2"))
    trace.db = 0
    trace.pc = 0x008000
    trace.s = 0x1F0
    trace.run(0x01C000, most=400000)

    snes:Snes = Snes()
    snes.memory = trace
    snes.vram[0x1800:0x2000] = [0xFFFF] * 0x800
    registers_written:dict[int, int] = {}

    for kind, address, size, value in trace.seen:
        if (
            (kind == "write") and
            ((0x2100 <= address < 0x2200) or (0x4300 <= address < 0x4310) or
             (address == MDMAEN))
        ):
            for place in range(size):
                snes.write([(address + place, (value >> (8 * place)) & 0xFF)])
                registers_written[address + place] = (
                    (value >> (8 * place)) & 0xFF
                )

    assert (trace.s == 0x1FF)
    assert (trace.db == 0x01)
    assert (trace.emulation)
    assert (registers_written[0x2101] == 0x02)
    assert (registers_written[0x2133] == 0x04)
    assert (snes.vram[0x1800:0x2000] == [0] * 0x800)

    # The 64 sprites the NES has not are below the picture, and the high
    # table is zero; the first 64 are left to the conversion.
    assert (snes.oam[0x100:0x200] == [0, 0xF0, 0, 0] * 0x40)
    assert (snes.oam[0x200:0x220] == [0] * 0x20)

    for table in range(2):
        for tile in range(256):
            for row in range(8):
                base:int = (table * 0x1000) + (tile * 16)
                word:int = chr_rom[base + row] | (chr_rom[base + 8 + row] << 8)

                assert (snes.vram[(table * 0x1000) + (tile * 8) + row] ==
                        word)
                assert (snes.vram[
                    0x4000 + (((table * 256) + tile) * 16) + row
                ] == word)
                assert (snes.vram[
                    0x4000 + (((table * 256) + tile) * 16) + 8 + row
                ] == 0)
