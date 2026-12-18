"""
The Game Boy's picture registers on the SNES (M7c, step 12).

A program writes LCDC, SCY, SCX, BGP, OBP0, OBP1, WY and WX whenever it
likes, and reads them back. The routines named for them (`gb_write_scy`,
`gb_read_scy`, ...) keep the byte in work RAM and give it back. The SNES
is told in the vertical blank, by `gb_apply_picture`, once a frame: a
program that changes a register part way down the screen, for an effect, is
seen at the next frame's start (the one frame's value is the last one
written).

| Game Boy | On the SNES |
|---|---|
| LCDC bit 7, the screen on | the screen blanked or not, in INIDISP |
| LCDC bit 0, the background | BG1 on the main screen |
| LCDC bit 1, the sprites | the objects on the main screen |
| LCDC bit 3, the background's map | BG1's map, at word 0x1000 or 0x1400 |
| LCDC bit 5, 6; WX, WY | the window: BG2, its map, scrolled to its corner |
| LCDC bit 4, tile numbering | `flush.TILE_MODE`; maps sent again |
| SCX, SCY | BG1's scroll, less 48 and 40, which centres 160 by 144 |
| BGP | the first four colours, a grey for each shade |
| OBP0, OBP1 | the sprites' palettes 0 and 1, the same greys |
| LCDC bit 2 | `sprites`, which makes the table of that size |

The picture is 160 by 144 pixels in the middle of the SNES's 256 by 224,
unscaled. The Game Boy's shades are four greys of the SNES's 15 bit colour,
white and 20, 10 and 0 thirtieths of it down.

Written for glorp: what the Game Boy's registers do is from its documents,
and what the SNES's do is from its own; nothing here is from a game.
"""

from glorp.gbc import (
    emit,
    flush,
    vram,
)
from glorp.lexparse.ast import ASTFunctionDef

STATE:int = 0x0860
"""
Where, in bank 0x7E, the registers are kept, in the order of REGISTERS,
followed by three bytes of the routine's own.
"""

REGISTERS:tuple[str, ...] = (
    "lcdc", "scy", "scx", "bgp", "wy", "wx", "obp0", "obp1",
)
"""
The registers kept, in lowercase, by the number of their byte from STATE.
"""

TEMPORARY:int = STATE + len(REGISTERS)
"""
The routine's own three bytes, from here.
"""

APPLY_NAME:str = "gb_apply_picture"
"""
The routine that tells the SNES.
"""

LCDC_ON:int = 0x80
"""
LCDC's bit for the screen on.
"""

LCDC_BACKGROUND:int = 0x01
"""
LCDC's bit for the background.
"""

LCDC_SPRITES:int = 0x02
"""
LCDC's bit for the sprites.
"""

LCDC_MAP:int = 0x08
"""
LCDC's bit for the background's second map.
"""

LCDC_TILES:int = 0x10
"""
LCDC's bit for tiles numbered from 0x8000.
"""

LCDC_WINDOW:int = 0x20
"""
LCDC's bit for the window.
"""

LCDC_WINDOW_MAP:int = 0x40
"""
LCDC's bit for the window's second map.
"""

LEFT:int = 48
"""
How many pixels the picture is from the SNES screen's left edge.
"""

TOP:int = 40
"""
How many pixels the picture is from the top.
"""

INIDISP:int = 0x002100
"""
The SNES's screen: bit 7 blanks it, and the low four bits are the
brightness.
"""

BG1SC:int = 0x002107
"""
Where BG1's map is, in 1 K word steps from bit 2.
"""

BG2SC:int = 0x002108
"""
Where BG2's map is, which is the window's.
"""

BG2HOFS:int = 0x00210F
"""
BG2's horizontal scroll, written twice.
"""

BG2VOFS:int = 0x002110
"""
BG2's vertical scroll, written twice.
"""

BG1HOFS:int = 0x00210D
"""
BG1's horizontal scroll, written twice, the low byte and then the top.
"""

BG1VOFS:int = 0x00210E
"""
BG1's vertical scroll, written twice.
"""

CGADD:int = 0x002121
"""
The colour to write, from 0.
"""

CGDATA:int = 0x002122
"""
A colour's low byte and then its high, written twice.
"""

TM:int = 0x00212C
"""
The layers on the main screen: bit 0 BG1, bit 4 objects.
"""

FIRST_MAP:int = 0x10
"""
BG1SC with its first map, at word 0x1000.
"""

SECOND_MAP:int = 0x14
"""
BG1SC with its second, at word 0x1400.
"""

