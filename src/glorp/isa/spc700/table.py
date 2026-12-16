"""
The SPC700's opcodes: all 256, each with the operands the manual writes.

The SPC700 is the SNES's sound processor. Every byte is an opcode, and none
depends on a flag for its length, so this one table is the whole of what
encode and decode know. The operands are written as the SNES development
manual writes them, a letter or a shape for each:

    a, x, y, sp, ya, psw, c   registers, and the carry
    #i                        an immediate byte
    d, d+x, d+y               an address in the direct page
    !a, !a+x, !a+y            a whole address
    (x), (y), (x)+            the direct page byte x or y names
    [d+x], [d]+y              through a pointer in the direct page
    [!a+x]                    what a jump reads its target from
    r                         a branch's target
    d.n                       bit n of a direct page byte; n is the opcode's
    m.b, /m.b                 bit b of a byte below 0x2000, or its inverse
    n                         a vector of tcall; n is the opcode's
    u                         an address in the top page, for pcall
"""

from enum import Enum
from typing import NamedTuple


class Flow(Enum):
    """
    Where an instruction may go.
    """

    NEXT = "the instruction after it"
    BRANCH = "its target, or the instruction after it"
    JUMP = "its target"
    CALL = "its target, which comes back"
    INDIRECT = "somewhere that memory says"
    END = "back to a caller, or nowhere"


class Definition(NamedTuple):
    """
    One opcode, as data.

    Attributes:
        opcode: the opcode
        mnemonic: the manual's name
        operands: each operand as the manual writes it, in its order
        number: the bit or vector number the opcode holds, or None
        flow: where it may go
    """

    opcode:int
    mnemonic:str
    operands:tuple[str, ...]
    number:int|None
    flow:Flow


ARITHMETIC:tuple[str, ...] = (
    "or", "or", "and", "and", "eor", "eor", "cmp", "cmp",
    "adc", "adc", "sbc", "sbc",
)
"""
The mnemonics of columns 4 to 9 in their first twelve rows.
"""

ARITHMETIC_SHAPES:dict[int, tuple[str, str]] = {
    0x4: ("a,d", "a,d+x"),
    0x5: ("a,!a", "a,!a+x"),
    0x6: ("a,(x)", "a,!a+y"),
    0x7: ("a,[d+x]", "a,[d]+y"),
    0x8: ("a,#i", "d,#i"),
    0x9: ("d,d", "(x),(y)"),
}
"""
The operands of those, in even rows then odd.
"""

MOVES:dict[int, tuple[str, str, str, str]] = {
    0x4: ("d,a", "d+x,a", "a,d", "a,d+x"),
    0x5: ("!a,a", "!a+x,a", "a,!a", "a,!a+x"),
    0x6: ("(x),a", "!a+y,a", "a,(x)", "a,!a+y"),
    0x7: ("[d+x],a", "[d]+y,a", "a,[d+x]", "a,[d]+y"),
}
"""
The movs of the last four rows of columns 4 to 7.
"""

LISTED:dict[int, tuple[str, str]] = {
    0x00: ("nop", ""), 0x20: ("clrp", ""), 0x40: ("setp", ""),
    0x60: ("clrc", ""), 0x80: ("setc", ""), 0xA0: ("ei", ""),
    0xC0: ("di", ""), 0xE0: ("clrv", ""),
    0x10: ("bpl", "r"), 0x30: ("bmi", "r"), 0x50: ("bvc", "r"),
    0x70: ("bvs", "r"), 0x90: ("bcc", "r"), 0xB0: ("bcs", "r"),
    0xD0: ("bne", "r"), 0xF0: ("beq", "r"),
    0xC8: ("cmp", "x,#i"), 0xD8: ("mov", "d,x"), 0xE8: ("mov", "a,#i"),
    0xF8: ("mov", "x,d"),
    0xC9: ("mov", "!a,x"), 0xD9: ("mov", "d+y,x"), 0xE9: ("mov", "x,!a"),
    0xF9: ("mov", "x,d+y"),
    0x0A: ("or1", "c,m.b"), 0x1A: ("decw", "d"), 0x2A: ("or1", "c,/m.b"),
    0x3A: ("incw", "d"), 0x4A: ("and1", "c,m.b"), 0x5A: ("cmpw", "ya,d"),
    0x6A: ("and1", "c,/m.b"), 0x7A: ("addw", "ya,d"),
    0x8A: ("eor1", "c,m.b"), 0x9A: ("subw", "ya,d"),
    0xAA: ("mov1", "c,m.b"), 0xBA: ("movw", "ya,d"),
    0xCA: ("mov1", "m.b,c"), 0xDA: ("movw", "d,ya"), 0xEA: ("not1", "m.b"),
    0xFA: ("mov", "d,d"),
    0x0B: ("asl", "d"), 0x1B: ("asl", "d+x"), 0x2B: ("rol", "d"),
    0x3B: ("rol", "d+x"), 0x4B: ("lsr", "d"), 0x5B: ("lsr", "d+x"),
    0x6B: ("ror", "d"), 0x7B: ("ror", "d+x"), 0x8B: ("dec", "d"),
    0x9B: ("dec", "d+x"), 0xAB: ("inc", "d"), 0xBB: ("inc", "d+x"),
    0xCB: ("mov", "d,y"), 0xDB: ("mov", "d+x,y"), 0xEB: ("mov", "y,d"),
    0xFB: ("mov", "y,d+x"),
    0x0C: ("asl", "!a"), 0x1C: ("asl", "a"), 0x2C: ("rol", "!a"),
    0x3C: ("rol", "a"), 0x4C: ("lsr", "!a"), 0x5C: ("lsr", "a"),
    0x6C: ("ror", "!a"), 0x7C: ("ror", "a"), 0x8C: ("dec", "!a"),
    0x9C: ("dec", "a"), 0xAC: ("inc", "!a"), 0xBC: ("inc", "a"),
    0xCC: ("mov", "!a,y"), 0xDC: ("dec", "y"), 0xEC: ("mov", "y,!a"),
    0xFC: ("inc", "y"),
    0x0D: ("push", "psw"), 0x1D: ("dec", "x"), 0x2D: ("push", "a"),
    0x3D: ("inc", "x"), 0x4D: ("push", "x"), 0x5D: ("mov", "x,a"),
    0x6D: ("push", "y"), 0x7D: ("mov", "a,x"), 0x8D: ("mov", "y,#i"),
    0x9D: ("mov", "x,sp"), 0xAD: ("cmp", "y,#i"), 0xBD: ("mov", "sp,x"),
    0xCD: ("mov", "x,#i"), 0xDD: ("mov", "a,y"), 0xED: ("notc", ""),
    0xFD: ("mov", "y,a"),
    0x0E: ("tset1", "!a"), 0x1E: ("cmp", "x,!a"), 0x2E: ("cbne", "d,r"),
    0x3E: ("cmp", "x,d"), 0x4E: ("tclr1", "!a"), 0x5E: ("cmp", "y,!a"),
    0x6E: ("dbnz", "d,r"), 0x7E: ("cmp", "y,d"), 0x8E: ("pop", "psw"),
    0x9E: ("div", "ya,x"), 0xAE: ("pop", "a"), 0xBE: ("das", "a"),
    0xCE: ("pop", "x"), 0xDE: ("cbne", "d+x,r"), 0xEE: ("pop", "y"),
    0xFE: ("dbnz", "y,r"),
    0x0F: ("brk", ""), 0x1F: ("jmp", "[!a+x]"), 0x2F: ("bra", "r"),
    0x3F: ("call", "!a"), 0x4F: ("pcall", "u"), 0x5F: ("jmp", "!a"),
    0x6F: ("ret", ""), 0x7F: ("reti", ""), 0x8F: ("mov", "d,#i"),
    0x9F: ("xcn", "a"), 0xAF: ("mov", "(x)+,a"), 0xBF: ("mov", "a,(x)+"),
    0xCF: ("mul", "ya"), 0xDF: ("daa", "a"), 0xEF: ("sleep", ""),
    0xFF: ("stop", ""),
}
"""
Every opcode that is not in a column made by a rule, by its number.
"""

