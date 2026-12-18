"""
Sending the Game Boy's picture to the SNES in the vertical blank (M7c, step
12).

A translated program changes a copy of video RAM (`vram`), and the SNES's
own video RAM may be written only in the blank. `gb_flush_tiles` is run
there: it sends each marked page of tile data to the SNES by DMA and clears
its mark.

The tiles go as they are. A Game Boy tile is 16 bytes, two bytes a row with
the two bit planes interleaved by row, and that is also a SNES 2 bit tile,
so a page of 256 bytes (16 tiles) is 128 words of the SNES's video RAM, and
is sent to the words that tile numbers 16n on would be at. The background
reads them with its character base at word 0, where the 384 tiles end at
word 0xC00.

`gb_flush_maps` sends the two maps. A Game Boy map entry is one byte, the
tile's number; a SNES entry is a word whose low byte is the number and whose
high byte has the number's two top bits (tile numbers go to 0x3FF) with
flip, palette and priority above, and priority is always set. With tile
data numbered from 0x8000 the Game Boy's number is the SNES's, and the high
byte is 0 but for the priority. With it numbered
from 0x8800 (a byte at `TILE_MODE`, 1 for that) numbers below 0x80 are tiles
0x100 and up, at 0x9000, so their high byte is 1 and numbers from 0x80 are
as they are. So the low bytes go by DMA as they are, the page of the copy
itself, to the video RAM's low bytes, and the high bytes are made in a
buffer and sent to the high bytes. The first map is at word 0x1000 and the
second at 0x1400.

`gb_flush_sprite_tiles` sends the same pages again, as sprite tiles. A
SNES sprite tile is 4 bits a pixel: the first 16 bytes are the two planes a
Game Boy tile has, in the same order, and the next 16 are two more planes,
which are sent as zeros. So a page of 16 tiles is 16 sends of 16 bytes to
every other 8 words, and as many sends of zeros. It leaves the marks, which
`gb_flush_tiles` clears, so it is run before it.

The routines are called with the data bank at work RAM and bytes for
registers, and spoils A, X and the flags.
"""

from glorp.gbc import (
    emit,
    vram,
)
from glorp.lexparse.ast import ASTFunctionDef

TILES_NAME:str = "gb_flush_tiles"
"""
The routine that sends the tile data.
"""

MAPS_NAME:str = "gb_flush_maps"
"""
The routine that sends the maps.
"""

TILE_PAGES:int = 0x18
"""
How many pages of the copy are tile data: 0x80 to 0x97.
"""

VMAIN:int = 0x002115
"""
The video RAM's step: bit 7 set steps after the high byte, as DMA of words
wants.
"""

VMADDL:int = 0x002116
"""
The video RAM's address, in words, low byte.
"""

VMADDH:int = 0x002117
"""
The video RAM's address, high byte.
"""

DMAP0:int = 0x004300
"""
Channel 0's mode: 1 writes two registers, the low byte to the first and
the high byte to the second.
"""

BBAD0:int = 0x004301
"""
The register of the SNES's that channel 0 writes to, in 0x2100 and up.
"""

A1T0L:int = 0x004302
"""
Channel 0's source address, low byte; the high byte is the next.
"""

A1B0:int = 0x004304
"""
Channel 0's source bank.
"""

DAS0L:int = 0x004305
"""
Channel 0's count, low byte; the high byte is the next.
"""

MDMAEN:int = 0x00420B
"""
Writing a bit here runs that channel's DMA.
"""

VRAM_DATA:int = 0x18
"""
The low byte of the video RAM's data registers, 0x2118 and 0x2119.
"""

MAP_PAGES:int = 8
"""
How many pages the two maps are: 0x98 to 0x9F.
"""

MAP_FIRST:int = 0x98
"""
The high byte of the first page of the first map.
"""

MAP_WORD:int = 0x10
"""
The high byte of where the first map is in the SNES's video RAM, in words.
Each page is 256 words, so the high byte goes up by one a page.
"""

TILE_MODE:int = 0x0830
"""
Where, in bank 0x7E, is the byte that says how tile numbers go: 0 from
0x8000, 1 from 0x8800. The picture's registers set it.
"""

BUFFER:int = 0x0900
"""
Where, in bank 0x7E, the 256 high bytes of a page of a map are made.
"""

