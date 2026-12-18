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

MASKED:int = 0x11
"""
TMW for BG1 and the sprites.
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

    lines += [
        ("lda", "imm", WINDOW_ON),
        ("sta", "long", W12SEL),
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
        ("lda", "imm", 2),
        ("sta", "long", HDMAEN),
        ("rts",),
    ]
    ret:ASTFunctionDef = emit.routine(SETUP_NAME, lines)

    return ret
