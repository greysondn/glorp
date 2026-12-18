"""
The Game Boy's video RAM on the SNES (M7c, step 12).

The SNES lets a program write its video RAM only in the vertical blank or
with the screen blanked, and cannot read it back in step with a program.
A Game Boy program writes its video RAM when it likes and reads it back. So
a translated program writes and reads a copy of it in work RAM, which is at
bank 0x7E and the Game Boy's own address (0x8000 to 0x9FFF, the same
"bank plus bus address" as the rest of the memory model), and each write
marks its page of 256 bytes as changed. The vertical blank sends the
changed pages to the SNES (a later unit).

| Pages | Game Boy | Holds |
|---|---|---|
| 0x80 to 0x97 | 0x8000 to 0x97FF | 384 tiles of 16 bytes |
| 0x98 to 0x9B | 0x9800 to 0x9BFF | the first map of 32 by 32 tile numbers |
| 0x9C to 0x9F | 0x9C00 to 0x9FFF | the second map |

The routines are the two the memory model names (`access`): the address is
in the two bytes at `access.ADDRESS`, the byte is in A, and they spoil X and
the flags and nothing else.
"""

from glorp.gbc import emit
from glorp.lexparse.ast import ASTFunctionDef

READ_NAME:str = "gb_read_vram"
"""
The routine a read of video RAM calls.
"""

WRITE_NAME:str = "gb_write_vram"
"""
The routine a write of video RAM calls.
"""

FIRST_PAGE:int = 0x80
"""
The high byte of the first page of video RAM.
"""

PAGES:int = 0x20
"""
How many pages of 256 bytes video RAM has.
"""

DIRTY:int = 0x0840
"""
Where, in bank 0x7E, the bytes are that say which pages changed: one for
each page, from FIRST_PAGE, a 1 for changed.
"""

ADDRESS:int = 9
"""
Where the address is in the direct page, as `access.ADDRESS` has it.
"""


def read_function() -> ASTFunctionDef:
    """
    Make the routine for a read of video RAM.

    Returns:
        the function
    """
    ret:ASTFunctionDef = emit.routine(READ_NAME, [
        ("lda", "ind", ADDRESS),
        ("rts",),
    ])

    return ret


def write_function() -> ASTFunctionDef:
    """
    Make the routine for a write of video RAM: it keeps A, stores it, and
    marks the address's page as changed.

    Returns:
        the function
    """
    ret:ASTFunctionDef = emit.routine(WRITE_NAME, [
        ("pha",),
        ("sta", "ind", ADDRESS),
        ("ldx", "dir", ADDRESS + 1),
        ("lda", "imm", 1),
        ("sta", "abs_x", DIRTY - FIRST_PAGE),
        ("pla",),
        ("rts",),
    ])

    return ret