SPRITE_PAGES:int = 0x10
"""
How many pages of tile data sprites can use: 0x80 to 0x8F, the 256 tiles
numbered from 0x8000, which is the only numbering sprites have.
"""

SPRITE_WORD:int = 0x40
"""
The high byte of where the sprites' tiles are in the SNES's video RAM, in
words. A SNES sprite tile is 4 bits a pixel, 32 bytes, so 256 of them are
8 K words.
"""

ZERO:int = 0x0870
"""
Where, in bank 0x7E, a byte is that the routine sets to 0 and DMA reads
over and over to fill the two planes a Game Boy tile has not got.
"""

SPRITES_NAME:str = "gb_flush_sprite_tiles"
"""
The routine that sends the sprites' tiles.
"""

FIXED_WORDS:int = 0x09
"""
Channel 0's mode for writing two registers from one byte that stays.
"""

BACKGROUND_PRIORITY:int = 0x20
"""
The bit of a map entry's high byte that makes the tile high priority, so
that a sprite that is behind the background is behind it and in front of
nothing else.
"""

POINTER:int = 0x20
"""
Where, in the direct page, the routine keeps a pointer to a page of a map.
Games' own zero page is in bank 0x7E, not here, so these bytes are free.
"""

VMAIN_LOW:int = 0x00
"""
The video RAM step after a low byte, for DMA to the low bytes.
"""

WORK_BANK:int = 0x7E
"""
The bank the copy of video RAM is in.
"""


def tiles_function() -> ASTFunctionDef:
    """
    Make the routine that sends the marked pages of tile data.

    Returns:
        the function
    """
    ret:ASTFunctionDef = emit.routine(TILES_NAME, [
        ("lda", "imm", 0x80),
        ("sta", "long", VMAIN),
        ("lda", "imm", 0x01),
        ("sta", "long", DMAP0),
        ("lda", "imm", VRAM_DATA),
        ("sta", "long", BBAD0),
        ("lda", "imm", WORK_BANK),
        ("sta", "long", A1B0),
        ("ldx", "imm", 0),
        ("label", "page"),
        ("lda", "abs_x", vram.DIRTY),
        ("beq", "br", "next"),
        ("lda", "imm", 0),
        ("sta", "abs_x", vram.DIRTY),
        ("txa",),
        ("lsr", "a"),
        ("sta", "long", VMADDH),
        ("lda", "imm", 0),
        ("ror", "a"),
        ("sta", "long", VMADDL),
        ("lda", "imm", 0),
        ("sta", "long", A1T0L),
        ("sta", "long", DAS0L),
        ("txa",),
        ("clc",),
        ("adc", "imm", vram.FIRST_PAGE),
        ("sta", "long", A1T0L + 1),
        ("lda", "imm", 1),
        ("sta", "long", DAS0L + 1),
        ("sta", "long", MDMAEN),
        ("label", "next"),
        ("inx",),
        ("cpx", "imm", TILE_PAGES),
        ("bne", "br", "page"),
        ("rts",),
    ])

    return ret


def _dma(
    step:int,
    register:int,
    high:list[emit.Step],
    count:int=0x100,
) -> list[emit.Step]:
    """
    Say how to send a page to the video RAM's low or high bytes, from
    where the lines for the source's high byte put it in A, to the word
    with X as its page.

    Args:
        step: what VMAIN is
        register: 0x18 for the low bytes, 0x19 for the high bytes
        high: lines that leave the source's high byte in A
        count: how many bytes

    Returns:
        the lines
    """
    ret:list[emit.Step] = [
        ("lda", "imm", step),
        ("sta", "long", VMAIN),
        ("txa",),
        ("clc",),
        ("adc", "imm", MAP_WORD),
        ("sta", "long", VMADDH),
        ("lda", "imm", 0),
        ("sta", "long", VMADDL),
        ("sta", "long", DMAP0),
        ("lda", "imm", register),
        ("sta", "long", BBAD0),
        ("lda", "imm", WORK_BANK),
        ("sta", "long", A1B0),
        ("lda", "imm", 0),
        ("sta", "long", A1T0L),
        *high,
        ("sta", "long", A1T0L + 1),
        ("lda", "imm", count & 0xFF),
        ("sta", "long", DAS0L),
        ("lda", "imm", count >> 8),
        ("sta", "long", DAS0L + 1),
        ("lda", "imm", 1),
        ("sta", "long", MDMAEN),
    ]

    return ret


