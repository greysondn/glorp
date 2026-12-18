"""
Making the SNES image of a Game Boy program (M7c, step 13): the machine's
routines and the translated program in bank 0xC0, the sound driver's table
and blocks in bank 0xC1, the cartridge file from bank 0xC2 on (the base the
routines are made for), and the header and the vectors at the end of bank
0xC0, as HiROM has them.

The routines and the program share the first bank because the program calls
the routines by `jsr`, which stays in its bank; so a program must fit
in what is left of it, below the header. A larger program needs the
routines once in each bank that holds code, which is not made yet.

The vectors are the reset to `gb_boot`, the native vertical blank to
`gb_nmi` and the native IRQ to `gb_irq`; every other, which should never
come, to `gb_fault`, which stops.
"""

from collections.abc import Sequence
from typing import NamedTuple

from glorp.gbc import (
    boot,
    runtime,
    sound,
)
from glorp.lexparse.ast import ASTFunctionDef
from glorp.snes import header

CODE_BANK:int = 0xC0
"""
Where the routines and the program are.
"""

DRIVER_BANK:int = 0xC1
"""
Where the sound driver's table and blocks are.
"""

BASE:int = 0xC2
"""
The bank the cartridge file starts at.
"""

BANK_SIZE:int = 0x10000
"""
The size of a bank.
"""

HEADER_AT:int = 0xFFC0
"""
Where the header is in bank 0xC0.
"""

CODE_END:int = 0xFFB0
"""
Where the code must end, before the space the header's extension has.
"""

MAP_MODE:int = 0x21
"""
HiROM, slow.
"""

MAX_SIZE:int = 0x400000
"""
The most a HiROM image holds.
"""

BLOCK_ROW:int = 7
"""
The bytes in a row of the driver's table.
"""

TITLE_SIZE:int = 21
"""
The bytes of the title.
"""


class Driver(NamedTuple):
    """
    A sound driver to send to the chip.

    Fields:
        blocks: each block's address in the chip's memory and its bytes
        entry: where the driver starts
    """

    blocks:list[tuple[int, bytes]]
    entry:int


class Built(NamedTuple):
    """
    An image and where things are in it.

    Fields:
        image: the file
        where: each routine's address, the program's included
        table: where the driver's table is, or None for no driver
    """

    image:bytes
    where:dict[str, int]
    table:int|None


def table_of(driver:Driver) -> bytes:
    """
    Make the driver's table and blocks as they are in bank 0xC1: the rows,
    the end row, the entry and then the blocks' bytes.

    Args:
        driver: the driver

    Returns:
        the bytes, to be put at the start of the bank

    Raises:
        ValueError: when a block or the whole is too big for the bank
    """
    head:int = (len(driver.blocks) + 1) * BLOCK_ROW + 2
    rows:bytearray = bytearray()
    data:bytearray = bytearray()

    for address, held in driver.blocks:
        if ((len(held) == 0) or (len(held) > 0xFFFF)):
            raise ValueError("a block of the driver is 1 to 65535 bytes")

        rows += ((DRIVER_BANK << 16) | (head + len(data))).to_bytes(
            3, "little",
        )
        rows += address.to_bytes(2, "little")
        rows += len(held).to_bytes(2, "little")
        data += held

    rows += bytes(BLOCK_ROW)
    rows += driver.entry.to_bytes(2, "little")
    ret:bytes = bytes(rows + data)

    if (len(ret) > BANK_SIZE):
        raise ValueError("the sound driver is more than a bank")

    return ret


def _title(title:str) -> bytes:
    """
    Make the header's title.

    Args:
        title: the text

    Returns:
        21 bytes of ASCII, padded with spaces
    """
    ret:bytes = title.encode("ascii", "replace")[:TITLE_SIZE]
    ret = ret.ljust(TITLE_SIZE, b" ")

    return ret


def _size_of(length:int) -> int:
    """
    Choose the image's size: a power of two that holds the end.

    Args:
        length: where the last byte is, plus one

    Returns:
        the size, at least a bank's worth of two

    Raises:
        ValueError: when it is more than HiROM holds
    """
    ret:int = 2 * BANK_SIZE

    while (ret < length):
        ret *= 2

    if (ret > MAX_SIZE):
        raise ValueError(f"the image needs {length:#x} bytes, past 4 MB")

    return ret


def image(
    rom:bytes,
    program:Sequence[ASTFunctionDef],
    entry:str,
    board:str,
    title:str,
    driver:Driver|None=None,
) -> Built:
    """
    Make the image.

    Args:
        rom: the cartridge file
        program: the translated functions, each of which the program's own
        entry: the name of the one the boot ends in
        board: the cartridge's board, as the cartridge routines take it
        title: the header's title, 21 characters at most
        driver: the sound driver, or None for none

    Returns:
        the image and where the routines are

    Raises:
        ValueError: when the code passes the header, the ROM or the driver
                    does not fit, or the board is not one made
    """
    table:int|None = None
    block:bytes = b""

    if (driver is not None):
        table = DRIVER_BANK << 16
        block = table_of(driver)

    functions:list[ASTFunctionDef] = [
        *runtime.all_functions(entry, board, BASE, table),
        *program,
    ]
    layout, where = runtime.place(functions, CODE_BANK << 16)
    built:list[dict] = layout.build()
    base:int = (BASE - CODE_BANK) * BANK_SIZE
    size:int = _size_of(base + len(rom))
    ret:bytearray = bytearray(size)

    for function, emitted in zip(functions, built):
        at:int = where[function.name] - (CODE_BANK << 16)
        ret[at:at + len(emitted["code"])] = emitted["code"]

        if (at + len(emitted["code"]) > CODE_END):
            raise ValueError("the code passes the header: it is too big")

    ret[BANK_SIZE:BANK_SIZE + len(block)] = block
    ret[base:base + len(rom)] = rom
    _write_header(ret, title, size, where)
    header.write_checksum(ret, header.MapLayout.HIROM)

    return Built(bytes(ret), where, table)


def _write_header(
    ret:bytearray,
    title:str,
    size:int,
    where:dict[str, int],
) -> None:
    """
    Write the header and the vectors.

    Args:
        ret: the image, which this changes
        title: the title
        size: the image's size
        where: where each routine is
    """
    start:int = HEADER_AT
    ret[start:start + TITLE_SIZE] = _title(title)
    ret[start + 0x15] = MAP_MODE
    ret[start + 0x16] = 0
    ret[start + 0x17] = size.bit_length() - 11
    ret[start + 0x18] = 0
    ret[start + 0x19] = 1

    fault:int = where[runtime.FAULT_NAME] & 0xFFFF
    vectors:dict[str, int] = {
        name: fault for name in header.VECTOR_OFFSETS
    }
    vectors["emulation_reset"] = where[boot.BOOT_NAME] & 0xFFFF
    vectors["native_nmi"] = where[boot.NMI_NAME] & 0xFFFF
    vectors["native_irq"] = where[sound.IRQ_NAME] & 0xFFFF

    for name, offset in header.VECTOR_OFFSETS.items():
        ret[start + offset:start + offset + 2] = vectors[name].to_bytes(
            2, "little",
        )
