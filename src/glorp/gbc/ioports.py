"""
The Game Boy's other hardware registers on the SNES (M7c, step 12): the
routines `gb_read_<name>` and `gb_write_<name>` that an access to a register
calls (see `access`) which are not the picture's, the pad's or LY's.

| Register | Read | Write |
|---|---|---|
| SB, SC, TIMA, TMA, TAC, IF, LYC | what was written, unused bits 1 | kept |
| DIV | the SNES's horizontal counter, which moves fast | nothing |
| STAT | selects, mode 0 or 1, LY against LYC | the selects kept |
| LY | the line (`boot.ly_function`) | nothing |
| DMA | what was written | copies 160 bytes to OAM |

The registers that are only kept are kept at their own address in bank 0x7E,
as the rest of the memory model has it. Nothing counts the timer or sends a
byte down the serial link, so a program that waits for either waits for ever;
the interrupt flag is not set by anything either. The sound registers and
the wave RAM are the sound driver's, and the Color's registers are not made:
a register with no routine is a build error where it is used.

The mode STAT reads is 1 in the vertical blank, which is the lines after the
picture and above it, and 0 in the picture: never 2 or 3, which say that video
RAM may not be reached, as it always may be.

A write of DMA copies the 160 bytes of the page it is given to OAM: from work
RAM or its echo as they are, and from ROM, video RAM or the cartridge's RAM
through their routines, byte by byte. It takes no time here, where the Game
Boy's takes 160 cycles in which only high RAM can be reached; a program's
wait for that is one it finishes anyway.
"""

from glorp.gbc import (
    access,
    boot,
    cartridge,
    emit,
    pad,
    picture,
    pointer,
    sprites,
)
from glorp.lexparse.ast import ASTFunctionDef

KEPT:tuple[tuple[str, int, int], ...] = (
    ("sb", 0xFF01, 0x00),
    ("sc", 0xFF02, 0x7E),
    ("tima", 0xFF05, 0x00),
    ("tma", 0xFF06, 0x00),
    ("tac", 0xFF07, 0xF8),
    ("if", 0xFF0F, 0xE0),
    ("lyc", 0xFF45, 0x00),
)
"""
The registers that are only kept: name, address, and the bits read as 1.
"""

DIV:int = 0xFF04
"""
The divider's address.
"""

STAT:int = 0xFF41
"""
The LCD status register's.
"""

LY:int = 0xFF44
"""
LY's.
"""

LYC:int = 0xFF45
"""
LYC's.
"""

DMA:int = 0xFF46
"""
The OAM DMA's.
"""

SLHV:int = 0x002137
"""
Reading it catches the counters.
"""

OPHCT:int = 0x00213C
"""
The caught horizontal counter, read twice: its low byte, then its ninth bit.
"""

SELECTS:int = 0x78
"""
The bits of STAT a program writes: which events interrupt.
"""

SCRATCH:int = 0x08D8
"""
Where, in bank 0x7E, a byte of the routines' own is.
"""

POINTER:int = 0x34
"""
Where, in the direct page, the DMA keeps a pointer to the page it copies.
"""

OAM_BYTES:int = 160
"""
How many bytes a DMA copies.
"""

CLASS_NAMES:tuple[tuple[int, str], ...] = (
    (0x80, "rom"),
    (0xA0, "vram"),
    (0xC0, "sram"),
)
"""
Where each class of the pages a DMA reads by routine ends, and its name.
"""


def kept_functions(name:str, address:int, ones:int) -> list[ASTFunctionDef]:
    """
    Make the two routines of a register that is only kept.

    Args:
        name: the register's, in lowercase
        address: its address
        ones: the bits it reads as 1

    Returns:
        the read and the write
    """
    read:list[emit.Step] = [("lda", "abs", address)]

    if (ones != 0):
        read.append(("ora", "imm", ones))

    ret:list[ASTFunctionDef] = [
        emit.routine(f"gb_read_{name}", [*read, ("rts",)]),
        emit.routine(
            f"gb_write_{name}",
            [("sta", "abs", address), ("rts",)],
        ),
    ]

    return ret


def div_read() -> ASTFunctionDef:
    """
    Make the routine for a read of DIV: the low byte of the SNES's
    horizontal counter, which is a different number at every read.

    Returns:
        the function
    """
    ret:ASTFunctionDef = emit.routine("gb_read_div", [
        ("lda", "long", SLHV),
        ("lda", "long", OPHCT),
        ("sta", "abs", SCRATCH),
        ("lda", "long", OPHCT),
        ("lda", "abs", SCRATCH),
        ("rts",),
    ])

    return ret