BLANKED:int = 0x80
"""
INIDISP with the screen blanked.
"""

BRIGHT:int = 0x0F
"""
INIDISP with the screen on and full.
"""

GREY_STEP:int = 10
"""
How much of the 30 steps of a colour's channel each shade is down by.
"""

OBJECT_COLOURS:int = 128
"""
The first of the colours the sprites' palettes are, 16 to a palette.
"""

OBSEL:int = 0x002101
"""
The sprites' size and where their tiles are.
"""

SPRITE_BASE:int = 0x02
"""
OBSEL for sprites of 8 by 8 and 16 by 16 and tiles at word 0x4000, of which
only the first are used.
"""


def where(name:str) -> int:
    """
    Say where a register is kept.

    Args:
        name: its name in lowercase

    Returns:
        its address in bank 0x7E
    """
    ret:int = STATE + REGISTERS.index(name)

    return ret


def read_function(name:str) -> ASTFunctionDef:
    """
    Make the routine for a read of a register.

    Args:
        name: the register's, in lowercase

    Returns:
        the function
    """
    ret:ASTFunctionDef = emit.routine(f"gb_read_{name}", [
        ("lda", "abs", where(name)),
        ("rts",),
    ])

    return ret


def write_function(name:str) -> ASTFunctionDef:
    """
    Make the routine for a write of a register: A is kept, stored, and
    for LCDC the tile numbering is looked at.

    Args:
        name: the register's, in lowercase

    Returns:
        the function
    """
    lines:list[emit.Step] = [
        ("sta", "abs", where(name)),
        ("rts",),
    ]

    if (name == "lcdc"):
        lines = [
            ("sta", "abs", where(name)),
            ("pha",),
            ("and", "imm", LCDC_TILES),
            ("eor", "imm", LCDC_TILES),
            ("lsr", "a"),
            ("lsr", "a"),
            ("lsr", "a"),
            ("lsr", "a"),
            ("cmp", "abs", flush.TILE_MODE),
            ("beq", "br", "same"),
            ("sta", "abs", flush.TILE_MODE),
            ("lda", "imm", 1),
            ("ldx", "imm", flush.MAP_PAGES - 1),
            ("label", "again"),
            ("sta", "abs_x", vram.DIRTY + flush.TILE_PAGES),
            ("dex",),
            ("bpl", "br", "again"),
            ("label", "same"),
            ("pla",),
            ("rts",),
        ]

    ret:ASTFunctionDef = emit.routine(f"gb_write_{name}", lines)

    return ret


def _scroll(register:int, source:str, away:int) -> list[emit.Step]:
    """
    Say how a scroll register is set: the Game Boy's less how far the
    picture is in, in ten bits.

    Args:
        register: the SNES's, which is written twice
        source: the Game Boy's, SCX or SCY
        away: the pixels the picture is in

    Returns:
        the lines
    """
    ret:list[emit.Step] = [
        ("lda", "abs", where(source)),
        ("sec",),
        ("sbc", "imm", away),
        ("sta", "long", register),
        ("lda", "imm", 0),
        ("sbc", "imm", 0),
        ("and", "imm", 3),
        ("sta", "long", register),
    ]

    return ret


def _screen() -> list[emit.Step]:
    """
    Say how LCDC becomes the SNES's screen, map and layers.

    Returns:
        the lines
    """
    lcdc:int = where("lcdc")
    ret:list[emit.Step] = [
        ("lda", "abs", lcdc),
        ("and", "imm", LCDC_MAP),
        ("lsr", "a"),
        ("ora", "imm", FIRST_MAP),
        ("sta", "long", BG1SC),
        ("lda", "abs", lcdc),
        ("and", "imm", LCDC_BACKGROUND),
        ("sta", "abs", TEMPORARY),
        ("lda", "abs", lcdc),
        ("and", "imm", LCDC_SPRITES),
        ("asl", "a"),
        ("asl", "a"),
        ("asl", "a"),
        ("ora", "abs", TEMPORARY),
        ("sta", "abs", TEMPORARY),
        ("lda", "abs", lcdc),
        ("and", "imm", LCDC_WINDOW),
        ("lsr", "a"),
        ("lsr", "a"),
        ("lsr", "a"),
        ("lsr", "a"),
        ("ora", "abs", TEMPORARY),
        ("sta", "long", TM),
        ("lda", "abs", lcdc),
        ("and", "imm", LCDC_ON),
        ("beq", "br", "blank"),
        ("lda", "imm", BRIGHT),
        ("bra", "br", "show"),
        ("label", "blank"),
        ("lda", "imm", BLANKED),
        ("label", "show"),
        ("sta", "long", INIDISP),
    ]

    return ret


