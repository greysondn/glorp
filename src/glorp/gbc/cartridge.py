"""
The Game Boy's cartridge on the SNES (M7c, step 12): the ROM a program reads
and the board's registers it writes, and the battery RAM.

The ROM is in the SNES's image as the file, byte for byte, so that a Game Boy
ROM bank `n` is at file offset `n * 0x4000`, which on a HiROM image is the
bank `BASE + (n >> 2)` of the SNES and offset `(n & 3) * 0x4000` in it. So
the fixed bank is at the image's start and a switched one is found from the
bank register's value. A ROM up to 4 MB is reached this way, which is 256
banks; the ninth bit of MBC5's bank is kept and not used.

A write to ROM is the board's: `gb_write_rom` is made for the board (MBC1,
MBC3 or MBC5, or none, which ignores it), and keeps the registers in work RAM:
the ROM bank, the RAM bank, whether RAM is on, and what MBC1 keeps apart. A
read of ROM (`gb_read_rom`) takes the bank from it.

The cartridge's RAM is the SNES's battery RAM in the banks 0x20 and up at
0x6000 to 0x7FFF, 8 KB a bank, so RAM bank `n` is the SNES bank `0x20 + n`.
A read with RAM off gives 0xFF, as the Game Boy's open bus does; a write with
it off does nothing. MBC3's clock registers read as 0 and take no write.

The routines are the memory model's (`access`): the address is in the two bytes
at `access.ADDRESS`, the byte in A, and they spoil X and the flags and nothing
else.
"""

from glorp.gbc import emit
from glorp.lexparse.ast import ASTFunctionDef

READ_ROM:str = "gb_read_rom"
"""
The routine for a read of ROM.
"""

WRITE_ROM:str = "gb_write_rom"
"""
The routine for a write to ROM, which is the board's register.
"""

READ_SRAM:str = "gb_read_sram"
"""
The routine for a read of the cartridge's RAM.
"""

WRITE_SRAM:str = "gb_write_sram"
"""
The routine for a write of it.
"""

BOARDS:tuple[str, ...] = ("none", "mbc1", "mbc3", "mbc5")
"""
The boards that have routines.
"""

STATE:int = 0x08D0
"""
Where, in bank 0x7E, the registers are: two bytes of the ROM bank, then
the RAM bank (0xFF for MBC3's clock), whether RAM is on, MBC1's mode, the low
register, the high register, and a byte to keep A in.
"""

ROM_BANK:int = STATE
"""
The ROM bank shown at 0x4000, two bytes.
"""

RAM_BANK:int = STATE + 2
"""
The RAM bank, or CLOCK.
"""

ENABLE:int = STATE + 3
"""
1 where RAM is on.
"""

MODE:int = STATE + 4
"""
MBC1's mode.
"""

LOW:int = STATE + 5
"""
MBC1's low ROM register.
"""

HIGH:int = STATE + 6
"""
MBC1's second register.
"""

KEPT:int = STATE + 7
"""
Where a write routine keeps A.
"""

CLOCK:int = 0xFF
"""
The RAM bank that says MBC3's clock is selected.
"""

POINTER:int = 0x30
"""
Where, in the direct page, the routines make the three byte pointer. It is
not the picture's, which the vertical blank may be using.
"""

ADDRESS:int = 9
"""
Where the address is, as `access.ADDRESS` has it.
"""

SRAM_BANK:int = 0x20
"""
The SNES bank of RAM bank 0.
"""

SRAM_WINDOW:int = 0x60
"""
The high byte of where the RAM is in a SNES bank.
"""


def initial() -> list[emit.Step]:
    """
    Say how the registers are what a board has at power on: ROM bank 1.

    Returns:
        the lines, which spoil A
    """
    ret:list[emit.Step] = [
        ("lda", "imm", 1),
        ("sta", "abs", ROM_BANK),
        ("sta", "abs", LOW),
    ]

    return ret


