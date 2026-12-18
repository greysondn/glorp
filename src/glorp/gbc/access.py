"""
How a translated Game Boy program reaches memory on the SNES (M7c, step 11).
Every access is of one class, which says what it takes:

| Class | Game Boy addresses | On the SNES |
|---|---|---|
| wram, oam, hram, ie, ... | C000-DFFF, FE00-FEFF, FF80-FFFF | bank 0x7E |
| echo | E000-FDFF | the work RAM it shows |
| rom | 0000-7FFF | `gb_read_rom`, `gb_write_rom` |
| vram, sram | 8000-9FFF, A000-BFFF | `gb_read_vram` and so on |
| io | FF00-FF7F | `gb_read_lcdc`, `gb_write_lcdc`, one per register |

The bank 0x7E is where the data bank register points. ROM is a routine
because the cartridge is in the image at its banks and a write is the
mapper's; a register has a routine of its own, named by the register, or by
its address where it has no name.

An access is **exact** when its address is known, and its class is then the
address's: the first row is a plain load or store, the others a call. It
is **dynamic** when it is through a pair or the register c, and the pair
may point anywhere. A dynamic access tests the high byte of the pair, and
where it is from 0xC0 to 0xFE does a plain indirect load or store (echo
RAM through a pair is plain memory, not a mirror); any other goes to
`gb_read_hl`, or the pair's own, or `gb_read_c` for 0xFF00 plus c, and the
routine does the rest.

The routines are the program's to supply, in the map, by name. A name with
no routine is an error where the program is built, so that no access goes
where nobody said. Their way of being called:

- the byte read or written is in A, so a read returns it there;
- a pair's routine finds the address in the pair, in the direct page, as it
  is kept; a routine for ROM, video RAM or cartridge RAM finds it in the two
  bytes at `ADDRESS`; the register's routines need no address;
- they may spoil X and the flags and nothing else: not Y, not the direct
  page register, the data bank, or A where they are written to.

The data bank register is 0x7E and the direct page register is 0 while
translated code runs.

Everything that reaches here keeps the flags: a read or write may be told
to keep them, which brackets it in php and plp, and is left out where
nothing reads the flags afterwards.
"""

from glorp.gbc import (
    emit,
    memory,
)
from glorp.lexparse.ast import (
    ASTLabel,
    ASTNode,
)

PLACES:list[tuple[int, int, str]] = [
    (0x0000, 0x8000, "rom"),
    (0x8000, 0xA000, "vram"),
    (0xA000, 0xC000, "sram"),
    (0xC000, 0xE000, "wram"),
    (0xE000, 0xFE00, "echo"),
    (0xFE00, 0xFEA0, "oam"),
    (0xFEA0, 0xFF00, "unusable"),
    (0xFF00, 0xFF80, "io"),
    (0xFF80, 0xFFFF, "hram"),
    (0xFFFF, 0x10000, "ie"),
]
"""
Each class of address, with where it starts and ends (the end not in it).
"""

DIRECT:frozenset[str] = frozenset(
    ("wram", "oam", "unusable", "hram", "ie")
)
"""
The classes that are bank 0x7E at the same offset.
"""

ECHO_OFFSET:int = 0x2000
"""
How far below echo RAM the work RAM it shows is.
"""

ADDRESS:int = 9
"""
The direct page offset of the two bytes that hold an address for the
routines of rom, vram and sram.
"""

FAST_START:int = 0xC0
"""
The first high byte of a pointer that is plain memory.
"""

FAST_END:int = 0xFF
"""
The first high byte after it.
"""

HIGH_PAGE_FAST:int = 0x80
"""
The lowest c, at 0xFF00 plus c, that is plain memory.
"""

C_OFFSET:int = 0
"""
Where the register c is in the direct page.
"""

NAMES:dict[int, str] = {}
"""
Each hardware register's name, in lowercase, by its address.
"""

for _name, _address in {
    **memory.REGISTERS,
    **memory.COLOR_REGISTERS,
}.items():
    NAMES[_address] = _name.lower()


def class_of(address:int) -> str:
    """
    Say which class an address of the Game Boy is.

    Args:
        address: the address, from 0 to 0xFFFF

    Returns:
        the class's name: echo is its own, and is the work RAM it shows

    Raises:
        ValueError: when it is not on the bus
    """
    ret:str = ""

    for start, end, name in PLACES:
        if (start <= address < end):
            ret = name

    if (ret == ""):
        raise ValueError(f"{address:#x} is not an address of the Game Boy")

    return ret


def register_name(address:int) -> str:
    """
    Name a hardware register for its routines.

    Args:
        address: its address, 0xFF00 to 0xFF7F

    Returns:
        its name, or its address in lowercase hex where it has none
    """
    ret:str = NAMES.get(address, f"{address:04x}")

    return ret


def kept(nodes:list[ASTNode], keep:bool) -> list[ASTNode]:
    """
    Keep the flags across a sequence that spoils them.

    Args:
        nodes: the sequence
        keep: whether anything reads them

    Returns:
        the sequence, in php and plp if they are kept
    """
    ret:list[ASTNode] = nodes

    if (keep):
        ret = [emit.instruction("php"), *nodes, *emit.pull_flags()]

    return ret


def _with_address(address:int, then:list[ASTNode]) -> list[ASTNode]:
    """
    Put an address where the routines of rom, vram and sram look for it.

    Args:
        address: the Game Boy address
        then: what follows

    Returns:
        the sequence, which uses X
    """
    ret:list[ASTNode] = [
        emit.instruction("ldx", emit.immediate(address & 0xFF)),
        emit.instruction("stx", emit.direct(ADDRESS)),
        emit.instruction("ldx", emit.immediate(address >> 8)),
        emit.instruction("stx", emit.direct(ADDRESS + 1)),
        *then,
    ]

    return ret