def _window_scroll(register:int, source:str, away:int) -> list[emit.Step]:
    """
    Say how a scroll register of the window's layer is set: minus where
    the window's corner is, in ten bits, as the layer's map starts there.

    Args:
        register: the SNES's, written twice
        source: the Game Boy's register, WX or WY
        away: the pixels from the corner's number to the screen: for WX
              the picture's 48 less 7, for WY its 40

    Returns:
        the lines
    """
    part:int = TEMPORARY + 1
    ret:list[emit.Step] = [
        ("lda", "abs", where(source)),
        ("clc",),
        ("adc", "imm", away),
        ("sta", "abs", TEMPORARY),
        ("lda", "imm", 0),
        ("rol", "a"),
        ("sta", "abs", part),
        ("lda", "imm", 0),
        ("sec",),
        ("sbc", "abs", TEMPORARY),
        ("sta", "long", register),
        ("lda", "imm", 0),
        ("sbc", "abs", part),
        ("and", "imm", 3),
        ("sta", "long", register),
    ]

    return ret


def _window_layer() -> list[emit.Step]:
    """
    Say how the window's map is chosen and the layer scrolled to put the
    map's corner at the window's.

    Returns:
        the lines
    """
    ret:list[emit.Step] = [
        ("lda", "abs", where("lcdc")),
        ("and", "imm", LCDC_WINDOW_MAP),
        ("lsr", "a"),
        ("lsr", "a"),
        ("lsr", "a"),
        ("lsr", "a"),
        ("ora", "imm", FIRST_MAP),
        ("sta", "long", BG2SC),
        *_window_scroll(BG2HOFS, "wx", LEFT - 7),
        *_window_scroll(BG2VOFS, "wy", TOP),
    ]

    return ret


def _palette(source:str, first:int) -> list[emit.Step]:
    """
    Say how BGP becomes four colours: for each shade a grey, as a channel
    of ten times how far the shade is from black, in all three channels.

    Args:
        source: the register, BGP, OBP0 or OBP1
        first: the colour it is from

    Returns:
        the lines
    """
    shade:int = TEMPORARY
    grey:int = TEMPORARY + 1
    part:int = TEMPORARY + 2
    ret:list[emit.Step] = [
        ("lda", "abs", where(source)),
        ("sta", "abs", shade),
        ("ldx", "imm", 0),
        ("label", f"colour_{source}"),
        ("txa",),
        ("clc",),
        ("adc", "imm", first),
        ("sta", "long", CGADD),
        ("lda", "abs", shade),
        ("and", "imm", 3),
        ("eor", "imm", 3),
        ("sta", "abs", part),
        ("asl", "a"),
        ("asl", "a"),
        ("asl", "a"),
        ("clc",),
        ("adc", "abs", part),
        ("adc", "abs", part),
        ("sta", "abs", grey),
        ("asl", "a"),
        ("asl", "a"),
        ("asl", "a"),
        ("asl", "a"),
        ("asl", "a"),
        ("ora", "abs", grey),
        ("sta", "long", CGDATA),
        ("lda", "abs", grey),
        ("lsr", "a"),
        ("lsr", "a"),
        ("lsr", "a"),
        ("sta", "abs", part),
        ("lda", "abs", grey),
        ("asl", "a"),
        ("asl", "a"),
        ("ora", "abs", part),
        ("sta", "long", CGDATA),
        ("lsr", "abs", shade),
        ("lsr", "abs", shade),
        ("inx",),
        ("cpx", "imm", 4),
        ("bne", "br", f"colour_{source}"),
    ]

    return ret


def apply_function() -> ASTFunctionDef:
    """
    Make the routine that tells the SNES what the registers say, which
    spoils A, X and the flags.

    Returns:
        the function
    """
    ret:ASTFunctionDef = emit.routine(APPLY_NAME, [
        *_scroll(BG1HOFS, "scx", LEFT),
        *_scroll(BG1VOFS, "scy", TOP),
        *_screen(),
        *_window_layer(),
        *_palette("bgp", 0),
        *_palette("obp0", OBJECT_COLOURS),
        *_palette("obp1", OBJECT_COLOURS + 16),
        ("lda", "imm", SPRITE_BASE),
        ("sta", "long", OBSEL),
        ("rts",),
    ])

    return ret
