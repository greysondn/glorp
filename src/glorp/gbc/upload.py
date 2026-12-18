"""
Sending the sound driver to the sound chip at boot (M7c, step 12).

The chip starts with its own boot ROM, which takes a program over its four
ports and runs it (the same protocol the NES's boot uses; snesai's notes
call it the standard upload). `gb_spc_upload` is the main CPU's side.

The project puts a table of blocks in a bank, where `blocks` says: rows of
seven bytes, the source (3), where it goes in the chip's memory (2) and its
size (2), ended by a row of size 0, and after that the driver's entry (2).
A table whose first row is the end sends nothing and the chip is left alone.

The chip says 0xAA and 0xBB on ports 0 and 1 when it is ready. A block is
begun by its address on ports 2 and 3, a 1 on port 1, and a kick on port 0,
0xCC for the first, which the chip echoes. Each byte then goes on port 1
with its index on port 0, which the chip echoes when it has taken it. The next
block's kick must not be the next index, so it is two past the last, and
not 0. The driver is started by a 0 on port 1, its entry on ports 2 and 3
and a kick. It then answers commands with a counter whose first value is the
entry's low byte, which is where the pump's counter starts.

The routine is entered in native mode, bytes for registers, with the data
bank 0x7E and the direct page 0, and keeps its own bytes at the top of the
direct page, which it clears. A block may not cross a bank, nor the table.
"""

from glorp.gbc import (
    emit,
    sound,
)
from glorp.lexparse.ast import ASTFunctionDef

NAME:str = "gb_spc_upload"
"""
The routine the boot calls.
"""

READY_0:int = 0xAA
"""
What port 0 shows when the chip is ready.
"""

READY_1:int = 0xBB
"""
What port 1 shows.
"""

FIRST_KICK:int = 0xCC
"""
The first block's kick.
"""

APUIO3:int = 0x002143
"""
The chip's port 3: the high byte of an address.
"""

ROW:int = 0xF0
"""
The direct page's bytes the routine uses: the pointer to the table's next
byte (3), the source's pointer (3), the destination (2), the bytes left (2),
the count and the kick.
"""

SOURCE:int = 0xF3
DESTINATION:int = 0xF6
LEFT:int = 0xF8
COUNT:int = 0xFA
KICK:int = 0xFB
SCRATCH:int = 12
"""
How many bytes from ROW are the routine's.
"""


def _next(tag:str) -> list[emit.Step]:
    """
    Take the table's next byte into A.

    Args:
        tag: makes the label unique

    Returns:
        the lines
    """
    ret:list[emit.Step] = [
        ("lda", "indl", ROW),
        ("inc", "dir", ROW),
        ("bne", "br", f"same_{tag}"),
        ("inc", "dir", ROW + 1),
        ("label", f"same_{tag}"),
    ]

    return ret


def _row(tag:str) -> list[emit.Step]:
    """
    Read a row: the source, the destination and the size.

    Args:
        tag: makes the labels unique

    Returns:
        the lines
    """
    ret:list[emit.Step] = []

    for number, where in enumerate((
        SOURCE, SOURCE + 1, SOURCE + 2,
        DESTINATION, DESTINATION + 1,
        LEFT, LEFT + 1,
    )):
        ret += [*_next(f"{tag}{number}"), ("sta", "dir", where)]

    return ret


def function(blocks:int) -> ASTFunctionDef:
    """
    Make the upload routine.

    Args:
        blocks: where the table is, with its bank

    Returns:
        the function, which ends in rts and leaves the pump's counter set
        when it sent a driver
    """
    lines:list[emit.Step] = [
        ("lda", "imm", blocks & 0xFF),
        ("sta", "dir", ROW),
        ("lda", "imm", (blocks >> 8) & 0xFF),
        ("sta", "dir", ROW + 1),
        ("lda", "imm", (blocks >> 16) & 0xFF),
        ("sta", "dir", ROW + 2),
        *_row("a"),
        ("lda", "dir", LEFT),
        ("ora", "dir", LEFT + 1),
        ("bne", "br", "wanted"),
        ("brl", "br", "finish"),
        ("label", "wanted"),
        ("label", "ready_0"),
        ("lda", "long", sound.APUIO0),
        ("cmp", "imm", READY_0),
        ("bne", "br", "ready_0"),
        ("label", "ready_1"),
        ("lda", "long", sound.APUIO1),
        ("cmp", "imm", READY_1),
        ("bne", "br", "ready_1"),
        ("lda", "imm", FIRST_KICK),
        ("sta", "dir", KICK),
        ("label", "begin"),
        ("lda", "dir", DESTINATION),
        ("sta", "long", sound.APUIO2),
        ("lda", "dir", DESTINATION + 1),
        ("sta", "long", APUIO3),
        ("lda", "imm", 1),
        ("sta", "long", sound.APUIO1),
        ("lda", "dir", KICK),
        ("sta", "long", sound.APUIO0),
        ("label", "kicked"),
        ("lda", "long", sound.APUIO0),
        ("cmp", "dir", KICK),
        ("bne", "br", "kicked"),
        ("stz", "dir", COUNT),
        ("label", "byte"),
        ("lda", "indl", SOURCE),
        ("sta", "long", sound.APUIO1),
        ("lda", "dir", COUNT),
        ("sta", "long", sound.APUIO0),
        ("label", "taken"),
        ("lda", "long", sound.APUIO0),
        ("cmp", "dir", COUNT),
        ("bne", "br", "taken"),
        ("inc", "dir", COUNT),
        ("inc", "dir", SOURCE),
        ("bne", "br", "same_page"),
        ("inc", "dir", SOURCE + 1),
        ("label", "same_page"),
        ("lda", "dir", LEFT),
        ("bne", "br", "low_left"),
        ("dec", "dir", LEFT + 1),
        ("label", "low_left"),
        ("dec", "dir", LEFT),
        ("lda", "dir", LEFT),
        ("ora", "dir", LEFT + 1),
        ("bne", "br", "byte"),
        ("lda", "dir", COUNT),
        ("clc",),
        ("adc", "imm", 2),
        ("bne", "br", "kick_set"),
        ("lda", "imm", 1),
        ("label", "kick_set"),
        ("sta", "dir", KICK),
        *_row("b"),
        ("lda", "dir", LEFT),
        ("ora", "dir", LEFT + 1),
        ("beq", "br", "run"),
        ("brl", "br", "begin"),
        ("label", "run"),
        *_next("c"),
        ("sta", "abs", sound.COUNTER),
        ("sta", "long", sound.APUIO2),
        *_next("d"),
        ("sta", "long", APUIO3),
        ("lda", "imm", 0),
        ("sta", "long", sound.APUIO1),
        ("lda", "dir", KICK),
        ("sta", "long", sound.APUIO0),
        ("label", "finish"),
    ]

    for number in range(SCRATCH):
        lines.append(("stz", "dir", ROW + number))

    lines.append(("rts",))
    ret:ASTFunctionDef = emit.routine(NAME, lines)

    return ret