def read_exact(address:int, keep:bool) -> list[ASTNode]:
    """
    Read the byte at a known address into A.

    Args:
        address: the Game Boy address
        keep: whether to keep the flags

    Returns:
        the sequence, which spoils X (and the flags unless kept)
    """
    where:int = address

    if (class_of(address) == "echo"):
        where = address - ECHO_OFFSET

    name:str = class_of(where)
    ret:list[ASTNode]

    if (name in DIRECT):
        ret = [emit.instruction("lda", emit.absolute(where))]
    elif (name == "io"):
        ret = [*emit.call(f"gb_read_{register_name(where)}")]
    else:
        ret = _with_address(where, [*emit.call(f"gb_read_{name}")])

    return kept(ret, keep)


def write_exact(address:int, keep:bool) -> list[ASTNode]:
    """
    Write A to a known address.

    Args:
        address: the Game Boy address
        keep: whether to keep the flags

    Returns:
        the sequence, which spoils X, and the flags unless kept
    """
    where:int = address

    if (class_of(address) == "echo"):
        where = address - ECHO_OFFSET

    name:str = class_of(where)
    ret:list[ASTNode]

    if (name in DIRECT):
        ret = [emit.instruction("sta", emit.absolute(where))]
    elif (name == "io"):
        ret = kept([*emit.call(f"gb_write_{register_name(where)}")], keep)
    else:
        ret = kept(
            _with_address(where, [*emit.call(f"gb_write_{name}")]),
            keep,
        )

    return ret


def _guarded(
    pair_offset:int,
    tag:str,
    fast:list[ASTNode],
    routine:str,
) -> list[ASTNode]:
    """
    Do one thing if a pair points into plain memory, and call a routine
    if it does not.

    Args:
        pair_offset: where the pair's low byte is in the direct page
        tag: the start of the names for its labels
        fast:  what is done for plain memory
        routine: the routine's name for any other

    Returns:
        the sequence, which spoils X and the flags
    """
    slow:str = f"{tag}_slow"
    done:str = f"{tag}_done"
    ret:list[ASTNode] = [
        emit.instruction("ldx", emit.direct(pair_offset + 1)),
        emit.instruction("cpx", emit.immediate(FAST_START)),
        emit.branch("bcc", slow),
        emit.instruction("cpx", emit.immediate(FAST_END)),
        emit.branch("bcs", slow),
        *fast,
        emit.branch("bra", done),
        ASTLabel(slow),
        *emit.call(routine),
        ASTLabel(done),
    ]

    return ret


def read_pointer(
    pair:str,
    pair_offset:int,
    tag:str,
    keep:bool,
) -> list[ASTNode]:
    """
    Read the byte a pair points to into A.

    Args:
        pair: bc, de or hl
        pair_offset: where its low byte is in the direct page
        tag: the start of the names for its labels
        keep: whether to keep the flags

    Returns:
        the sequence, which spoils X
    """
    ret:list[ASTNode] = kept(_guarded(
        pair_offset,
        tag,
        [emit.instruction("lda", emit.indirect(pair_offset))],
        f"gb_read_{pair}",
    ), keep)

    return ret


def write_pointer(
    pair:str,
    pair_offset:int,
    tag:str,
    keep:bool,
) -> list[ASTNode]:
    """
    Write A to the byte a pair points to.

    Args:
        pair: bc, de or hl
        pair_offset: where its low byte is in the direct page
        tag: the start of the names for its labels
        keep: whether to keep the flags

    Returns:
        the sequence, which spoils X
    """
    ret:list[ASTNode] = kept(_guarded(
        pair_offset,
        tag,
        [emit.instruction("sta", emit.indirect(pair_offset))],
        f"gb_write_{pair}",
    ), keep)

    return ret


def _high_page(tag:str, fast:ASTNode, routine:str) -> list[ASTNode]:
    """
    Do one thing for 0xFF00 plus c where it is plain memory, and call a
    routine for any other.

    Args:
        tag: the start of the names for the labels
        fast: what is done for plain memory
        routine: the routine's name for any other

    Returns:
        the sequence, which spoils X and the flags
    """
    slow:str = f"{tag}_slow"
    done:str = f"{tag}_done"
    ret:list[ASTNode] = [
        emit.instruction("ldx", emit.direct(C_OFFSET)),
        emit.instruction("cpx", emit.immediate(HIGH_PAGE_FAST)),
        emit.branch("bcc", slow),
        fast,
        emit.branch("bra", done),
        ASTLabel(slow),
        *emit.call(routine),
        ASTLabel(done),
    ]

    return ret


def read_c(tag:str, keep:bool) -> list[ASTNode]:
    """
    Read the byte at 0xFF00 plus c into A.

    Args:
        tag: the start of the names for the labels
        keep: whether to keep the flags

    Returns:
        the sequence, which spoils X
    """
    ret:list[ASTNode] = kept(_high_page(
        tag,
        emit.instruction("lda", emit.absolute_x(0xFF00)),
        "gb_read_c",
    ), keep)

    return ret


def write_c(tag:str, keep:bool) -> list[ASTNode]:
    """
    Write A to 0xFF00 plus c.

    Args:
        tag: the start of the names for the labels
        keep: whether to keep the flags

    Returns:
        the sequence, which spoils X
    """
    ret:list[ASTNode] = kept(_high_page(
        tag,
        emit.instruction("sta", emit.absolute_x(0xFF00)),
        "gb_write_c",
    ), keep)

    return ret
