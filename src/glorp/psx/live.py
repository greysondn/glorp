"""
Writing to a running PlayStation while it is held in a known place.

See docs/design.md, "Writing to a running PlayStation". The machine facts
are psx-spx's: "i-Cache", "FlushCache" and "SYS-Functions". This has only
been run on the tests' trace of a MIPS, and never on a console or emulator.
"""

import time
from collections.abc import Callable
from typing import TypedDict

from glorp.address import (
    Address,
    AddressRange,
)
from glorp.contract import Transport
from glorp.isa.mips_i.asm.operand import WORD_BYTES
from glorp.psx import platform

REQUEST:int = 0
"""
Where in the mailbox the host writes its ticket.
"""

PARKED:int = 4
"""
Where the stub echoes the ticket when it is parked.
"""

STACK:int = 8
"""
Where the stub says where the stack is.
"""

MAILBOX_BYTES:int = 12
"""
How long the mailbox is.
"""

ARGUMENT_ROOM:int = 16
"""
The room a call's callee may use at the bottom of the stack.
"""

SAVED:tuple[str, ...] = (
    "at", "v0", "v1",
    "a0", "a1", "a2", "a3",
    "t0", "t1", "t2", "t3", "t4", "t5", "t6", "t7", "t8", "t9",
    "s0", "s1", "s2", "s3", "s4", "s5", "s6", "s7",
    "fp", "ra",
)
"""
The registers the stub saves, which puts every one where the host can see.
"""

FRAME:int = 136
"""
The stub's frame: room for a call, SAVED, HI and LO, in eights.
"""

STACK_ALIGNMENT:int = 8
"""
What a stack pointer is a multiple of.
"""

HALF_BITS:int = 16
"""
How many bits each half of an address is.
"""

HALF_MASK:int = 0xFFFF
"""
The low half.
"""

FLUSH_CACHE:int = 0x44
"""
FlushCache's number in the BIOS's A table.
"""

BIOS_A:int = 0xA0
"""
Where the A table is called.
"""

ENTER_CRITICAL:int = 1
"""
The syscall that turns interrupts off. It says whether they were on.
"""

EXIT_CRITICAL:int = 2
"""
The syscall that turns them on.
"""

WAIT_SECONDS:float = 0.005
"""
How long between looks at the mailbox.
"""

ATTEMPTS:int = 400
"""
How many looks before giving up, which is two seconds.
"""

TICKET_END:int = 1 << 32
"""
One past the largest ticket.
"""

Pause = Callable[[float], None]
"""
Waits for some seconds.
"""


class Change(TypedDict):
    """
    One thing to write.

    Keys:
        span: where
        expected: what has to be there now
        code: what to write
        is_code: whether it is instructions, which may be in use
    """

    span:AddressRange
    expected:bytes
    code:bytes
    is_code:bool


class Parking(TypedDict):
    """
    Where a game's parking stub is.

    Keys:
        mailbox: the mailbox, three words the game never touches
        stub: the stub
        stack_top: one past the top of the main thread's stack
    """

    mailbox:Address
    stub:AddressRange
    stack_top:int


def park_source(
    mailbox:Address,
    continue_at:Address,
    name:str="park",
) -> str:
    """
    Write the parking stub, as Pythonic source.

    The game's main loop calls it in place of what it called there. It
    then goes on to that, with every register as it was.

    Args:
        mailbox: the mailbox
        continue_at: what was called there
        name: what to call the stub

    Returns:
        the source of one function
    """
    lines:list[str] = [f"asm.addiu(reg.sp, reg.sp, -{FRAME})"]
    hi_at:int = ARGUMENT_ROOM + (len(SAVED) * WORD_BYTES)
    lo_at:int = hi_at + WORD_BYTES

    for number, register in enumerate(SAVED):
        at:int = ARGUMENT_ROOM + (number * WORD_BYTES)
        lines.append(f"asm.sw(reg.{register}, offset({at}, reg.sp))")

    lines.extend([
        "asm.mfhi(reg.t0)",
        "asm.mflo(reg.t1)",
        f"asm.sw(reg.t0, offset({hi_at}, reg.sp))",
        f"asm.sw(reg.t1, offset({lo_at}, reg.sp))",
    ])
    lines.extend(_waiting(mailbox))
    lines.extend([
        "label(\"leave\")",
        f"asm.lw(reg.t0, offset({hi_at}, reg.sp))",
        f"asm.lw(reg.t1, offset({lo_at}, reg.sp))",
        "asm.mthi(reg.t0)",
        "asm.mtlo(reg.t1)",
    ])

    for number, register in enumerate(SAVED):
        at = ARGUMENT_ROOM + (number * WORD_BYTES)
        lines.append(f"asm.lw(reg.{register}, offset({at}, reg.sp))")

    lines.extend([
        "asm.sll(reg.zero, reg.zero, 0)",
        f"asm.j({continue_at.offset:#x})",
        f"asm.addiu(reg.sp, reg.sp, {FRAME})",
    ])
    body:list[str] = []

    for line in lines:
        body.append(f"    {line}\n")

    ret:str = f"def {name}():\n" + "".join(body)

    return ret