BRANCHES:frozenset[str] = frozenset((
    "bpl", "bmi", "bvc", "bvs", "bcc", "bcs", "bne", "beq",
    "bbs", "bbc", "cbne", "dbnz",
))
"""
The mnemonics that go to their target or on.
"""

CALLS:frozenset[str] = frozenset(("call", "pcall", "tcall", "brk"))
"""
The mnemonics that hand over and are expected back.
"""

ENDS:frozenset[str] = frozenset(("ret", "reti", "sleep", "stop"))
"""
The mnemonics after which nothing of the function follows: sleep and
stop wait for what never comes on the SNES.
"""


def _flow_of(mnemonic:str, operands:tuple[str, ...]) -> Flow:
    """
    Say where an opcode may go.

    Args:
        mnemonic: its name
        operands: its operands

    Returns:
        where
    """
    ret:Flow = Flow.NEXT

    if (mnemonic in BRANCHES):
        ret = Flow.BRANCH
    elif (mnemonic in CALLS):
        ret = Flow.CALL
    elif (mnemonic in ENDS):
        ret = Flow.END
    elif ((mnemonic == "jmp") and (operands == ("[!a+x]",))):
        ret = Flow.INDIRECT
    elif (mnemonic in ("jmp", "bra")):
        ret = Flow.JUMP

    return ret


def _written(opcode:int) -> tuple[str, str, int|None]:
    """
    Work out how one opcode is written, by its row and column.

    Args:
        opcode: the opcode

    Returns:
        its mnemonic, its operands as text, and the number it holds
    """
    row:int = opcode >> 4
    column:int = opcode & 0xF
    mnemonic:str = ""
    shape:str = ""
    number:int|None = None

    if (opcode in LISTED):
        mnemonic, shape = LISTED[opcode]
    elif (column == 0x1):
        mnemonic, shape, number = ("tcall", "n", row)
    elif (column == 0x2):
        mnemonic, shape, number = (("set1", "clr1")[row & 1], "d.n", row >> 1)
    elif (column == 0x3):
        mnemonic, shape, number = (("bbs", "bbc")[row & 1], "d.n,r", row >> 1)
    elif (row < 0xC):
        mnemonic = ARITHMETIC[row]
        shape = ARITHMETIC_SHAPES[column][row & 1]
    else:
        mnemonic = "mov"
        shape = MOVES[column][row - 0xC]

    ret:tuple[str, str, int|None] = (mnemonic, shape, number)

    return ret


def make_table() -> tuple[Definition, ...]:
    """
    Make the definition of every opcode, in order.

    Returns:
        all 256
    """
    made:list[Definition] = []

    for opcode in range(0x100):
        mnemonic, shape, number = _written(opcode)
        operands:tuple[str, ...] = ()

        if (shape != ""):
            operands = tuple(shape.split(","))

        made.append(Definition(
            opcode=opcode,
            mnemonic=mnemonic,
            operands=operands,
            number=number,
            flow=_flow_of(mnemonic, operands),
        ))

    ret:tuple[Definition, ...] = tuple(made)

    return ret


TABLE:tuple[Definition, ...] = make_table()
"""
Every opcode, by its number.
"""
