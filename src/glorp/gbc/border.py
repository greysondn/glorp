"""
Hiding what is outside the Game Boy's picture on the SNES (M7c, step 12).

The picture is 160 by 144 in the middle of the SNES's 256 by 224: from x 48
to 207, and from line 41 to line 184. The layers that draw it wrap round (a
Game Boy map is 256 by 256, as the SNES's is) and sprites at the Game Boy's
edge, which are off its screen, are not off the SNES's. So the border is
hidden by window 1 over the background and the sprites, with the window
inverted so that what is outside it is what is masked:

- across, window 1 is from x 48 to 207;
- down, HDMA changes where window 1 is, line by line, with a table of three
  entries: above the picture the window is empty (the left edge beyond the
  right), where the picture is it is 48 to 207, below it is empty again.
  Empty and inverted is everything masked.

`gb_setup_border` makes the table and sets the registers, once at the start.
The table is made in work RAM, as DMA takes it from a bank, and the routine is
called with the data bank at work RAM, with bytes for registers.

The SNES draws no line 0, and HDMA takes the first entry's values for
line 0, so the table's counts are lines from 0: 41 lines above, 144, and the
rest to line 224.
"""

from glorp.gbc import (
    emit,
    flush,
    picture,
)
from glorp.lexparse.ast import ASTFunctionDef

SETUP_NAME:str = "gb_setup_border"
"""
The routine that sets the window and its HDMA.
"""

TABLE:int = 0x0C40
"""
Where, in bank 0x7E, the HDMA table is made.
"""

LEFT:int = 48
"""
Where the picture starts across.
"""

RIGHT:int = 207
"""
Where it ends across, the last pixel.
"""

ABOVE:int = 41
"""
How many lines are above the picture.
"""

HEIGHT:int = 144
"""
How many lines the picture is.
"""

LINES:int = 224
"""
How many lines the SNES draws.
"""

W12SEL:int = 0x002123
"""
The windows of BG1 and BG2: for BG1 bit 0 inverts window 1 and bit 1
turns it on.
"""

WOBJSEL:int = 0x002125
"""
The windows of the sprites, in the same bits.
"""

WH0:int = 0x002126
"""
Where window 1 starts, and WH1 after it is where it ends.
"""

TMW:int = 0x00212E
"""
The layers the windows mask on the main screen: bit 0 BG1, bit 4 sprites.
"""

HDMAEN:int = 0x00420C
"""
Writing a bit here turns that channel's HDMA on.
"""

DMAP1:int = 0x004310
"""
Channel 1's mode; 1 writes two registers, one byte for each.
"""

BBAD1:int = 0x004311
"""
The register channel 1 writes to, which is WH0.
"""

A1T1L:int = 0x004312
"""
Channel 1's table, low byte then high, then bank.
"""

WINDOW_ON:int = 0x03
"""
A layer's bits for window 1: inverted and on.
"""

BACKGROUND_WINDOWS:int = 0xFB
"""
W12SEL for the two backgrounds. BG1: window 1 inverted and on, so it is
masked outside the picture, and window 2 on and not inverted, so it is
masked inside the Game Boy's window. BG2: both inverted and on, so it is
masked outside the picture and outside the window. With WBGLOG at 0 a layer
is masked where either window says.
"""

MASKED:int = 0x13
"""
TMW for BG1, BG2 and the sprites.
"""

LEFT_TABLE:int = 0x0D00
"""
Where, in bank 0x7E, the HDMA table of window 2's left edge is.
"""

RIGHT_TABLE:int = 0x0E00
"""
Where the table of its right edge is.
"""

HALF:int = 112
"""
How many lines each of a table's two entries is; with the top bit of the
count set an entry gives its next byte for each line.
"""

WORK:int = 0x08A0
"""
Where, in bank 0x7E, the routine keeps the line the window starts at and
its left edge.
"""

WH2:int = 0x002128
"""
Where window 2 starts and, after, where it ends.
"""

DMAP2:int = 0x004320
"""
Channel 2's mode, destination and table; channel 3 is 16 on.
"""

BUILD_NAME:str = "gb_build_window"
"""
The routine that makes the tables of window 2 from WY and WX.
"""

REPEAT:int = 0x80
"""
The count's bit for a byte of data a line.
"""

EMPTY:tuple[int, int] = (255, 0)
"""
The left and right edges of a window that covers nothing.
"""


def table() -> list[int]:
    """
    Make the HDMA table.

    Returns:
        its bytes: a count and the window's two edges for each part, then
        0 to end it
    """
    ret:list[int] = [ABOVE, 255, 0]
    left:int = HEIGHT

    while (left > 127):
        ret += [127, LEFT, RIGHT]
        left -= 127

    ret += [left, LEFT, RIGHT]
    ret += [LINES - ABOVE - HEIGHT, 255, 0]
    ret.append(0)

    return ret


