"""
Everything a translated Game Boy program runs on, as one list (M7c, step 13).

Each module of this package makes the routines of one part of the machine:
the boot and the vertical blank, the picture's registers and its flush, the
sprites, the border, the pad, the other registers, the sound's, the
cartridge's banks and the pointer accesses. A program needs all of them
together, in one bank, since each jumps to the others and a `jmp` stays in
its bank. This puts them in one place and lays them out.
"""

from collections.abc import Sequence

from glorp import layout as layout_module
from glorp.address import Address
from glorp.gbc import (
    border,
    emit,
    boot,
    cartridge,
    flush,
    ioports,
    picture,
    pointer,
    sound,
    sprites,
    upload,
    vram,
)
from glorp.lexparse.ast import ASTFunctionDef
from glorp.snes.platform import Platform

FAULT_NAME:str = "gb_fault"
"""
What every interrupt that should never come goes to.
"""

FACTS:dict[str, int] = {"m": 1, "x": 1}
"""
What is known where a routine is entered: bytes for registers.
"""

NATIVE_FACTS:dict[str, int] = {"e": 0}
"""
What is known at the vertical blank, which is entered in native mode.
"""

RESET_FACTS:dict[str, int] = {"e": 1}
"""
What is known at the reset, which is entered in emulation mode.
"""


def registers() -> list[int]:
    """
    List every register address a pointer access may reach a routine of.

    Returns:
        the addresses, in order
    """
    ret:list[int] = sorted(set(ioports.provided()) | set(sound.addresses()))

    return ret


def all_functions(
    entry:str,
    board:str,
    base:int,
    blocks:int|None=None,
) -> list[ASTFunctionDef]:
    """
    Make every routine of the machine, once each.

    Args:
        entry: the name of the program's entry, which the boot ends in
        board: the cartridge's board, as `cartridge.write_rom_function`
               takes it
        base: the SNES bank the ROM file starts at
        blocks: where the sound driver's table of blocks is, or None for
                no driver

    Returns:
        the functions
    """
    ret:list[ASTFunctionDef] = [
        boot.boot_function(entry, blocks is not None),
        boot.nmi_function(),
        border.setup_function(),
        border.build_function(),
        picture.apply_function(),
        flush.tiles_function(),
        flush.maps_function(),
        flush.sprite_tiles_function(),
        sprites.clear_function(),
        sprites.build_function(),
        sprites.flush_function(),
        vram.read_function(),
        vram.write_function(),
        cartridge.read_rom_function(base),
        cartridge.write_rom_function(board),
        cartridge.read_sram_function(),
        cartridge.write_sram_function(),
        emit.routine(FAULT_NAME, [("stp",)]),
        sound.queue_function(),
        sound.irq_function(),
        *ioports.all_functions(),
        *sound.all_functions()[2:],
        *pointer.all_functions(registers()),
    ]

    if (blocks is not None):
        ret.append(upload.function(blocks))

    return ret


def entry_facts(name:str) -> dict[str, int]:
    """
    Say what is known where a routine is entered.

    Args:
        name: the routine's

    Returns:
        the facts the layout is given
    """
    ret:dict[str, int] = FACTS

    if (name == boot.BOOT_NAME):
        ret = RESET_FACTS
    elif (name in (boot.NMI_NAME, sound.IRQ_NAME)):
        ret = NATIVE_FACTS

    return ret


def sizes(
    functions:Sequence[ASTFunctionDef],
    start:int,
    extra:dict[str, Address]|None=None,
) -> list[int]:
    """
    Measure each routine, each built on its own with every name bound to
    its start.

    Args:
        functions: the routines
        start: an address in the bank they are to be laid out in
        extra: names outside the routines, and where they are

    Returns:
        each one's length in bytes
    """
    ret:list[int] = []
    target = Platform().instruction_set

    for function in functions:
        symbols:dict[str, Address] = {
            other.name: Address("snes", None, start) for other in functions
        }
        symbols.update(extra or {})
        alone = layout_module.Layout([target], symbols=symbols)
        alone.add(
            function,
            Address("snes", None, start),
            entry=entry_facts(function.name),
        )
        ret.append(len(alone.build()[0]["code"]))

    return ret


def place(
    functions:Sequence[ASTFunctionDef],
    start:int,
    extra:dict[str, Address]|None=None,
) -> tuple[layout_module.Layout, dict[str, int]]:
    """
    Lay the routines out one after another from a start, in one bank.

    Args:
        functions: the routines
        start: where the first is, in the bank all must fit in
        extra: names outside the routines, and where they are

    Returns:
        the layout, which is not built, and each routine's address

    Raises:
        ValueError: when they do not fit in the bank
    """
    lengths:list[int] = sizes(functions, start, extra)
    where:dict[str, int] = {}
    at:int = start

    for function, length in zip(functions, lengths):
        where[function.name] = at
        at += length

    if ((at - 1) >> 16 != start >> 16):
        raise ValueError(
            f"the routines take {at - start:#x} bytes from {start:#x}, " +
            "which is more than their bank holds"
        )

    symbols:dict[str, Address] = dict(extra or {})
    ret = layout_module.Layout([Platform().instruction_set], symbols=symbols)

    for function in functions:
        ret.add(
            function,
            Address("snes", None, where[function.name]),
            entry=entry_facts(function.name),
        )

    return (ret, where)