def nothing(name:str) -> ASTFunctionDef:
    """
    Make a routine that does nothing, for a write to a register that
    takes none.

    Args:
        name: the routine's name

    Returns:
        the function
    """
    ret:ASTFunctionDef = emit.routine(name, [("rts",)])

    return ret


def stat_functions() -> list[ASTFunctionDef]:
    """
    Make the routines for STAT: the read makes the mode and the
    comparison of LY with LYC, and keeps the selects written.

    Returns:
        the read and the write
    """
    read:ASTFunctionDef = emit.routine("gb_read_stat", [
        ("call", boot.LY_NAME),
        ("sta", "abs", SCRATCH),
        ("lda", "abs", STAT),
        ("and", "imm", SELECTS),
        ("ora", "imm", 0x80),
        ("ldx", "abs", SCRATCH),
        ("cpx", "imm", boot.VBLANK_LY),
        ("bcc", "br", "drawn"),
        ("ora", "imm", 0x01),
        ("label", "drawn"),
        ("cpx", "abs", LYC),
        ("bne", "br", "differs"),
        ("ora", "imm", 0x04),
        ("label", "differs"),
        ("rts",),
    ])
    write:ASTFunctionDef = emit.routine("gb_write_stat", [
        ("pha",),
        ("and", "imm", SELECTS),
        ("sta", "abs", STAT),
        ("pla",),
        ("rts",),
    ])

    return [read, write]


def _routine_copy(name:str) -> list[emit.Step]:
    """
    Say how 160 bytes are copied from a page by the routine of its class,
    with the page in the high byte of the address and Y counting.

    Args:
        name: the class: rom, vram or sram

    Returns:
        the lines
    """
    ret:list[emit.Step] = [
        ("ldy", "imm", 0),
        ("label", f"{name}_next"),
        ("sty", "dir", access.ADDRESS),
        ("call", f"gb_read_{name}"),
        ("sta", "abs_y", sprites.OAM),
        ("iny",),
        ("cpy", "imm", OAM_BYTES),
        ("bne", "br", f"{name}_next"),
        ("bra", "br", "done"),
    ]

    return ret


def dma_function() -> ASTFunctionDef:
    """
    Make the routine for a write of DMA, which keeps A and Y and spoils X
    and the flags.

    Returns:
        the function
    """
    lines:list[emit.Step] = [
        ("phy",),
        ("sta", "abs", DMA),
        ("sta", "dir", access.ADDRESS + 1),
        ("cmp", "imm", 0xC0),
        ("bcc", "br", "by_routine"),
        ("cmp", "imm", 0xFE),
        ("bcs", "br", "done"),
        ("cmp", "imm", 0xE0),
        ("bcc", "br", "plain"),
        ("sbc", "imm", 0x20),
        ("label", "plain"),
        ("sta", "dir", POINTER + 1),
        ("lda", "imm", 0),
        ("sta", "dir", POINTER),
        ("ldy", "imm", 0),
        ("label", "byte"),
        ("lda", "ind_y", POINTER),
        ("sta", "abs_y", sprites.OAM),
        ("iny",),
        ("cpy", "imm", OAM_BYTES),
        ("bne", "br", "byte"),
        ("bra", "br", "done"),
        ("label", "by_routine"),
    ]

    for end, name in CLASS_NAMES:
        lines += [
            ("lda", "dir", access.ADDRESS + 1),
            ("cmp", "imm", end),
            ("bcs", "br", f"not_{name}"),
            *_routine_copy(name),
            ("label", f"not_{name}"),
        ]

    lines += [
        ("label", "done"),
        ("ply",),
        ("lda", "abs", DMA),
        ("rts",),
    ]
    ret:ASTFunctionDef = emit.routine("gb_write_dma", lines)

    return ret


def all_functions() -> list[ASTFunctionDef]:
    """
    Make every register routine there is: this module's, the picture's, the
    pad's and LY's.

    Returns:
        the functions
    """
    ret:list[ASTFunctionDef] = [
        pad.read_function(),
        pad.write_function(),
        boot.ly_function(),
        nothing("gb_write_ly"),
        nothing("gb_write_div"),
        div_read(),
        *stat_functions(),
        emit.routine("gb_read_dma", [
            ("lda", "abs", DMA),
            ("rts",),
        ]),
        dma_function(),
    ]

    for name, address, ones in KEPT:
        ret += kept_functions(name, address, ones)

    for name in picture.REGISTERS:
        ret += [picture.read_function(name), picture.write_function(name)]

    return ret


def provided() -> list[int]:
    """
    Say which registers have routines, as `pointer` takes them.

    Returns:
        their addresses, in order
    """
    found:set[str] = {function.name for function in all_functions()}
    ret:list[int] = [
        address for address in pointer.registers()
        if (f"gb_read_{access.register_name(address)}" in found)
    ]

    return ret
