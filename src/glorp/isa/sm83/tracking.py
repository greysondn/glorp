"""
What the SM83's reader knows as code goes on: the ROM bank switched in at
0x4000, and the byte values the registers hold when a load of a constant
made them known. The registers are followed only so that a write to the
board's ROM bank register can be told from any other store: a program
switches banks with `ld a,2` and `ld (0x2000),a`, and neither the number nor
the address is in the store.

Only what the code makes plain is followed: loads of constants, copies
between registers, `xor a` and the steps of inc and dec. Anything else that
writes a register makes it unknown, and a call makes every register unknown,
since what it does is not read here. The bank is kept over a call, as a
routine that switches banks is taken to put back the one it found; where one
does not, an `assume` after the call says which. A store through an
address that is not known is not told from a store to RAM, and a name where
the address was (a label at the register's address) hides the number, so
both leave the bank as it was; an `assume` says the bank when they matter.
"""

from typing import (
    NamedTuple,
    Optional,
)

from glorp.contract import Effects
from glorp.gbc import mappers
from glorp.isa.sm83 import effects
from glorp.lexparse.ast import (
    ASTInstruction,
    ASTNode,
    ASTNumber,
    ASTOperand,
    ASTRegister,
)

BYTE:int = 0x100
"""
How many values a byte has.
"""

ROM_END:int = 0x8000
"""
Where ROM ends on the bus: a store below it goes to the board.
"""

PAIRS:dict[str, tuple[str, str]] = {
    "bc": ("b", "c"),
    "de": ("d", "e"),
    "hl": ("h", "l"),
}
"""
Each register pair and its halves, high first.
"""

POINTERS:dict[str, str] = {
    "at_hl": "hl",
    "at_hl_increment": "hl",
    "at_hl_decrement": "hl",
    "at_bc": "bc",
    "at_de": "de",
}
"""
Each operand that is memory, and the pair that holds where.
"""


class State(NamedTuple):
    """
    What is known as an instruction is reached.

    Attributes:
        rom_bank: the ROM bank switched in at 0x4000, as a number, or None
                  when it is not known. Code in a switched bank is in that
                  bank whatever this says.
        known: the registers whose byte is known, each with it, by name
               and in name order
    """

    rom_bank:int|None
    known:tuple[tuple[str, int], ...] = ()


UNKNOWN:State = State(None)
"""
The state where nothing is known.
"""


class Board(NamedTuple):
    """
    The cartridge's board, as far as its bank register goes.

    Attributes:
        mapper: its mapper, or None for a board that does not switch
        rom_banks: how many 16 KB ROM banks it has
    """

    mapper:Optional[mappers.Mapper]
    rom_banks:int


NO_BOARD:Board = Board(None, 0)
"""
A board that is not known, so no store is a bank switch.
"""


def joined(first:State, second:State) -> State:
    """
    Keep what two ways in agree on.

    Args:
        first: one way's state
        second: the other's

    Returns:
        the bank and each register's byte where both say the same
    """
    bank:int|None = None
    held:list[tuple[str, int]] = []
    other:set[tuple[str, int]] = set(second.known)

    if (first.rom_bank == second.rom_bank):
        bank = first.rom_bank

    for pair in first.known:
        if (pair in other):
            held.append(pair)

    ret:State = State(bank, tuple(held))

    return ret


def after(
    node:ASTInstruction,
    state:State,
    board:Board,
    is_call:bool,
    wrote:frozenset[str],
) -> State:
    """
    Say what an instruction leaves known.

    Args:
        node: the instruction, which is none of the assume
        state: what reached it
        board: the cartridge's board
        is_call: whether it is a call or an rst
        wrote: the registers and flags it writes

    Returns:
        the state after it
    """
    ret:State = state

    if (board.mapper is not None):
        if (is_call):
            ret = State(state.rom_bank)
        else:
            known:dict[str, int] = dict(state.known)
            bank:int|None = state.rom_bank
            bank = _switched(node, known, board, bank)
            _executed(node, known, wrote)
            ret = State(bank, tuple(sorted(known.items())))

    return ret


def _executed(
    node:ASTInstruction,
    known:dict[str, int],
    wrote:frozenset[str],
) -> None:
    """
    Update the registers known for what an instruction does to them.

    Args:
        node: the instruction
        known: each register's byte, changed in place
        wrote: the registers and flags it writes
    """
    mnemonic:str = node.mnemonic
    operands:list[ASTNode] = node.operands
    made:dict[str, int] = {}

    if ((mnemonic == "ld") and (len(operands) == 2)):
        made = _loaded(operands[0], operands[1], known)
    elif ((mnemonic in ("inc", "dec")) and (len(operands) == 1)):
        step:int = 1

        if (mnemonic == "dec"):
            step = -1

        made = _stepped(operands[0], step, known)
    elif (
        (mnemonic == "xor") and
        (_name_of(operands[0]) == "a") and
        (_name_of(operands[-1]) == "a")
    ):
        made = {"a": 0}

    for name in wrote:
        known.pop(name, None)

    known.update(made)


