"""
The Game Boy's pad on the SNES (M7c, step 12).

The pad is one register, P1 at 0xFF00, and a program writes which half it
wants to read: bit 4 clear selects the directions, bit 5 clear the buttons.
It reads back the half's four buttons in the low bits, a clear bit for a
button that is down, and the two bits it wrote above them. The top two
bits read 1.

| Bit | Directions | Buttons |
|---|---|---|
| 0 | right | A |
| 1 | left | B |
| 2 | up | select |
| 3 | down | start |

The SNES reads its pads itself once a frame into 0x4218 and 0x4219. These
two routines are the P1 of the memory model (`access`): `gb_write_p1` keeps
the half the program chose, and `gb_read_p1` makes the byte from the
SNES's, waiting for the SNES's own read to finish first. Both are called
with the data bank at work RAM, so the SNES's registers are reached by their
whole addresses.

A button that both halves share, or both halves selected, are read as the
hardware does: a bit is down if the button in either selected half is.
"""

from collections.abc import Sequence
from typing import Any

from glorp.gbc import emit
from glorp.lexparse.ast import (
    ASTFunctionDef,
    ASTLabel,
    ASTNode,
    ASTRegister,
)

READ_NAME:str = "gb_read_p1"
"""
The routine a read of P1 calls.
"""

WRITE_NAME:str = "gb_write_p1"
"""
The routine a write of P1 calls.
"""

SELECT:int = 0x0820
"""
Where the halves the program chose are kept, in work RAM of bank 0x7E, and
the two bytes after it are the routine's scratch: the directions and the
buttons that are down.
"""

DIRECTIONS:int = SELECT + 1
"""
The directions that are down, as P1's four bits (set for down).
"""

BUTTONS:int = SELECT + 2
"""
The buttons that are down, as P1's four bits.
"""

PRESSED:int = SELECT + 3
"""
What the halves chosen have down, as P1's four bits.
"""

STATUS:int = 0x004212
"""
The SNES's HVBJOY, whose bit 0 is set while it reads the pads.
"""

PAD_LOW:int = 0x004218
"""
JOY1L: A, X, L and R, from the top.
"""

PAD_HIGH:int = 0x004219
"""
JOY1H: B, Y, select, start, up, down, left and right, from the top.
"""

SELECT_MASK:int = 0x30
"""
The two bits of P1 that a program writes.
"""

Step = tuple[Any, ...]
"""
One line of a routine: the mnemonic and its operand, as a kind and a number
or a label, or a lone label.
"""


def _node(line:Step) -> ASTNode:
    """
    Make one line.

    Args:
        line: ("label", name), (mnemonic,), (mnemonic, "a"),
              (mnemonic, "imm" | "abs" | "long", number) or
              (mnemonic, "br", label)

    Returns:
        the node
    """
    ret:ASTNode

    if (line[0] == "label"):
        ret = ASTLabel(line[1])
    elif (len(line) == 1):
        ret = emit.instruction(line[0])
    elif (line[1] == "a"):
        ret = emit.instruction(line[0], ASTRegister("a"))
    elif (line[1] == "br"):
        ret = emit.branch(line[0], line[2])
    elif (line[1] == "imm"):
        ret = emit.instruction(line[0], emit.immediate(line[2]))
    elif (line[1] == "long"):
        ret = emit.instruction(line[0], emit.long(line[2]))
    else:
        ret = emit.instruction(line[0], emit.absolute(line[2]))

    return ret


def _function(name:str, lines:Sequence[Step]) -> ASTFunctionDef:
    """
    Make a routine for the 65816 with bytes for registers.

    Args:
        name: its name
        lines: what it does

    Returns:
        the function
    """
    ret:ASTFunctionDef = ASTFunctionDef(name, isa=emit.TARGET)

    for line in lines:
        ret.add_node(_node(line))

    return ret


