"""
Reading and writing through a pair or through c on the SNES (M7c, step 12).

A translated access through hl, bc or de, or through 0xFF00 plus c, tests
the high byte of the address (see `access`) and does a plain load or store
where the address is work RAM, and calls a routine where it is not. These are
those routines: `gb_read_hl`, `gb_write_hl`, and the same for bc, de and c.
Each looks at the address in the pair, as it is kept in the direct page, and
goes to the routine of the address's class, which is a jump, so that the
class's routine returns to the translated code:

| High byte | Class | Goes to |
|---|---|---|
| 0x00 to 0x7F | ROM | `gb_read_rom` or `gb_write_rom` |
| 0x80 to 0x9F | video RAM | `gb_read_vram` or `gb_write_vram` |
| 0xA0 to 0xBF | the cartridge's RAM | `gb_read_sram` or `gb_write_sram` |
| 0xFF, low byte under 0x80 | a register | `gb_read_lcdc` and so on |
| 0xFF, 0x80 or more | high RAM, the interrupt enable | plain memory |

The class routines find an address in the two bytes at `access.ADDRESS`,
so the pair is copied there, keeping A for a write. A register is found by
comparing the low byte with each that has a routine: an address that has no
routine stops the processor (`stp`), so that an access nobody provided for
is seen and not done.

For c the address is 0xFF00 plus c and only a c under 0x80 comes here.

They spoil X and the flags and nothing else, as the memory model has it.
"""

from collections.abc import Iterable

from glorp.gbc import (
    access,
    emit,
    to_snes,
)
from glorp.lexparse.ast import ASTFunctionDef

PAIRS:tuple[str, ...] = ("bc", "de", "hl")
"""
The pairs that have routines.
"""

REGISTER_LOW:int = 0x80
"""
The low byte from which 0xFF00 and up is memory, not a register.
"""


def registers() -> list[int]:
    """
    Name every address with a register of the Game Boy's among 0xFF00 to
    0xFF7F, which is where the routines of the registers are looked for.

    Returns:
        the addresses, in order
    """
    ret:list[int] = sorted(
        address for address in access.NAMES
        if (0xFF00 <= address < 0xFF80)
    )

    return ret


def _chosen(addresses:Iterable[int]|None) -> list[int]:
    """
    Say which registers have routines.

    Args:
        addresses: the ones said, or None for the Game Boy's named ones

    Returns:
        them, in order
    """
    ret:list[int] = registers()

    if (addresses is not None):
        ret = sorted(addresses)

    return ret


def _class_jumps(
    direction:str,
    offset:int,
    keep_a:bool,
) -> list[emit.Step]:
    """
    Say how an address in ROM, video RAM or the cartridge's RAM goes to its
    routine, with the high byte in X.

    Args:
        direction: read or write
        offset: where the pair's low byte is
        keep_a: whether A has to arrive as it was, for a write

    Returns:
        the lines
    """
    ret:list[emit.Step] = [
        ("cpx", "imm", 0x80),
        ("bcc", "br", "rom"),
        ("cpx", "imm", 0xA0),
        ("bcc", "br", "vram"),
        ("cpx", "imm", 0xC0),
        ("bcc", "br", "sram"),
        ("cpx", "imm", 0xFF),
        ("beq", "br", "high"),
        ("stp",),
    ]

    for label, name in (("rom", "rom"), ("vram", "vram"), ("sram", "sram")):
        copy:list[emit.Step] = [
            ("lda", "dir", offset),
            ("sta", "dir", access.ADDRESS),
            ("lda", "dir", offset + 1),
            ("sta", "dir", access.ADDRESS + 1),
        ]

        if (keep_a):
            copy = [("pha",), *copy, ("pla",)]

        ret += [
            ("label", label),
            *copy,
            ("jmp", "ref", f"gb_{direction}_{name}"),
        ]

    return ret


def _registers(
    direction:str,
    low:int,
    addresses:Iterable[int],
) -> list[emit.Step]:
    """
    Say how a register is found by its low byte, which is read into X.

    Args:
        direction: read or write
        low: where the low byte is in the direct page
        addresses: the registers that have routines

    Returns:
        the lines, which end in `stp` for a low byte that has none
    """
    ret:list[emit.Step] = [("ldx", "dir", low)]

    for address in addresses:
        label:str = f"after_{address & 0xFF:02x}"
        ret += [
            ("cpx", "imm", address & 0xFF),
            ("bne", "br", label),
            ("jmp", "ref", f"gb_{direction}_{access.register_name(address)}"),
            ("label", label),
        ]

    ret.append(("stp",))

    return ret


def pair_function(
    direction:str,
    pair:str,
    addresses:Iterable[int]|None=None,
) -> ASTFunctionDef:
    """
    Make the routine for an access through a pair.

    Args:
        direction: read or write
        pair: bc, de or hl
        addresses: the registers that have routines, from 0xFF00 to
                   0xFF7F; the Game Boy's named ones where none are said

    Returns:
        the function

    Raises:
        ValueError: for a direction or a pair there is not
    """
    if (direction not in ("read", "write")):
        raise ValueError(f"{direction} is not read or write")

    if (pair not in PAIRS):
        raise ValueError(f"{pair} is not a pair with routines")

    offset:int = to_snes.PAIR_OFFSETS[pair]
    kept:list[int] = _chosen(addresses)
    plain:str = "lda" if (direction == "read") else "sta"
    ret:ASTFunctionDef = emit.routine(f"gb_{direction}_{pair}", [
        ("ldx", "dir", offset + 1),
        *_class_jumps(direction, offset, direction == "write"),
        ("label", "high"),
        ("ldx", "dir", offset),
        ("cpx", "imm", REGISTER_LOW),
        ("bcc", "br", "registers"),
        (plain, "ind", offset),
        ("rts",),
        ("label", "registers"),
        *_registers(direction, offset, kept),
    ])

    return ret


def c_function(
    direction:str,
    addresses:Iterable[int]|None=None,
) -> ASTFunctionDef:
    """
    Make the routine for an access to 0xFF00 plus c, for a c under 0x80.

    Args:
        direction: read or write
        addresses: the registers that have routines, as for a pair

    Returns:
        the function

    Raises:
        ValueError: for a direction there is not
    """
    if (direction not in ("read", "write")):
        raise ValueError(f"{direction} is not read or write")

    kept:list[int] = _chosen(addresses)
    ret:ASTFunctionDef = emit.routine(
        f"gb_{direction}_c",
        _registers(direction, access.C_OFFSET, kept),
    )

    return ret


def all_functions(
    addresses:Iterable[int]|None=None,
) -> list[ASTFunctionDef]:
    """
    Make every routine: both directions of the three pairs and of c.

    Args:
        addresses: the registers that have routines

    Returns:
        the functions
    """
    ret:list[ASTFunctionDef] = []

    for direction in ("read", "write"):
        for pair in PAIRS:
            ret.append(pair_function(direction, pair, addresses))

        ret.append(c_function(direction, addresses))

    return ret