def _name_of(written:ASTNode) -> str|None:
    """
    Name a register operand.

    Args:
        written: an operand

    Returns:
        the register's name, or None for any other
    """
    ret:str|None = None

    if (isinstance(written, ASTRegister)):
        ret = written.name

    return ret


def _number_of(written:ASTNode, kind:str) -> int|None:
    """
    Read a constant an operand holds.

    Args:
        written: an operand
        kind: imm or absolute

    Returns:
        the number it holds, or None for an operand of another kind
    """
    ret:int|None = None

    if (
        (isinstance(written, ASTOperand)) and
        (written.kind == kind) and
        (len(written.values) > 0) and
        (isinstance(written.values[0], ASTNumber))
    ):
        ret = written.values[0].value

    return ret


def _value_of(written:ASTNode, known:dict[str, int]) -> int|None:
    """
    Say what byte an operand has, where it is a constant or a register
    known.

    Args:
        written: the operand
        known: each register's byte

    Returns:
        the byte, or None when it is not known
    """
    ret:int|None = None
    name:str|None = _name_of(written)

    if (name is None):
        ret = _number_of(written, "imm")
    elif (name in known):
        ret = known[name]

    return ret


def _pair_value(name:str, known:dict[str, int]) -> int|None:
    """
    Say what a register pair holds.

    Args:
        name: bc, de or hl
        known: each register's byte

    Returns:
        the 16 bit number, or None when either half is not known
    """
    ret:int|None = None
    high, low = PAIRS[name]

    if ((high in known) and (low in known)):
        ret = (known[high] * BYTE) + known[low]

    return ret


def _loaded(
    target:ASTNode,
    source:ASTNode,
    known:dict[str, int],
) -> dict[str, int]:
    """
    Say what a load makes known.

    Args:
        target: where it loads
        source: what it loads
        known: each register's byte

    Returns:
        the registers whose byte it makes known, with it
    """
    ret:dict[str, int] = {}
    name:str|None = _name_of(target)
    value:int|None = _value_of(source, known)

    if ((name in PAIRS) and (isinstance(source, ASTOperand))):
        number:int|None = _number_of(source, "imm")

        if ((number is not None) and (source.width == 16)):
            high, low = PAIRS[name]
            ret = {high: number // BYTE, low: number % BYTE}
    elif ((name is not None) and (name != "sp") and (name not in PAIRS)):
        if (value is not None):
            ret = {name: value}

    return ret


def _stepped(
    target:ASTNode,
    step:int,
    known:dict[str, int],
) -> dict[str, int]:
    """
    Say what inc or dec makes known.

    Args:
        target: the register
        step: 1 or -1
        known: each register's byte

    Returns:
        the register's new byte, or a pair's, where they were known
    """
    ret:dict[str, int] = {}
    name:str|None = _name_of(target)

    if ((name in known) and (name not in PAIRS)):
        ret = {name: (known[name] + step) % BYTE}
    elif (name in PAIRS):
        whole:int|None = _pair_value(name, known)

        if (whole is not None):
            ret = _split_pair(name, whole + step)

    return ret


def _split_pair(name:str, whole:int) -> dict[str, int]:
    """
    Make a pair's number into its halves.

    Args:
        name: bc, de or hl
        whole: the number, which wraps at 16 bits

    Returns:
        the halves by name
    """
    high, low = PAIRS[name]
    number:int = whole % (BYTE * BYTE)
    ret:dict[str, int] = {high: number // BYTE, low: number % BYTE}

    return ret


def _switched(
    node:ASTInstruction,
    known:dict[str, int],
    board:Board,
    bank:int|None,
) -> int|None:
    """
    Say which bank shows after an instruction, which is the same unless it
    stores to the board's ROM bank register.

    Args:
        node: the instruction
        known: each register's byte, before it
        board: the cartridge's board
        bank: the bank that showed before

    Returns:
        the bank that shows after
    """
    ret:int|None = bank
    stored:tuple[int, int|None]|None = _store_of(node, known)

    if (stored is not None):
        address, value = stored

        if (address < ROM_END):
            selects, chosen = mappers.select(
                board.mapper,
                board.rom_banks,
                address,
                value,
                bank,
            )

            if (selects):
                ret = chosen

    return ret


def _store_of(
    node:ASTInstruction,
    known:dict[str, int],
) -> tuple[int, int|None]|None:
    """
    Find where an instruction stores a byte and what, as far as known.

    Args:
        node: the instruction
        known: each register's byte

    Returns:
        the address and the byte (None where not known), or None when the
        instruction is no store of a byte or its address is not known
    """
    ret:tuple[int, int|None]|None = None

    if ((node.mnemonic == "ld") and (len(node.operands) == 2)):
        target, source = node.operands
        address:int|None = None

        if (isinstance(target, ASTOperand)):
            if (target.kind == "absolute"):
                address = _number_of(target, "absolute")
            elif (target.kind in POINTERS):
                address = _pair_value(POINTERS[target.kind], known)

        if (address is not None):
            ret = (address, _value_of(source, known))

    return ret