def setup_function() -> ASTFunctionDef:
    """
    Make the routine that makes the table and sets the window and HDMA,
    which spoils A and the flags.

    Returns:
        the function
    """
    lines:list[emit.Step] = []

    for number, held in enumerate(table()):
        lines += [
            ("lda", "imm", held),
            ("sta", "abs", TABLE + number),
        ]

    lines += _channels()

    lines += [
        ("lda", "imm", BACKGROUND_WINDOWS),
        ("sta", "long", W12SEL),
        ("lda", "imm", WINDOW_ON),
        ("sta", "long", WOBJSEL),
        ("lda", "imm", MASKED),
        ("sta", "long", TMW),
        ("lda", "imm", 1),
        ("sta", "long", DMAP1),
        ("lda", "imm", WH0 & 0xFF),
        ("sta", "long", BBAD1),
        ("lda", "imm", TABLE & 0xFF),
        ("sta", "long", A1T1L),
        ("lda", "imm", TABLE >> 8),
        ("sta", "long", A1T1L + 1),
        ("lda", "imm", flush.WORK_BANK),
        ("sta", "long", A1T1L + 2),
        ("lda", "imm", 0x0E),
        ("sta", "long", HDMAEN),
        ("rts",),
    ]
    ret:ASTFunctionDef = emit.routine(SETUP_NAME, lines)

    return ret


def _channels() -> list[emit.Step]:
    """
    Say how the two tables of window 2 are given their counts and ends,
    and channels 2 and 3 their registers: each table is two entries of
    HALF lines and a 0.

    Returns:
        the lines
    """
    ret:list[emit.Step] = []

    for number, base in enumerate((LEFT_TABLE, RIGHT_TABLE)):
        channel:int = DMAP2 + (number * 16)
        ret += [
            ("lda", "imm", REPEAT | HALF),
            ("sta", "abs", base),
            ("sta", "abs", base + HALF + 1),
            ("lda", "imm", 0),
            ("sta", "abs", base + (HALF * 2) + 2),
            ("sta", "long", channel),
            ("lda", "imm", (WH2 & 0xFF) + number),
            ("sta", "long", channel + 1),
            ("lda", "imm", base & 0xFF),
            ("sta", "long", channel + 2),
            ("lda", "imm", base >> 8),
            ("sta", "long", channel + 3),
            ("lda", "imm", flush.WORK_BANK),
            ("sta", "long", channel + 4),
        ]

    return ret


def _edges(first:int, last:int, base:int) -> list[emit.Step]:
    """
    Say how the lines from first up to last get their edges: a line from
    the one the window starts at has the window's left and 255, and a line
    above it has none.

    Args:
        first: the first line
        last: the line after the last
        base: how far into the table a line's byte is, the count of the
              entries' headers before it

    Returns:
        the lines
    """
    name:str = f"line_{first}"
    ret:list[emit.Step] = [
        ("ldx", "imm", first),
        ("label", name),
        ("cpx", "abs", WORK),
        ("bcc", "br", f"empty_{first}"),
        ("lda", "abs", WORK + 1),
        ("sta", "abs_x", LEFT_TABLE + base),
        ("lda", "imm", 255),
        ("sta", "abs_x", RIGHT_TABLE + base),
        ("bra", "br", f"next_{first}"),
        ("label", f"empty_{first}"),
        ("lda", "imm", EMPTY[0]),
        ("sta", "abs_x", LEFT_TABLE + base),
        ("lda", "imm", EMPTY[1]),
        ("sta", "abs_x", RIGHT_TABLE + base),
        ("label", f"next_{first}"),
        ("inx",),
        ("cpx", "imm", last),
        ("bne", "br", name),
    ]

    return ret


def build_function() -> ASTFunctionDef:
    """
    Make the routine that makes the two tables of window 2: from the line
    that WY puts the Game Boy's window at, across from where WX does, and
    nowhere where LCDC has the window off. It spoils A, X and the flags.

    Returns:
        the function
    """
    ret:ASTFunctionDef = emit.routine(BUILD_NAME, [
        ("lda", "imm", 255),
        ("sta", "abs", WORK),
        ("lda", "abs", picture.where("lcdc")),
        ("and", "imm", picture.LCDC_WINDOW),
        ("beq", "br", "edge"),
        ("lda", "abs", picture.where("wy")),
        ("clc",),
        ("adc", "imm", ABOVE),
        ("bcs", "br", "edge"),
        ("sta", "abs", WORK),
        ("label", "edge"),
        ("lda", "abs", picture.where("wx")),
        ("clc",),
        ("adc", "imm", picture.LEFT - 7),
        ("bcc", "br", "kept"),
        ("lda", "imm", 255),
        ("label", "kept"),
        ("sta", "abs", WORK + 1),
        *_edges(0, HALF, 1),
        *_edges(HALF, HALF * 2, 2),
        ("rts",),
    ])

    return ret