def write(
    transport:Transport,
    parking:Parking,
    changes:list[Change],
    ticket:int,
    pause:Pause=time.sleep,
    attempts:int=ATTEMPTS,
) -> None:
    """
    Park the game, write everything or nothing, and let it go.

    Args:
        transport: reads and writes the running game
        parking: where its stub is
        changes: what to write
        ticket: a number not used last time, and not zero
        pause: waits between looks
        attempts: how many looks before giving up

    Raises:
        OSError: when the transport fails
        TimeoutError: when the stub does not answer. What was and was not
                      written is in the message.
        ValueError: when it is not safe. Nothing was written.
        RuntimeError: when it was written in part and could not be put
                      back. The game is left parked.
    """
    _check_changes(parking, changes, ticket)
    mailbox:Address = parking["mailbox"]
    request:bytes = _word(ticket)

    transport.write(mailbox.plus(REQUEST), request)

    if (not _answers(transport, mailbox, ticket, pause, attempts)):
        transport.write(mailbox.plus(REQUEST), _word(0))

        raise TimeoutError(
            "The game did not park, so nothing was written. Is the stub " +
            "in, and is the game in its main loop?"
        )

    is_safe:bool = False

    # Until something is written, whatever happens has to let it go.
    try:
        _check_parked(transport, parking, changes)
        is_safe = True
    finally:
        if (not is_safe):
            transport.write(mailbox.plus(REQUEST), _word(0))

    _write_all(transport, mailbox, changes)

    # The ticket is cleared last, and then the stub flushes.
    transport.write(mailbox.plus(REQUEST), _word(0))

    if (not _answers(transport, mailbox, 0, pause, attempts)):
        raise TimeoutError(
            "Everything was written, and the stub has not said that it " +
            "flushed the cache. The game may be stopped"
        )

def _waiting(mailbox:Address) -> list[str]:
    """
    Write the middle of the stub, which parks when there is a ticket.

    Args:
        mailbox: the mailbox

    Returns:
        its lines
    """
    ret:list[str] = [
        f"asm.lui(reg.s0, {mailbox.offset >> HALF_BITS:#x})",
        f"asm.ori(reg.s0, reg.s0, {mailbox.offset & HALF_MASK:#x})",
        f"asm.lw(reg.t0, offset({REQUEST}, reg.s0))",
        "asm.sll(reg.zero, reg.zero, 0)",
        "asm.beq(reg.t0, reg.zero, \"leave\")",
        "asm.sll(reg.zero, reg.zero, 0)",

        # Interrupts go off first. FlushCache needs that too.
        f"asm.addiu(reg.a0, reg.zero, {ENTER_CRITICAL})",
        "asm.syscall(0)",
        "asm.addu(reg.s1, reg.v0, reg.zero)",
        f"asm.lw(reg.t0, offset({REQUEST}, reg.s0))",
        f"asm.sw(reg.sp, offset({STACK}, reg.s0))",
        f"asm.sw(reg.t0, offset({PARKED}, reg.s0))",
        "label(\"wait\")",
        f"asm.lw(reg.t1, offset({REQUEST}, reg.s0))",
        "asm.sll(reg.zero, reg.zero, 0)",
        "asm.bne(reg.t1, reg.zero, \"wait\")",
        "asm.sll(reg.zero, reg.zero, 0)",
        f"asm.addiu(reg.t2, reg.zero, {BIOS_A:#x})",
        "asm.jalr(reg.ra, reg.t2)",
        f"asm.addiu(reg.t1, reg.zero, {FLUSH_CACHE:#x})",
        f"asm.sw(reg.zero, offset({PARKED}, reg.s0))",

        # They go back on only if they were on.
        "asm.beq(reg.s1, reg.zero, \"leave\")",
        "asm.sll(reg.zero, reg.zero, 0)",
        f"asm.addiu(reg.a0, reg.zero, {EXIT_CRITICAL})",
        "asm.syscall(0)",
    ]

    return ret

