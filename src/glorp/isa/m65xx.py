"""
Pieces shared by the 6502 family: the NES's 2A03 and the SNES's 65816.

Both write their tables as text, one operation to a line, which is parsed
here into the shared Operation records.
"""

from enum import Enum

from .base import Operation


class AddressMode(Enum):
    """
    The addressing modes of the 6502 family.

    The 6502 calls "direct page" zero page, and means the same thing: a one
    byte address into the first 256 bytes of memory. On the 65816 the direct
    page can be moved by the D register, which is why the longer name is used
    here.
    """

    IMPLIED = "implied"
    ACCUMULATOR = "accumulator"
    IMMEDIATE = "immediate"
    IMMEDIATE_BY_M = "immediate, as wide as the accumulator"
    IMMEDIATE_BY_X = "immediate, as wide as the index registers"
    DIRECT_PAGE = "direct page"
    DIRECT_PAGE_INDEXED_BY_X = "direct page indexed by x"
    DIRECT_PAGE_INDEXED_BY_Y = "direct page indexed by y"
    ABSOLUTE = "absolute"
    ABSOLUTE_INDEXED_BY_X = "absolute indexed by x"
    ABSOLUTE_INDEXED_BY_Y = "absolute indexed by y"
    ABSOLUTE_LONG = "absolute long"
    ABSOLUTE_LONG_INDEXED_BY_X = "absolute long indexed by x"
    ABSOLUTE_INDIRECT = "absolute indirect"
    ABSOLUTE_INDEXED_INDIRECT_BY_X = "absolute indexed indirect by x"
    ABSOLUTE_INDIRECT_LONG = "absolute indirect long"
    DIRECT_PAGE_INDEXED_INDIRECT_BY_X = "direct page indexed indirect by x"
    DIRECT_PAGE_INDIRECT = "direct page indirect"
    DIRECT_PAGE_INDIRECT_INDEXED_BY_Y = "direct page indirect indexed by y"
    DIRECT_PAGE_INDIRECT_LONG = "direct page indirect long"
    DIRECT_PAGE_INDIRECT_LONG_INDEXED_BY_Y = (
        "direct page indirect long indexed by y"
    )
    RELATIVE = "relative"
    RELATIVE_LONG = "relative long"
    STACK_RELATIVE = "stack relative"
    STACK_RELATIVE_INDIRECT_INDEXED_BY_Y = (
        "stack relative indirect indexed by y"
    )
    BLOCK_MOVE = "block move"


MODE_BY_CODE:dict[str, AddressMode] = {
    "imp":   AddressMode.IMPLIED,
    "acc":   AddressMode.ACCUMULATOR,
    "imm":   AddressMode.IMMEDIATE,
    "immm":  AddressMode.IMMEDIATE_BY_M,
    "immx":  AddressMode.IMMEDIATE_BY_X,
    "dp":    AddressMode.DIRECT_PAGE,
    "dpx":   AddressMode.DIRECT_PAGE_INDEXED_BY_X,
    "dpy":   AddressMode.DIRECT_PAGE_INDEXED_BY_Y,
    "abs":   AddressMode.ABSOLUTE,
    "absx":  AddressMode.ABSOLUTE_INDEXED_BY_X,
    "absy":  AddressMode.ABSOLUTE_INDEXED_BY_Y,
    "long":  AddressMode.ABSOLUTE_LONG,
    "longx": AddressMode.ABSOLUTE_LONG_INDEXED_BY_X,
    "ind":   AddressMode.ABSOLUTE_INDIRECT,
    "absix": AddressMode.ABSOLUTE_INDEXED_INDIRECT_BY_X,
    "absil": AddressMode.ABSOLUTE_INDIRECT_LONG,
    "indx":  AddressMode.DIRECT_PAGE_INDEXED_INDIRECT_BY_X,
    "indd":  AddressMode.DIRECT_PAGE_INDIRECT,
    "indy":  AddressMode.DIRECT_PAGE_INDIRECT_INDEXED_BY_Y,
    "indl":  AddressMode.DIRECT_PAGE_INDIRECT_LONG,
    "indly": AddressMode.DIRECT_PAGE_INDIRECT_LONG_INDEXED_BY_Y,
    "rel":   AddressMode.RELATIVE,
    "rell":  AddressMode.RELATIVE_LONG,
    "sr":    AddressMode.STACK_RELATIVE,
    "sry":   AddressMode.STACK_RELATIVE_INDIRECT_INDEXED_BY_Y,
    "blk":   AddressMode.BLOCK_MOVE,
}
"""
The short names the text tables use for each mode.
"""