def write_function() -> ASTFunctionDef:
    """
    Make the routine for a write of P1: A is the byte written, and is
    kept.

    Returns:
        the function
    """
    ret:ASTFunctionDef = _function(WRITE_NAME, [
        ("pha",),
        ("and", "imm", SELECT_MASK),
        ("sta", "abs", SELECT),
        ("pla",),
        ("rts",),
    ])

    return ret


def _directions() -> list[Step]:
    """
    Say how the SNES's directions become P1's: right and left are in the
    same bits, up and down are each other's.

    Returns:
        the lines, which leave the directions in DIRECTIONS
    """
    ret:list[Step] = [
        ("lda", "long", PAD_HIGH),
        ("and", "imm", 0x03),
        ("sta", "abs", DIRECTIONS),
        ("lda", "long", PAD_HIGH),
        ("and", "imm", 0x08),
        ("lsr", "a"),
        ("ora", "abs", DIRECTIONS),
        ("sta", "abs", DIRECTIONS),
        ("lda", "long", PAD_HIGH),
        ("and", "imm", 0x04),
        ("asl", "a"),
        ("ora", "abs", DIRECTIONS),
        ("sta", "abs", DIRECTIONS),
    ]

    return ret


def _buttons() -> list[Step]:
    """
    Say how the SNES's A, B, select and start become P1's.

    Returns:
        the lines, which leave the buttons in BUTTONS
    """
    ret:list[Step] = [
        ("lda", "long", PAD_LOW),
        ("asl", "a"),
        ("lda", "imm", 0),
        ("rol", "a"),
        ("sta", "abs", BUTTONS),
        ("lda", "long", PAD_HIGH),
        ("asl", "a"),
        ("lda", "imm", 0),
        ("rol", "a"),
        ("asl", "a"),
        ("ora", "abs", BUTTONS),
        ("sta", "abs", BUTTONS),
        ("lda", "long", PAD_HIGH),
        ("and", "imm", 0x20),
        ("lsr", "a"),
        ("lsr", "a"),
        ("lsr", "a"),
        ("ora", "abs", BUTTONS),
        ("sta", "abs", BUTTONS),
        ("lda", "long", PAD_HIGH),
        ("and", "imm", 0x10),
        ("lsr", "a"),
        ("ora", "abs", BUTTONS),
        ("sta", "abs", BUTTONS),
    ]

    return ret


def _chosen() -> list[Step]:
    """
    Say how the halves the program chose pick what is down, and make the
    byte P1 reads.

    Returns:
        the lines, which end with the byte in A
    """
    ret:list[Step] = [
        ("lda", "imm", 0),
        ("sta", "abs", PRESSED),
        ("lda", "abs", SELECT),
        ("and", "imm", 0x10),
        ("bne", "br", "no_directions"),
        ("lda", "abs", DIRECTIONS),
        ("sta", "abs", PRESSED),
        ("label", "no_directions"),
        ("lda", "abs", SELECT),
        ("and", "imm", 0x20),
        ("bne", "br", "no_buttons"),
        ("lda", "abs", PRESSED),
        ("ora", "abs", BUTTONS),
        ("sta", "abs", PRESSED),
        ("label", "no_buttons"),
        ("lda", "abs", PRESSED),
        ("eor", "imm", 0x0F),
        ("and", "imm", 0x0F),
        ("ora", "abs", SELECT),
        ("ora", "imm", 0xC0),
        ("rts",),
    ]

    return ret


def read_function() -> ASTFunctionDef:
    """
    Make the routine for a read of P1: it waits while the SNES reads its
    pads, then makes the byte, which it returns in A. It spoils X, the
    flags and nothing else.

    Returns:
        the function
    """
    ret:ASTFunctionDef = _function(READ_NAME, [
        ("label", "waiting"),
        ("lda", "long", STATUS),
        ("and", "imm", 0x01),
        ("bne", "br", "waiting"),
        *_directions(),
        *_buttons(),
        *_chosen(),
    ])

    return ret