def read_rom_function(base:int) -> ASTFunctionDef:
    """
    Make the routine for a read of ROM.

    Args:
        base: the SNES bank the ROM file starts at

    Returns:
        the function
    """
    ret:ASTFunctionDef = emit.routine(READ_ROM, [
        ("lda", "dir", ADDRESS),
        ("sta", "dir", POINTER),
        ("lda", "dir", ADDRESS + 1),
        ("cmp", "imm", 0x40),
        ("bcs", "br", "switched"),
        ("sta", "dir", POINTER + 1),
        ("lda", "imm", base),
        ("sta", "dir", POINTER + 2),
        ("bra", "br", "read"),
        ("label", "switched"),
        ("and", "imm", 0x3F),
        ("sta", "dir", POINTER + 1),
        ("lda", "abs", ROM_BANK),
        ("asl", "a"),
        ("asl", "a"),
        ("asl", "a"),
        ("asl", "a"),
        ("asl", "a"),
        ("asl", "a"),
        ("ora", "dir", POINTER + 1),
        ("sta", "dir", POINTER + 1),
        ("lda", "abs", ROM_BANK),
        ("lsr", "a"),
        ("lsr", "a"),
        ("clc",),
        ("adc", "imm", base),
        ("sta", "dir", POINTER + 2),
        ("label", "read"),
        ("lda", "indl", POINTER),
        ("rts",),
    ])

    return ret


def _enable(whole:bool) -> list[emit.Step]:
    """
    Say how a write to 0x0000 to 0x1FFF turns RAM on or off: with 0x0A in
    the low four bits, or for MBC5 the whole byte.

    Args:
        whole: whether the whole byte is looked at

    Returns:
        the lines, with the label `enable`, which go to `done`
    """
    ret:list[emit.Step] = [
        ("label", "enable"),
        ("lda", "abs", KEPT),
    ]

    if (not whole):
        ret.append(("and", "imm", 0x0F))

    ret += [
        ("cmp", "imm", 0x0A),
        ("bne", "br", "off"),
        ("lda", "imm", 1),
        ("bra", "br", "turn"),
        ("label", "off"),
        ("lda", "imm", 0),
        ("label", "turn"),
        ("sta", "abs", ENABLE),
        ("bra", "br", "done"),
    ]

    return ret


def _mbc1() -> list[emit.Step]:
    """
    Say what MBC1's four registers do.

    Returns:
        the lines, from the one after the address has been looked at
    """
    ret:list[emit.Step] = [
        ("cmp", "imm", 0x40),
        ("bcc", "br", "low"),
        ("cmp", "imm", 0x60),
        ("bcc", "br", "high"),
        ("lda", "abs", KEPT),
        ("and", "imm", 1),
        ("sta", "abs", MODE),
        ("bra", "br", "update"),
        ("label", "low"),
        ("lda", "abs", KEPT),
        ("and", "imm", 0x1F),
        ("bne", "br", "kept"),
        ("lda", "imm", 1),
        ("label", "kept"),
        ("sta", "abs", LOW),
        ("bra", "br", "update"),
        ("label", "high"),
        ("lda", "abs", KEPT),
        ("and", "imm", 3),
        ("sta", "abs", HIGH),
        ("label", "update"),
        ("lda", "abs", HIGH),
        ("asl", "a"),
        ("asl", "a"),
        ("asl", "a"),
        ("asl", "a"),
        ("asl", "a"),
        ("ora", "abs", LOW),
        ("sta", "abs", ROM_BANK),
        ("lda", "imm", 0),
        ("sta", "abs", ROM_BANK + 1),
        ("lda", "abs", MODE),
        ("beq", "br", "ram"),
        ("lda", "abs", HIGH),
        ("label", "ram"),
        ("sta", "abs", RAM_BANK),
        ("bra", "br", "done"),
        *_enable(False),
    ]

    return ret


def _mbc3() -> list[emit.Step]:
    """
    Say what MBC3's registers do: the ROM bank of 7 bits, and the RAM bank
    or one of the clock's registers.

    Returns:
        the lines, from the one after the address has been looked at
    """
    ret:list[emit.Step] = [
        ("cmp", "imm", 0x40),
        ("bcs", "br", "ram"),
        ("lda", "abs", KEPT),
        ("and", "imm", 0x7F),
        ("bne", "br", "bank"),
        ("lda", "imm", 1),
        ("label", "bank"),
        ("sta", "abs", ROM_BANK),
        ("bra", "br", "done"),
        ("label", "ram"),
        ("cmp", "imm", 0x60),
        ("bcs", "br", "done"),
        ("lda", "abs", KEPT),
        ("cmp", "imm", 4),
        ("bcc", "br", "number"),
        ("cmp", "imm", 0x08),
        ("bcc", "br", "done"),
        ("cmp", "imm", 0x0D),
        ("bcs", "br", "done"),
        ("lda", "imm", CLOCK),
        ("label", "number"),
        ("sta", "abs", RAM_BANK),
        ("bra", "br", "done"),
        *_enable(False),
    ]

    return ret


