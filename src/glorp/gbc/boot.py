"""
Starting a translated Game Boy program on the SNES, and the frame (M7c, step
12).

`gb_boot` is where the SNES's reset goes. It makes the machine what the
translated code expects (native mode, bytes for registers, the data bank at
work RAM, the direct page at 0), clears the memory the picture's routines keep
state in, gives the Game Boy's registers what its boot ROM leaves them, has
every page of video RAM sent once, and jumps to where the program starts,
which is a name of the map's.

`gb_nmi` is where the SNES's vertical blank goes, at the bottom of line 224.
It keeps every register the interrupted code had, and makes the SNES's
picture from the Game Boy's: the registers, the sprites' OAM, the video RAM
that changed, and then, for the frame after, the sprites' table and window 2's
tables, which are only work in work RAM and may run on into the picture (an
idle frame is some 5,000 instructions, where the blank holds about 1,500).
The sprites are so one frame behind. Then it counts the frame.

The Game Boy's own vertical blank is not here yet: it starts at line 144 and
runs to the top, and `gb_read_ly` says which line it is by the SNES's line,
the picture being lines 41 to 184, so a program that waits for line 144 waits
for the line after the picture. What it would do when it gets there, the
interrupt a program may have switched on, needs `ei`, `di`, `halt` and `reti`,
which are not translated yet.
"""

from glorp.gbc import (
    border,
    cartridge,
    emit,
    flush,
    pad,
    picture,
    sprites,
    upload,
    vram,
)
from glorp.lexparse.ast import ASTFunctionDef

BOOT_NAME:str = "gb_boot"
"""
The routine the SNES's reset goes to.
"""

NMI_NAME:str = "gb_nmi"
"""
The routine the SNES's vertical blank goes to.
"""

LY_NAME:str = "gb_read_ly"
"""
The routine a read of LY calls.
"""

FRAME:int = 0x08C0
"""
Where, in bank 0x7E, the number of frames is counted, a byte.
"""

STACK:int = 0x1FFF
"""
Where the stack starts, in the work RAM that shows at 0 to 0x1FFF.
"""

INIDISP:int = 0x002100
"""
The screen: bit 7 blanks it.
"""

BGMODE:int = 0x002105
"""
The background mode; 0 has four layers of 2 bits.
"""

BG12NBA:int = 0x00210B
"""
Where BG1 and BG2's tiles are, in steps of 4 K words.
"""

NMITIMEN:int = 0x004200
"""
Bit 7 turns on the vertical blank's interrupt and bit 0 the reading of the
pads.
"""

MDMAEN:int = 0x00420B
"""
Writing a bit runs that channel's DMA.
"""

RDNMI:int = 0x004210
"""
Reading it says the vertical blank was taken.
"""

SLHV:int = 0x002137
"""
Reading it catches the line the picture is at.
"""

OPVCT:int = 0x00213D
"""
The caught line, read twice: its low byte, then its ninth bit.
"""

NMI_ON:int = 0x81
"""
NMITIMEN for the vertical blank's interrupt and the pads.
"""

BLANKED:int = 0x8F
"""
INIDISP for a blanked screen.
"""

AFTER_BOOT_ROM:dict[str, int] = {
    "lcdc": 0x91,
    "bgp": 0xFC,
    "obp0": 0xFF,
    "obp1": 0xFF,
}
"""
What the Game Boy's registers hold when its boot ROM hands over, which is
what a program written for it counts on.
"""

CLEARED:int = 0x08
"""
How many pages of work RAM from 0x0800 are cleared, each by one store in
the loop: the state of every routine of the picture.
"""

FIRST_LINE:int = 41
"""
The first line of the picture, which is the Game Boy's line 0.
"""

LAST_LINE:int = 184
"""
The last line of the picture.
"""

AFTER_PICTURE:int = 185
"""
The line after the picture, which is the Game Boy's line 144.
"""

VBLANK_LY:int = 144
"""
The first line of the Game Boy's vertical blank.
"""

BLANK_LINES:int = 10
"""
How many lines its vertical blank has.
"""

FRAME_ORDER:tuple[str, ...] = (
    picture.APPLY_NAME,
    sprites.FLUSH_NAME,
    flush.SPRITES_NAME,
    flush.TILES_NAME,
    flush.MAPS_NAME,
    sprites.BUILD_NAME,
    border.BUILD_NAME,
)
"""
What a frame runs, in order. What the SNES can only take in the vertical
blank (the registers, the sprites' table, the video RAM) comes first, as the
blank is short, and what is only work on work RAM (the next sprites' table
and the window's tables) after it, where it may run on into the picture. The
sprites' tiles come before the tiles, which clears the marks they both go by.
"""