LENGTH_BY_MODE:dict[AddressMode, int] = {
    AddressMode.IMPLIED: 1,
    AddressMode.ACCUMULATOR: 1,
    AddressMode.IMMEDIATE: 2,
    AddressMode.IMMEDIATE_BY_M: 2,
    AddressMode.IMMEDIATE_BY_X: 2,
    AddressMode.DIRECT_PAGE: 2,
    AddressMode.DIRECT_PAGE_INDEXED_BY_X: 2,
    AddressMode.DIRECT_PAGE_INDEXED_BY_Y: 2,
    AddressMode.ABSOLUTE: 3,
    AddressMode.ABSOLUTE_INDEXED_BY_X: 3,
    AddressMode.ABSOLUTE_INDEXED_BY_Y: 3,
    AddressMode.ABSOLUTE_LONG: 4,
    AddressMode.ABSOLUTE_LONG_INDEXED_BY_X: 4,
    AddressMode.ABSOLUTE_INDIRECT: 3,
    AddressMode.ABSOLUTE_INDEXED_INDIRECT_BY_X: 3,
    AddressMode.ABSOLUTE_INDIRECT_LONG: 3,
    AddressMode.DIRECT_PAGE_INDEXED_INDIRECT_BY_X: 2,
    AddressMode.DIRECT_PAGE_INDIRECT: 2,
    AddressMode.DIRECT_PAGE_INDIRECT_INDEXED_BY_Y: 2,
    AddressMode.DIRECT_PAGE_INDIRECT_LONG: 2,
    AddressMode.DIRECT_PAGE_INDIRECT_LONG_INDEXED_BY_Y: 2,
    AddressMode.RELATIVE: 2,
    AddressMode.RELATIVE_LONG: 3,
    AddressMode.STACK_RELATIVE: 2,
    AddressMode.STACK_RELATIVE_INDIRECT_INDEXED_BY_Y: 2,
    AddressMode.BLOCK_MOVE: 3,
}
"""
Bytes an instruction takes in each mode, opcode included. The two modes whose
width follows a processor flag are given their narrow width.
"""

