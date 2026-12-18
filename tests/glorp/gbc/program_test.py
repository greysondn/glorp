"""
Tests of a whole made-up Game Boy program (M7c, step 13): its code is
decoded and translated, laid out with every routine of the machine, booted
on the 65816 trace, and run through frames of the vertical blank, and what
the SNES is left with is what the program drew.

The program and every byte are invented.
"""

from typing import Any

from ... import context
from . import console

glorp = context.glorp

PROGRAM:bytes = bytes.fromhex(
    "3ee4" "e047"        # 0150 ld a,$e4; ldh ($47),a      the palette
    "3ef3" "e012"        # 0154 ld a,$f3; ldh ($12),a      a sound register
    "210080"             # 0158 ld hl,$8000                a tile's first row
    "3eaa" "22"          # 015B ld a,$aa; ld (hl+),a
    "3e55" "77"          # 015E ld a,$55; ld (hl),a
    "3e93" "e040"        # 0161 ld a,$93; ldh ($40),a      pictures on
    "2100fe"             # 0165 ld hl,$fe00                a sprite
    "3e40" "22"          # 0168 ld a,$40; ld (hl+),a       y
    "3e30" "22"          # 016B ld a,$30; ld (hl+),a       x
    "af" "22" "77"       # 016E xor a; ld (hl+),a; ld (hl),a
    "3e20" "e000"        # 0171 ld a,$20; ldh ($00),a      read directions
    "f000"               # 0175 ldh a,($00)
    "eac1c1"             # 0177 ld ($c1c1),a
    "18f9"               # 017A jr 0175
)
"""
The program: sets up the picture, a tile, a sprite and a sound register,
then reads the directions over and over.
"""

PAD:int = 0xC1C1
"""
Where the program keeps what it read of the pad.
"""


def boot() -> Any:
    """
    Make the console and boot it to the program's first instruction.

    Returns:
        the console
    """
    rom:bytearray = bytearray(0x8000)
    rom[0x0150:0x0150 + len(PROGRAM)] = PROGRAM
    ret:Any = console.Console(PROGRAM, bytes(rom))
    ret.boot()

    return ret


def test_the_tile_is_drawn_as_the_snes_has_it() -> None:
    """
    The tile's first row is in the SNES's video RAM, as a background's tile
    (2 bits a pixel) and as a sprite's (4 bits, the other planes clear).
    """
    running:Any = boot()
    running.frame(400)

    assert (running.snes.vram[0x0000] == 0x55AA)
    assert (running.snes.vram[0x4000] == 0x55AA)
    assert (running.snes.vram.get(0x4008, 0) == 0)


def test_the_palette_goes_from_light_to_dark() -> None:
    """
    The palette written is four greys, the lightest first, as the SNES's
    colours.
    """
    running:Any = boot()
    running.frame(400)
    colours:list[int] = [
        running.snes.cgram[number * 2] |
        (running.snes.cgram[(number * 2) + 1] << 8)
        for number in range(4)
    ]

    assert (colours[0] > colours[1] > colours[2] > colours[3])
    assert (colours[3] == 0)


def test_the_picture_registers_are_set() -> None:
    """
    The screen is on, the first map is background 1's, and the sprites and
    background 1 are shown.
    """
    running:Any = boot()
    running.frame(400)
    registers:dict[int, int] = running.snes.registers

    assert (registers[0x2100] == 0x0F)
    assert (registers[0x2107] == 0x10)
    assert (registers[0x212C] == 0x11)


def test_the_sprite_arrives_one_frame_after_it_is_made() -> None:
    """
    The first frame's table is the hidden one; the second has the sprite
    where the Game Boy put it: its x plus 40 and its y plus 24 (the border),
    its tile, and the front priority.
    """
    running:Any = boot()
    running.frame(400)

    assert ([running.snes.oam[0], running.snes.oam[1]] != [0x58, 0x58])
    running.frame(400)

    first:list[int] = [running.snes.oam[number] for number in range(4)]

    assert (first == [0x30 + 40, 0x40 + 24, 0, 0x30])
    assert (len(running.snes.oam) == 544)


def test_the_sound_write_is_queued() -> None:
    """
    The program's write of a sound register is in the ring, and kept.
    """
    running:Any = boot()
    running.frame(400)
    sound:Any = glorp.gbc.sound

    assert (running.peek(sound.WRITE) == 1)
    assert (running.peek(sound.REGISTERS) == 0x12)
    assert (running.peek(sound.VALUES) == 0xF3)
    assert (running.peek(0xFF12) == 0xF3)


def test_the_pad_reads_what_the_snes_has() -> None:
    """
    With nothing pressed the directions read 1; with right then up pressed
    they read with that bit clear, the select bits as written.
    """
    running:Any = boot()
    running.frame(400)

    assert (running.peek(PAD) == 0xEF)

    running.running.poke(console.JOY1H, bytes((0x01,)))
    running.frame(400)

    assert (running.peek(PAD) == 0xEE)

    running.running.poke(console.JOY1H, bytes((0x08,)))
    running.frame(400)

    assert (running.peek(PAD) == 0xEB)


def test_an_idle_frame_sends_only_the_sprites_table() -> None:
    """
    Once everything is sent, a frame that changes nothing makes one DMA, of
    the sprites' table.
    """
    running:Any = boot()
    running.frame(400)
    running.frame(400)
    before:int = running.snes.dma_count
    running.frame(400)

    assert (running.snes.dma_count == before + 1)


def test_the_blank_only_holds_what_the_snes_needs_it_for() -> None:
    """
    In an idle frame the registers and DMAs come first and take under 1,600
    instructions (about what the 37 lines of the blank hold, at some 30
    master cycles an instruction); the rest is the next frame's tables.
    """
    running:Any = boot()
    running.frame(400)
    running.frame(400)
    profile:dict[str, int] = running.nmi_profile[-1]
    blank:int = sum(
        profile.get(name, 0)
        for name in glorp.gbc.boot.FRAME_ORDER[:5]
    )

    assert (blank < 1600)
    assert (profile["gb_build_sprites"] > 1000)


def test_the_frame_is_counted_and_the_program_goes_on() -> None:
    """
    Each vertical blank adds to the count, and between them the program
    keeps reading.
    """
    running:Any = boot()
    running.frame(400)
    running.frame(400)

    assert (running.peek(glorp.gbc.boot.FRAME) == 2)
    assert (running.nmi_steps[1] < running.nmi_steps[0])