def _check_changes(
    parking:Parking,
    changes:list[Change],
    ticket:int,
) -> None:
    """
    Refuse what can be known wrong before the game is touched.

    Args:
        parking: where the stub is
        changes: what would be written
        ticket: the ticket

    Raises:
        ValueError: when it is wrong
    """
    if ((ticket <= 0) or (ticket >= TICKET_END)):
        raise ValueError("A ticket is a word and is not zero")

    mailbox:Address = _place(parking["mailbox"])
    kept:list[AddressRange] = [
        AddressRange(mailbox, mailbox.offset + MAILBOX_BYTES),
        _placed(parking["stub"]),
    ]
    taken:list[AddressRange] = []

    for change in changes:
        span:AddressRange = _placed(change["span"])
        length:int = span.length

        if (
            (len(change["code"]) != length) or
            (len(change["expected"]) != length)
        ):
            raise ValueError(f"{span} was not given {length} bytes to write")

        for other in kept:
            if (span.overlaps(other)):
                raise ValueError(f"{span} is on the parking stub's own")

        for other in taken:
            if (span.overlaps(other)):
                raise ValueError(f"{span} is written twice")

        taken.append(span)

def _check_parked(
    transport:Transport,
    parking:Parking,
    changes:list[Change],
) -> None:
    """
    Check what can only be known with the game held still.

    Args:
        transport: reads the game
        parking: where the stub is
        changes: what would be written

    Raises:
        ValueError: when it is not safe
    """
    mailbox:Address = parking["mailbox"]
    stack:Address = _place(
        Address(
            mailbox.space,
            None,
            _number(_read(transport, mailbox.plus(STACK), WORD_BYTES)),
        )
    )
    top:int = _place(Address(mailbox.space, None, parking["stack_top"])).offset

    # A pointer that is not a stack would hide everything on the stack.
    if (
        ((stack.offset % STACK_ALIGNMENT) != 0) or
        (stack.offset + FRAME > top) or
        (top - stack.offset > platform.RAM_BYTES)
    ):
        raise ValueError(
            f"The stack is said to be at {stack}, under {top:#x}, which " +
            "cannot be right"
        )

    live:AddressRange = AddressRange(stack, top)
    held:bytes = _read(transport, stack, live.length)

    for change in changes:
        span:AddressRange = _placed(change["span"])

        if (span.overlaps(live)):
            raise ValueError(f"{span} is on the stack, which is in use")

        # This is also how an overlay is known to be the one loaded.
        found:bytes = _read(transport, change["span"].start, span.length)

        if (found != change["expected"]):
            raise ValueError(
                f"{change['span']} does not hold what it should. Is " +
                "another overlay loaded, or was it patched already?"
            )

        if (change["is_code"]):
            _check_unused(held, stack, span)

def _check_unused(held:bytes, stack:Address, span:AddressRange) -> None:
    """
    Refuse to replace code that something on the stack will return into.

    Args:
        held: the stack
        stack: where it starts
        span: the code

    Raises:
        ValueError: when a word on it points inside
    """
    for at in range(0, len(held) - WORD_BYTES + 1, WORD_BYTES):
        number:int = _number(held[at:at + WORD_BYTES])
        pointed:Address = _place(Address(stack.space, None, number))

        # An entry stays an entry, so pointing at the start is no harm.
        if ((pointed.offset > span.start.offset) and
            (pointed.offset < span.end)):
            raise ValueError(
                f"{span} is in use: {stack.plus(at)} holds {number:#x}, " +
                "which is inside it. Park somewhere it is not running"
            )