OPERANDS_BY_MODE:dict[AddressMode, str] = {
    AddressMode.IMPLIED: "",
    AddressMode.ACCUMULATOR: "a",
    AddressMode.IMMEDIATE: "#i",
    AddressMode.IMMEDIATE_BY_M: "#i",
    AddressMode.IMMEDIATE_BY_X: "#i",
    AddressMode.DIRECT_PAGE: "d",
    AddressMode.DIRECT_PAGE_INDEXED_BY_X: "d,x",
    AddressMode.DIRECT_PAGE_INDEXED_BY_Y: "d,y",
    AddressMode.ABSOLUTE: "a",
    AddressMode.ABSOLUTE_INDEXED_BY_X: "a,x",
    AddressMode.ABSOLUTE_INDEXED_BY_Y: "a,y",
    AddressMode.ABSOLUTE_LONG: "al",
    AddressMode.ABSOLUTE_LONG_INDEXED_BY_X: "al,x",
    AddressMode.ABSOLUTE_INDIRECT: "(a)",
    AddressMode.ABSOLUTE_INDEXED_INDIRECT_BY_X: "(a,x)",
    AddressMode.ABSOLUTE_INDIRECT_LONG: "[a]",
    AddressMode.DIRECT_PAGE_INDEXED_INDIRECT_BY_X: "(d,x)",
    AddressMode.DIRECT_PAGE_INDIRECT: "(d)",
    AddressMode.DIRECT_PAGE_INDIRECT_INDEXED_BY_Y: "(d),y",
    AddressMode.DIRECT_PAGE_INDIRECT_LONG: "[d]",
    AddressMode.DIRECT_PAGE_INDIRECT_LONG_INDEXED_BY_Y: "[d],y",
    AddressMode.RELATIVE: "r",
    AddressMode.RELATIVE_LONG: "rl",
    AddressMode.STACK_RELATIVE: "o,s",
    AddressMode.STACK_RELATIVE_INDIRECT_INDEXED_BY_Y: "(o,s),y",
    AddressMode.BLOCK_MOVE: "s,d",
}
"""
The operand as assembly source writes it, for each mode. The accumulator
operand is written "a"; where it is left off, the instruction is implied.
"""


def parse_table(text:str, *, has_cycles:bool) -> list[Operation]:
    """
    Parse a text table of operations into records.

    A line is "opcode mnemonic mode" with the opcode in hex and the mode as
    one of the short names in MODE_BY_CODE. When has_cycles is set, a fourth
    column gives the cycles: a number, with "+" after it when a page crossing
    adds one, or "b" after it for a branch, which takes one more when it is
    taken. Blank lines and lines starting with "#" are skipped.

    Args:
        text: the table
        has_cycles: whether each line has a fourth column

    Returns:
        the operations, sorted by opcode

    Raises:
        ValueError: when a line is not shaped as above
    """
    ret:list[Operation] = []

    for line in text.split("\n"):
        fields:list[str] = line.split()

        if ((len(fields) > 0) and (not fields[0].startswith("#"))):
            ret.append(_parse_line(fields, has_cycles))

    ret.sort(key=_opcode_of)

    return ret


def _opcode_of(operation:Operation) -> int:
    """
    Give an operation's opcode, for sorting.

    Args:
        operation: the operation

    Returns:
        its opcode
    """
    ret:int = operation["opcode"]

    return ret


def _parse_line(fields:list[str], has_cycles:bool) -> Operation:
    """
    Parse one line of a text table that has been split into fields.

    Args:
        fields: the line's columns
        has_cycles: whether there is a fourth column

    Returns:
        the operation

    Raises:
        ValueError: when the line has the wrong number of columns or names
                    a mode that does not exist
    """
    expected:int = 3

    if (has_cycles):
        expected = 4

    if (len(fields) != expected):
        raise ValueError(f"Expected {expected} columns in: {fields}")

    if (fields[2] not in MODE_BY_CODE):
        raise ValueError(f"Unknown mode in: {fields}")

    mode:AddressMode = MODE_BY_CODE[fields[2]]

    ret:Operation = {
        "opcode": int(fields[0], 16),
        "mnemonic": fields[1],
        "mode": mode,
        "operands": OPERANDS_BY_MODE[mode],
        "length": LENGTH_BY_MODE[mode],
    }

    if (has_cycles):
        _add_cycles(ret, fields[3])

    return ret


def _add_cycles(operation:Operation, text:str) -> None:
    """
    Fill in the cycle fields of an operation from a table's cycle column.

    Args:
        operation: the operation to fill in
        text: the column, such as "4", "4+" or "2b"
    """
    if (text.endswith("+")):
        operation["cycles"] = int(text[:-1])
        operation["adds_page_cycle"] = True
    elif (text.endswith("b")):
        operation["cycles"] = int(text[:-1])
        operation["cycles_taken"] = int(text[:-1]) + 1
    else:
        operation["cycles"] = int(text)
