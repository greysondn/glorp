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

The routine is called with the data bank at work RAM and bytes for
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