def _write_all(
    transport:Transport,
    mailbox:Address,
    changes:list[Change],
) -> None:
    """
    Write everything, or put everything back.

    Args:
        transport: writes the game
        mailbox: the mailbox, to let the game go if it is put back
        changes: what to write

    Raises:
        OSError: when writing failed and was put back
        RuntimeError: when it could not be put back
    """
    is_written:bool = True
    cause:OSError|None = None

    try:
        for change in changes:
            transport.write(change["span"].start, change["code"])

        is_written = _holds(transport, changes, "code")
    except OSError as error:
        cause = error
        is_written = False

    if (not is_written):
        _put_back(transport, changes)
        transport.write(mailbox.plus(REQUEST), _word(0))

        raise OSError(
            "Writing failed, so what was there was put back"
        ) from cause

def _put_back(transport:Transport, changes:list[Change]) -> None:
    """
    Undo a write that failed.

    Args:
        transport: writes the game
        changes: what was being written

    Raises:
        RuntimeError: when it cannot be undone
    """
    is_back:bool = False
    cause:OSError|None = None

    try:
        for change in changes:
            transport.write(change["span"].start, change["expected"])

        is_back = _holds(transport, changes, "expected")
    except OSError as error:
        cause = error

    # Stopped is better than half written.
    if (not is_back):
        raise RuntimeError(
            "Writing failed and could not be put back, so the game is " +
            "left parked. Reload it"
        ) from cause

def _holds(transport:Transport, changes:list[Change], key:str) -> bool:
    """
    Read back what was written.

    Args:
        transport: reads the game
        changes: what was written
        key: which of each change's bytes to compare with

    Returns:
        True when all of it is there
    """
    ret:bool = True

    for change in changes:
        if (transport.read(change["span"]) != change[key]):
            ret = False

    return ret

def _answers(
    transport:Transport,
    mailbox:Address,
    ticket:int,
    pause:Pause,
    attempts:int,
) -> bool:
    """
    Wait for the stub to echo a ticket.

    Args:
        transport: reads the game
        mailbox: the mailbox
        ticket: what it should echo
        pause: waits between looks
        attempts: how many looks

    Returns:
        True when it did
    """
    ret:bool = False
    looks:int = 0

    while ((not ret) and (looks < attempts)):
        found:bytes = _read(transport, mailbox.plus(PARKED), WORD_BYTES)
        ret = (_number(found) == ticket)
        looks += 1

        if (not ret):
            pause(WAIT_SECONDS)

    return ret

def _read(transport:Transport, start:Address, length:int) -> bytes:
    """
    Read the game, all that was asked.

    Args:
        transport: reads it
        start: from where
        length: how many bytes

    Returns:
        them

    Raises:
        OSError: when they were not all read
    """
    span:AddressRange = AddressRange(start, start.offset + length)
    found:bytes|None = transport.read(span)

    if (found is None):
        raise OSError(f"{span} could not be read")

    if (len(found) != length):
        raise OSError(f"Only {len(found)} bytes of {span} were read")

    ret:bytes = found

    return ret

def _place(address:Address) -> Address:
    """
    Write an address as the place it is, mirrors and banks set aside.

    Args:
        address: the address

    Returns:
        the place
    """
    ret:Address = platform.Platform.place(address.offset)

    return ret

def _placed(span:AddressRange) -> AddressRange:
    """
    Write a range as the place it is.

    Args:
        span: the range

    Returns:
        the place
    """
    start:Address = _place(span.start)
    ret:AddressRange = AddressRange(start, start.offset + span.length)

    return ret

def _word(number:int) -> bytes:
    """
    Write a word as the PlayStation holds it.

    Args:
        number: the word

    Returns:
        its bytes
    """
    ret:bytes = number.to_bytes(WORD_BYTES, "little")

    return ret

def _number(held:bytes) -> int:
    """
    Read a word as the PlayStation holds it.

    Args:
        held: its bytes

    Returns:
        the word
    """
    ret:int = int.from_bytes(held, "little")

    return ret