def _mbc5() -> list[emit.Step]:
    """
    Say what MBC5's registers do: the ROM bank in two, and the RAM bank.

    Returns:
        the lines, from the one after the address has been looked at
    """
    ret:list[emit.Step] = [
        ("cmp", "imm", 0x30),
        ("bcc", "br", "low"),
        ("cmp", "imm", 0x40),
        ("bcc", "br", "high"),
        ("cmp", "imm", 0x60),
        ("bcs", "br", "done"),
        ("lda", "abs", KEPT),
        ("and", "imm", 0x0F),
        ("sta", "abs", RAM_BANK),
        ("bra", "br", "done"),
        ("label", "low"),
        ("lda", "abs", KEPT),
        ("sta", "abs", ROM_BANK),
        ("bra", "br", "done"),
        ("label", "high"),
        ("lda", "abs", KEPT),
        ("and", "imm", 1),
        ("sta", "abs", ROM_BANK + 1),
        ("bra", "br", "done"),
        *_enable(True),
    ]

    return ret


def write_rom_function(board:str) -> ASTFunctionDef:
    """
    Make the routine for a write to ROM, which is the board's register.

    Args:
        board: none, mbc1, mbc3 or mbc5

    Returns:
        the function

    Raises:
        ValueError: for a board there is no routine for
    """
    if (board not in BOARDS):
        raise ValueError(f"no routine for the board {board}")

    bodies:dict[str, list[emit.Step]] = {
        "mbc1": _mbc1(),
        "mbc3": _mbc3(),
        "mbc5": _mbc5(),
    }
    lines:list[emit.Step] = [("rts",)]

    if (board != "none"):
        lines = [
            ("sta", "abs", KEPT),
            ("lda", "dir", ADDRESS + 1),
            ("cmp", "imm", 0x20),
            ("bcc", "br", "enable"),
            *bodies[board],
            ("label", "done"),
            ("lda", "abs", KEPT),
            ("rts",),
        ]

    ret:ASTFunctionDef = emit.routine(WRITE_ROM, lines)

    return ret


def _sram_pointer() -> list[emit.Step]:
    """
    Say how the address and the RAM bank make the pointer.

    Returns:
        the lines, which end with the pointer made
    """
    ret:list[emit.Step] = [
        ("lda", "dir", ADDRESS),
        ("sta", "dir", POINTER),
        ("lda", "dir", ADDRESS + 1),
        ("and", "imm", 0x1F),
        ("ora", "imm", SRAM_WINDOW),
        ("sta", "dir", POINTER + 1),
        ("lda", "abs", RAM_BANK),
        ("clc",),
        ("adc", "imm", SRAM_BANK),
        ("sta", "dir", POINTER + 2),
    ]

    return ret


def read_sram_function() -> ASTFunctionDef:
    """
    Make the routine for a read of the cartridge's RAM.

    Returns:
        the function
    """
    ret:ASTFunctionDef = emit.routine(READ_SRAM, [
        ("lda", "abs", ENABLE),
        ("beq", "br", "open"),
        ("lda", "abs", RAM_BANK),
        ("cmp", "imm", CLOCK),
        ("beq", "br", "clock"),
        *_sram_pointer(),
        ("lda", "indl", POINTER),
        ("rts",),
        ("label", "open"),
        ("lda", "imm", 0xFF),
        ("rts",),
        ("label", "clock"),
        ("lda", "imm", 0),
        ("rts",),
    ])

    return ret


def write_sram_function() -> ASTFunctionDef:
    """
    Make the routine for a write of the cartridge's RAM, which keeps A.

    Returns:
        the function
    """
    ret:ASTFunctionDef = emit.routine(WRITE_SRAM, [
        ("sta", "abs", KEPT),
        ("lda", "abs", ENABLE),
        ("beq", "br", "done"),
        ("lda", "abs", RAM_BANK),
        ("cmp", "imm", CLOCK),
        ("beq", "br", "done"),
        *_sram_pointer(),
        ("lda", "abs", KEPT),
        ("sta", "indl", POINTER),
        ("label", "done"),
        ("lda", "abs", KEPT),
        ("rts",),
    ])

    return ret