def boot_function(entry:str, driver:bool=False) -> ASTFunctionDef:
    """
    Make the routine the reset goes to.

    Args:
        entry: the name of where the program starts
        driver: whether there is a sound driver to send to the chip, which
                is after the state is clear and before the picture's setup

    Returns:
        the function, for the 65816 in emulation mode, which does not return
    """
    driver_lines:list[emit.Step] = []

    if (driver):
        driver_lines.append(("call", upload.NAME))

    lines:list[emit.Step] = [
        ("sei",),
        ("clc",),
        ("xce",),
        ("cld",),
        ("rep", "imm", 0x30),
        ("lda", "imm16", STACK),
        ("tcs",),
        ("lda", "imm16", 0),
        ("tcd",),
        ("sep", "imm", 0x30),
        ("lda", "imm", 0x7E),
        ("pha",),
        ("plb",),
        ("lda", "imm", BLANKED),
        ("sta", "long", INIDISP),
        ("lda", "imm", 0),
        ("sta", "long", NMITIMEN),
        ("sta", "long", border.HDMAEN),
        ("sta", "long", MDMAEN),
        ("sta", "long", BGMODE),
        ("sta", "long", BG12NBA),
        ("ldx", "imm", 0),
        ("label", "clear"),
        ("sta", "abs_x", 0),
    ]

    for page in range(CLEARED):
        lines.append(("sta", "abs_x", 0x0800 + (page * 256)))

    lines += [
        ("inx",),
        ("bne", "br", "clear"),
        *_state(),
        *driver_lines,
        ("call", border.SETUP_NAME),
        ("call", sprites.CLEAR_NAME),
        ("lda", "imm", NMI_ON),
        ("sta", "long", NMITIMEN),
        ("jml", "ref_long", entry),
    ]
    ret:ASTFunctionDef = emit.routine(BOOT_NAME, lines)

    return ret


def _state() -> list[emit.Step]:
    """
    Say how the registers are given what the boot ROM leaves, the board's
    registers what power on gives them, the pad its halves unselected, and
    every page of video RAM marked to be sent.

    Returns:
        the lines
    """
    ret:list[emit.Step] = []

    for name, held in AFTER_BOOT_ROM.items():
        ret += [
            ("lda", "imm", held),
            ("sta", "abs", picture.where(name)),
        ]

    ret += [
        *cartridge.initial(),
        ("lda", "imm", pad.SELECT_MASK),
        ("sta", "abs", pad.SELECT),
        ("lda", "imm", 1),
        ("ldx", "imm", vram.PAGES - 1),
        ("label", "marks"),
        ("sta", "abs_x", vram.DIRTY),
        ("dex",),
        ("bpl", "br", "marks"),
    ]

    return ret


def nmi_function() -> ASTFunctionDef:
    """
    Make the routine the vertical blank goes to.

    Returns:
        the function, which ends in rti
    """
    lines:list[emit.Step] = [
        ("rep", "imm", 0x30),
        ("pha",),
        ("phx",),
        ("phy",),
        ("phd",),
        ("phb",),
        ("sep", "imm", 0x30),
        ("lda", "imm", 0x7E),
        ("pha",),
        ("plb",),
        ("rep", "imm", 0x20),
        ("lda", "imm16", 0),
        ("tcd",),
        ("sep", "imm", 0x20),
        ("lda", "long", RDNMI),
    ]

    for name in FRAME_ORDER:
        lines.append(("call", name))

    lines += [
        ("inc", "abs", FRAME),
        ("rep", "imm", 0x30),
        ("plb",),
        ("pld",),
        ("ply",),
        ("plx",),
        ("pla",),
        ("rti",),
    ]
    ret:ASTFunctionDef = emit.routine(NMI_NAME, lines)

    return ret


def ly_function() -> ASTFunctionDef:
    """
    Make the routine for a read of LY, from the SNES's line: the picture's
    41 to 184 are 0 to 143, the lines after are 144 on, a line in eight, to
    153, and the lines before are 153.

    Returns:
        the function
    """
    low:int = FRAME + 1
    ret:ASTFunctionDef = emit.routine(LY_NAME, [
        ("lda", "long", SLHV),
        ("lda", "long", OPVCT),
        ("sta", "abs", low),
        ("lda", "long", OPVCT),
        ("and", "imm", 1),
        ("bne", "br", "late"),
        ("lda", "abs", low),
        ("cmp", "imm", FIRST_LINE),
        ("bcc", "br", "before"),
        ("cmp", "imm", AFTER_PICTURE),
        ("bcs", "br", "after"),
        ("sec",),
        ("sbc", "imm", FIRST_LINE),
        ("rts",),
        ("label", "before"),
        ("lda", "imm", VBLANK_LY + BLANK_LINES - 1),
        ("rts",),
        ("label", "after"),
        ("sec",),
        ("sbc", "imm", AFTER_PICTURE),
        ("bra", "br", "scaled"),
        ("label", "late"),
        ("lda", "abs", low),
        ("clc",),
        ("adc", "imm", 256 - AFTER_PICTURE),
        ("label", "scaled"),
        ("lsr", "a"),
        ("lsr", "a"),
        ("lsr", "a"),
        ("clc",),
        ("adc", "imm", VBLANK_LY),
        ("rts",),
    ])

    return ret