def maps_function() -> ASTFunctionDef:
    """
    Make the routine that sends the marked pages of the two maps.

    Returns:
        the function
    """
    first:int = TILE_PAGES
    ret:ASTFunctionDef = emit.routine(MAPS_NAME, [
        ("ldx", "imm", 0),
        ("label", "page"),
        ("lda", "abs_x", vram.DIRTY + first),
        ("bne", "br", "work"),
        ("label", "next"),
        ("inx",),
        ("cpx", "imm", MAP_PAGES),
        ("bne", "br", "page"),
        ("rts",),
        ("label", "work"),
        ("lda", "imm", 0),
        ("sta", "abs_x", vram.DIRTY + first),
        ("sta", "dir", POINTER),
        ("txa",),
        ("clc",),
        ("adc", "imm", MAP_FIRST),
        ("sta", "dir", POINTER + 1),
        ("ldy", "imm", 0),
        ("label", "high"),
        ("lda", "ind_y", POINTER),
        ("eor", "imm", 0x80),
        ("asl", "a"),
        ("lda", "imm", 0),
        ("rol", "a"),
        ("and", "abs", TILE_MODE),
        ("ora", "imm", BACKGROUND_PRIORITY),
        ("sta", "abs_y", BUFFER),
        ("iny",),
        ("bne", "br", "high"),
        *_dma(VMAIN_LOW, VRAM_DATA, [("lda", "dir", POINTER + 1)]),
        *_dma(0x80, VRAM_DATA + 1, [("lda", "imm", BUFFER >> 8)]),
        ("brl", "br", "next"),
    ])

    return ret


def sprite_tiles_function() -> ASTFunctionDef:
    """
    Make the routine that sends the marked pages of tiles that sprites can
    use, widened.

    Returns:
        the function
    """
    ret:ASTFunctionDef = emit.routine(SPRITES_NAME, [
        ("lda", "imm", 0),
        ("sta", "abs", ZERO),
        ("lda", "imm", 0x80),
        ("sta", "long", VMAIN),
        ("lda", "imm", VRAM_DATA),
        ("sta", "long", BBAD0),
        ("lda", "imm", WORK_BANK),
        ("sta", "long", A1B0),
        ("ldx", "imm", 0),
        ("label", "page"),
        ("lda", "abs_x", vram.DIRTY),
        ("bne", "br", "work"),
        ("label", "next"),
        ("inx",),
        ("cpx", "imm", SPRITE_PAGES),
        ("bne", "br", "page"),
        ("rts",),
        ("label", "work"),
        ("ldy", "imm", 0),
        ("label", "tile"),
        *_sprite_send(0, 1, [("tya",)]),
        *_sprite_send(8, FIXED_WORDS, [("lda", "imm", ZERO & 0xFF)]),
        ("tya",),
        ("clc",),
        ("adc", "imm", 16),
        ("tay",),
        ("bne", "br", "tile"),
        ("brl", "br", "next"),
    ])

    return ret


def _sprite_send(
    gap:int,
    mode:int,
    source:list[emit.Step],
) -> list[emit.Step]:
    """
    Say how 16 bytes are sent to a tile's words, for the tile that X is
    the page of and Y is the byte in.

    Args:
        gap: how many words on from the tile's start
        mode: channel 0's
        source: lines that leave the source's low byte in A

    Returns:
        the lines
    """
    ret:list[emit.Step] = [
        ("txa",),
        ("clc",),
        ("adc", "imm", SPRITE_WORD),
        ("sta", "long", VMADDH),
        ("tya",),
        ("clc",),
        ("adc", "imm", gap),
        ("sta", "long", VMADDL),
        ("lda", "imm", mode),
        ("sta", "long", DMAP0),
        *source,
        ("sta", "long", A1T0L),
    ]

    if (mode == 1):
        ret += [
            ("txa",),
            ("clc",),
            ("adc", "imm", vram.FIRST_PAGE),
        ]
    else:
        ret += [("lda", "imm", ZERO >> 8)]

    ret += [
        ("sta", "long", A1T0L + 1),
        ("lda", "imm", 16),
        ("sta", "long", DAS0L),
        ("lda", "imm", 0),
        ("sta", "long", DAS0L + 1),
        ("lda", "imm", 1),
        ("sta", "long", MDMAEN),
    ]

    return ret
