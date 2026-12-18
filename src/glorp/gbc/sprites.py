"""
The Game Boy's sprites on the SNES (M7c, step 12).

The Game Boy has 40 sprites in OAM, four bytes each at 0xFE00, in bank 0x7E
as the rest of the memory model has it. A program writes them like any
memory, and `gb_build_sprites` makes the SNES's table from them once a
frame, in a buffer, and `gb_flush_sprites` sends the buffer to the SNES's
OAM in the vertical blank.

| Game Boy byte | Meaning | SNES |
|---|---|---|
| 0 | screen Y plus 16 | Y plus 24 |
| 1 | screen X plus 8 | X plus 40, in nine bits |
| 2 | tile | tile (the 8 by 16 pair is two tiles, 0xFE and 0xFF of it) |
| 3 bit 7 | behind the background | priority 2, not 3 |
| 3 bit 6, 5 | flip Y, flip X | the same bits, moved up one |
| 3 bit 4 | OBP1, not OBP0 | palette 1, not 0 |

The SNES has no sprite of 8 by 16, so one that is is two of 8 by 8, the
second in the table's second 40: slot 40 plus the first's. Without LCDC
bit 2 that second is put below the screen. Slots 80 to 127 are always.
Behind the background works because the background's tiles are priority 1
(see `flush`), and a sprite of priority 2 is behind those but in front of
the low ones, and the background's colour 0 is clear on the SNES, as a
sprite behind it needs.

A SNES sprite's 9th bit of X and its size are in a table after the 128
entries, two bits each, four sprites to a byte, the first at the bottom.
The size is always the small one, which is 8 by 8.

A sprite on the SNES is drawn one line below its Y, and the picture's top
is at line 41, so a sprite with the Game Boy's screen Y of s has the SNES's Y
of s plus 40, which is the Game Boy's number plus 24.

The Game Boy's own sprites at Y 0 or X 0 are off the screen at the top or
left; here they are in the border, which a window hides (a later unit).
"""

from glorp.gbc import (
    emit,
    picture,
)
from glorp.lexparse.ast import ASTFunctionDef

BUILD_NAME:str = "gb_build_sprites"
"""
The routine that makes the table.
"""

FLUSH_NAME:str = "gb_flush_sprites"
"""
The routine that sends it.
"""

CLEAR_NAME:str = "gb_clear_sprites"
"""
The routine that hides every sprite, once at the start.
"""

OAM:int = 0xFE00
"""
Where the Game Boy's table is in bank 0x7E.
"""

COUNT:int = 40
"""
How many sprites the Game Boy has.
"""

BUFFER:int = 0x0A00
"""
Where, in bank 0x7E, the SNES's table is made: 128 entries of 4 bytes
and 32 bytes after them.
"""

SECOND:int = COUNT * 4
"""
How far on from a sprite's entry its second half's is.
"""

HIGH:int = BUFFER + 512
"""
Where the two bits each are.
"""

SIZE:int = 544
"""
The whole table's bytes.
"""

WORK:int = 0x0890
"""
Where, in bank 0x7E, the routine's four bytes are: the high bits so far,
a part, and the two tiles of a pair.
"""

HIDDEN:int = 0xF0
"""
A Y that is below the SNES's screen, whatever the size.
"""

DOWN:int = 24
"""
What a Game Boy Y has added to be a SNES's.
"""

IN:int = 40
"""
What a Game Boy X has added to be a SNES's.
"""

OAMADD:int = 0x002102
"""
The SNES's OAM address, from 0, two bytes.
"""

OAMDATA_LOW:int = 0x04
"""
The low byte of the OAM's data register, 0x2104.
"""

def clear_function() -> ASTFunctionDef:
    """
    Make the routine that hides every sprite and clears the two bits.

    Returns:
        the function
    """
    ret:ASTFunctionDef = emit.routine(CLEAR_NAME, [
        ("lda", "imm", 0),
        ("ldx", "imm", 0),
        ("label", "entries"),
        ("sta", "abs_x", BUFFER),
        ("sta", "abs_x", BUFFER + 256),
        ("inx",),
        ("bne", "br", "entries"),
        ("ldx", "imm", 1),
        ("lda", "imm", HIDDEN),
        ("label", "hide"),
        ("sta", "abs_x", BUFFER),
        ("sta", "abs_x", BUFFER + 256),
        ("cpx", "imm", 253),
        ("beq", "br", "high"),
        ("inx",),
        ("inx",),
        ("inx",),
        ("inx",),
        ("bra", "br", "hide"),
        ("label", "high"),
        ("lda", "imm", 0),
        ("ldx", "imm", 31),
        ("label", "bits"),
        ("sta", "abs_x", HIGH),
        ("dex",),
        ("bpl", "br", "bits"),
        ("rts",),
    ])

    return ret


def flush_function() -> ASTFunctionDef:
    """
    Make the routine that sends the table to the SNES's OAM.

    Returns:
        the function
    """
    ret:ASTFunctionDef = emit.routine(FLUSH_NAME, [
        ("lda", "imm", 0),
        ("sta", "long", OAMADD),
        ("sta", "long", OAMADD + 1),
        ("sta", "long", 0x004300),
        ("lda", "imm", OAMDATA_LOW),
        ("sta", "long", 0x004301),
        ("lda", "imm", BUFFER & 0xFF),
        ("sta", "long", 0x004302),
        ("lda", "imm", BUFFER >> 8),
        ("sta", "long", 0x004303),
        ("lda", "imm", 0x7E),
        ("sta", "long", 0x004304),
        ("lda", "imm", SIZE & 0xFF),
        ("sta", "long", 0x004305),
        ("lda", "imm", SIZE >> 8),
        ("sta", "long", 0x004306),
        ("lda", "imm", 1),
        ("sta", "long", 0x00420B),
        ("rts",),
    ])

    return ret


def _look() -> list[emit.Step]:
    """
    Say how one sprite's X, the ninth bit of it, and its attributes are
    made, with X as the number of the sprite times four.

    Returns:
        the lines
    """
    part:int = WORK + 1
    lcdc:int = picture.where("lcdc")
    ret:list[emit.Step] = [
        ("lda", "abs_x", OAM + 1),
        ("clc",),
        ("adc", "imm", IN),
        ("sta", "abs_x", BUFFER),
        ("sta", "abs_x", BUFFER + SECOND),
        ("lda", "imm", 0),
        ("rol", "a"),
        ("asl", "a"),
        ("asl", "a"),
        ("asl", "a"),
        ("asl", "a"),
        ("asl", "a"),
        ("asl", "a"),
        ("sta", "abs", part),
        ("lda", "abs", WORK),
        ("lsr", "a"),
        ("lsr", "a"),
        ("ora", "abs", part),
        ("sta", "abs", WORK),
        ("lda", "abs_x", OAM + 3),
        ("and", "imm", 0x60),
        ("asl", "a"),
        ("sta", "abs", part),
        ("lda", "abs_x", OAM + 3),
        ("bmi", "br", "behind"),
        ("lda", "imm", 0x30),
        ("bra", "br", "mixed"),
        ("label", "behind"),
        ("lda", "imm", 0x20),
        ("label", "mixed"),
        ("ora", "abs", part),
        ("sta", "abs", part),
        ("lda", "abs_x", OAM + 3),
        ("and", "imm", 0x10),
        ("lsr", "a"),
        ("lsr", "a"),
        ("lsr", "a"),
        ("ora", "abs", part),
        ("sta", "abs_x", BUFFER + 3),
        ("sta", "abs_x", BUFFER + SECOND + 3),
        ("lda", "abs_x", OAM),
        ("clc",),
        ("adc", "imm", DOWN),
        ("sta", "abs_x", BUFFER + 1),
        ("lda", "abs", lcdc),
        ("and", "imm", 0x04),
    ]

    return ret


def _tiles() -> list[emit.Step]:
    """
    Say how one sprite's tile or tiles are made, and where the second
    half goes, once LCDC's size has been looked at.

    Returns:
        the lines
    """
    ret:list[emit.Step] = [
        ("bne", "br", "tall"),
        ("lda", "abs_x", OAM + 2),
        ("sta", "abs_x", BUFFER + 2),
        ("lda", "imm", HIDDEN),
        ("sta", "abs_x", BUFFER + SECOND + 1),
        ("bra", "br", "placed"),
        ("label", "tall"),
        ("lda", "abs_x", OAM + 2),
        ("and", "imm", 0xFE),
        ("sta", "abs", WORK + 2),
        ("lda", "abs_x", OAM + 2),
        ("ora", "imm", 0x01),
        ("sta", "abs", WORK + 3),
        ("lda", "abs_x", OAM),
        ("clc",),
        ("adc", "imm", DOWN + 8),
        ("sta", "abs_x", BUFFER + SECOND + 1),
        ("lda", "abs_x", OAM + 3),
        ("and", "imm", 0x40),
        ("bne", "br", "flipped"),
        ("lda", "abs", WORK + 2),
        ("sta", "abs_x", BUFFER + 2),
        ("lda", "abs", WORK + 3),
        ("sta", "abs_x", BUFFER + SECOND + 2),
        ("bra", "br", "placed"),
        ("label", "flipped"),
        ("lda", "abs", WORK + 3),
        ("sta", "abs_x", BUFFER + 2),
        ("lda", "abs", WORK + 2),
        ("sta", "abs_x", BUFFER + SECOND + 2),
        ("label", "placed"),
    ]

    return ret


def build_function() -> ASTFunctionDef:
    """
    Make the routine that makes the SNES's table from the Game Boy's, which
    spoils A, X, Y and the flags.

    Returns:
        the function
    """
    ret:ASTFunctionDef = emit.routine(BUILD_NAME, [
        ("ldx", "imm", 0),
        ("label", "sprite"),
        *_look(),
        *_tiles(),
        ("txa",),
        ("and", "imm", 0x0C),
        ("cmp", "imm", 0x0C),
        ("bne", "br", "next"),
        ("txa",),
        ("lsr", "a"),
        ("lsr", "a"),
        ("lsr", "a"),
        ("lsr", "a"),
        ("tay",),
        ("lda", "abs", WORK),
        ("sta", "abs_y", HIGH),
        ("sta", "abs_y", HIGH + 10),
        ("label", "next"),
        ("inx",),
        ("inx",),
        ("inx",),
        ("inx",),
        ("cpx", "imm", COUNT * 4),
        ("beq", "br", "end"),
        ("brl", "br", "sprite"),
        ("label", "end"),
        ("rts",),
    ])

    return ret
