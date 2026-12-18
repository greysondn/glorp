"""
Tests of starting a translated Game Boy program and of its frame (M7c,
step 12): the boot leaves the machine as the translated code and the
picture's routines expect, the vertical blank runs the picture's routines in
order and keeps every register, and LY is made from the SNES's line.

Every address and byte is invented.
"""

from typing import Any

import pytest

from ... import context
from .. import w65816_trace as trace

glorp = context.glorp
Address = glorp.address.Address
boot = glorp.gbc.boot
border = glorp.gbc.border
cartridge = glorp.gbc.cartridge
flush = glorp.gbc.flush
pad = glorp.gbc.pad
picture = glorp.gbc.picture
sprites = glorp.gbc.sprites
vram = glorp.gbc.vram

START:int = 0xC0F000
"""
Where the routine under test is laid out.
"""

STUBS:int = 0xC0F800
"""
Where the routines it calls are, each four bytes on from the last.
"""

WORK:int = 0x7E0000
"""
Where bank 0x7E is on the bus.
"""


def build(
    function:Any,
    names:list[str],
    emulation:int=1,
) -> tuple[bytes, dict[str, int]]:
    """
    Lay a routine out with each routine it calls bound to a place.

    Args:
        function: the routine
        names: what it calls
        emulation: 1 where it starts in emulation mode, as a reset

    Returns:
        its bytes, and where each name is
    """
    where:dict[str, int] = {
        name: STUBS + (number * 4) for number, name in enumerate(names)
    }
    target:Any = glorp.snes.platform.Platform().instruction_set
    layout:Any = glorp.layout.Layout([target], symbols={
        name: Address("snes", None, at) for name, at in where.items()
    })
    layout.add(
        function,
        Address("snes", None, START),
        entry={"e": emulation},
    )

    return (layout.build()[0]["code"], where)


def stubbed(
    code:bytes,
    where:dict[str, int],
    called:list[str],
) -> Any:
    """
    Make a trace at the routine with each routine it calls a note that
    records its name and returns, or, for the program's entry, stops.

    Args:
        code: the routine's bytes
        where: where each name is
        called: what is added to, in order, as each is called

    Returns:
        the trace
    """
    ret:Any = trace.Trace(START, 0x1FFF, trace.hirom_spot, emulation=True)
    ret.poke(START, code)

    def noting(name:str) -> Any:
        """
        Make a stub.

        Args:
            name: whose

        Returns:
            what the trace calls
        """
        def stub(running:Any) -> None:
            """
            Note the call and return, or stop.

            Args:
                running: the trace
            """
            called.append(name)

            if (name == "entry"):
                raise trace.Stopped("the program")

            running.back(False)

        return stub

    for name, at in where.items():
        ret.natives[ret.bus(at)] = noting(name)

    return ret


def test_the_boot_leaves_the_machine_as_the_routines_expect() -> None:
    """
    After the boot, at the program's start, the processor is in native mode
    with bytes for registers, the data bank 0x7E and the direct page 0, the
    stack at its top; the registers hold what the Game Boy's boot ROM leaves;
    every page of video RAM is marked; the rest of the state is clear; and
    the setups ran, with the vertical blank turned on last.
    """
    called:list[str] = []
    code, where = build(
        boot.boot_function("entry"),
        [border.SETUP_NAME, sprites.CLEAR_NAME, "entry"],
    )
    running:Any = stubbed(code, where, called)
    running.poke(WORK, bytes(random_bytes(0x1000)))

    with pytest.raises(trace.Stopped):
        running.run(0)

    assert (called == [border.SETUP_NAME, sprites.CLEAR_NAME, "entry"])
    assert (not running.emulation)
    assert (running.has(trace.M) and running.has(trace.X))
    assert (running.db == 0x7E)
    assert (running.d == 0)
    assert (running.s == boot.STACK)

    for name, held in boot.AFTER_BOOT_ROM.items():
        assert (running.peek(WORK + picture.where(name), 1) == held)

    assert (running.peek(WORK + pad.SELECT, 1) == 0x30)
    assert (running.peek(WORK + cartridge.ROM_BANK, 1) == 1)
    assert (running.peek(WORK + cartridge.LOW, 1) == 1)
    assert (running.peek(WORK + flush.TILE_MODE, 1) == 0)

    for number in range(vram.PAGES):
        assert (running.peek(WORK + vram.DIRTY + number, 1) == 1)

    registers:dict[int, int] = {}
    order:list[int] = []

    for kind, place, _, value in running.seen:
        if ((kind == "write") and (place < WORK)):
            registers[place] = value
            order.append(place)

    assert (registers[boot.NMITIMEN] == boot.NMI_ON)
    assert (order[-1] == boot.NMITIMEN)
    assert (registers[boot.BGMODE] == 0)
    assert (registers[boot.BG12NBA] == 0)
    assert (order[0] == boot.INIDISP)
    assert (registers[boot.INIDISP] == boot.BLANKED)

def test_a_sound_driver_is_sent_after_the_state_is_clear() -> None:
    """
    With a driver the upload is called, after the memory is cleared (the
    pump's counter it sets must survive) and before the picture's setup.
    """
    called:list[str] = []
    code, where = build(
        boot.boot_function("entry", True),
        [
            glorp.gbc.upload.NAME,
            border.SETUP_NAME,
            sprites.CLEAR_NAME,
            "entry",
        ],
    )
    running:Any = stubbed(code, where, called)
    running.poke(WORK, bytes(random_bytes(0x1000)))

    def sending(machine:Any) -> None:
        """
        Be the upload: note that the memory is clear and set the counter.

        Args:
            machine: the trace
        """
        called.append(glorp.gbc.upload.NAME)
        assert (machine.peek(WORK + 0x0800, 1) == 0)
        assert (machine.peek(WORK + 0x0F00, 1) == 0)
        machine.back(False)

    running.natives[running.bus(where[glorp.gbc.upload.NAME])] = sending

    with pytest.raises(trace.Stopped):
        running.run(0)

    assert (called == [
        glorp.gbc.upload.NAME, border.SETUP_NAME, sprites.CLEAR_NAME, "entry",
    ])


def random_bytes(count:int) -> list[int]:
    """
    Make bytes that are not 0, for memory the boot has to clear.

    Args:
        count: how many

    Returns:
        them
    """
    return [(number % 251) + 1 for number in range(count)]


def test_the_boot_clears_the_picture_state_and_the_direct_page() -> None:
    """
    What the picture keeps in work RAM and the direct page are 0 but what is
    set; work RAM beyond is left alone.
    """
    called:list[str] = []
    code, where = build(
        boot.boot_function("entry"),
        [border.SETUP_NAME, sprites.CLEAR_NAME, "entry"],
    )
    running:Any = stubbed(code, where, called)
    running.poke(WORK, bytes(random_bytes(0x1000)))
    running.poke(WORK + 0xC000, bytes((0x77,)))

    with pytest.raises(trace.Stopped):
        running.run(0)

    kept:set[int] = {
        picture.where(name) for name in boot.AFTER_BOOT_ROM
    } | {pad.SELECT, cartridge.ROM_BANK, cartridge.LOW} | {
        vram.DIRTY + number for number in range(vram.PAGES)
    }

    for place in list(range(0x100)) + list(range(0x0800, 0x1000)):
        if (place not in kept):
            assert (running.peek(WORK + place, 1) == 0)

    assert (running.peek(WORK + 0x0100, 1) == (0x0100 % 251) + 1)
    assert (running.peek(WORK + 0xC000, 1) == 0x77)


def frame(registers:dict[str, int]) -> tuple[Any, list[str]]:
    """
    Run the vertical blank's routine from a frame pushed as an interrupt
    would, in the middle of 8-bit translated code, with each routine it
    calls a note.

    Args:
        registers: the interrupted code's a, x, y, d and db

    Returns:
        the trace afterwards, and what was called
    """
    called:list[str] = []
    code, where = build(
        boot.nmi_function(),
        list(boot.FRAME_ORDER),
        0,
    )
    running:Any = stubbed(code, where, called)
    running.emulation = False
    running.set_status(trace.M | trace.X | trace.C)
    running.a = registers["a"]
    running.x = registers["x"]
    running.y = registers["y"]
    running.d = registers["d"]
    running.db = registers["db"]
    running.poke(WORK + boot.FRAME, bytes((41,)))
    running.poke(boot.RDNMI, bytes((0x80,)))
    running.s_before = running.s
    running.push(0xC1, 1)
    running.push(0x1234, 2)
    running.push(running.p, 1)
    running.pc = START
    running.run(0x1234 | 0xC10000)

    return (running, called)


@pytest.mark.parametrize("registers", [
    {"a": 0x12, "x": 0x34, "y": 0x56, "d": 0x0000, "db": 0x7E},
    {"a": 0xFF, "x": 0x00, "y": 0xFF, "d": 0x1234, "db": 0x00},
    {"a": 0x00, "x": 0x80, "y": 0x01, "d": 0xFF00, "db": 0xC0},
])
def test_the_vertical_blank_runs_the_pictures_routines_and_keeps_all(
    registers:dict[str, int],
) -> None:
    """
    Each of the picture's routines runs, once and in order; the interrupted
    code's registers, direct page, data bank, flags and stack are as they
    were; the frame is counted.
    """
    running, called = frame(registers)

    assert (called == list(boot.FRAME_ORDER))
    assert (running.a & 0xFF == registers["a"])
    assert (running.x & 0xFF == registers["x"])
    assert (running.y & 0xFF == registers["y"])
    assert (running.d == registers["d"])
    assert (running.db == registers["db"])
    assert (running.s == running.s_before)
    assert (running.has(trace.C))
    assert (running.peek(WORK + boot.FRAME, 1) == 42)


def test_the_sprites_tiles_are_sent_before_the_tiles() -> None:
    """
    The sprites' tiles and the tiles go by the same marks, which the second
    clears.
    """
    order:tuple[str, ...] = boot.FRAME_ORDER

    assert (order.index(flush.SPRITES_NAME) < order.index(flush.TILES_NAME))


def line(low:int, high:int) -> int:
    """
    Run a read of LY with the SNES's line as the counter gives it.

    Args:
        low: the first byte read from the counter
        high: the second

    Returns:
        what the routine returned in A
    """
    code, _ = build(boot.ly_function(), [])
    running:Any = trace.Trace(START, 0x1FFF, trace.hirom_spot)
    running.poke(START, code)
    running.poke(WORK + boot.FRAME, bytes(2))
    running.poke(boot.SLHV, bytes((0,)))
    values:list[int] = [low, high]
    real:Any = running.peek

    def peek(address:int, size:int) -> int:
        """
        Read, giving the counter's bytes in turn.

        Args:
            address: where
            size: how many bytes

        Returns:
            them
        """
        ret:int

        if (running.bus(address) == boot.OPVCT):
            ret = values.pop(0)
        else:
            ret = real(address, size)

        return ret

    running.peek = peek
    running.db = 0x7E
    running.y = 0x5A
    running.set_status(trace.M | trace.X)
    running.push(START + len(code) - 1, 2)
    running.run(START + len(code))

    assert (running.y == 0x5A)

    return running.a


def model(snes_line:int) -> int:
    """
    Say LY from the SNES's line, from the description of the mapping: the
    picture's lines are 0 to 143, the lines after it count on from 144 a
    line in eight to 153, and the lines before it are 153.

    Args:
        snes_line: the line

    Returns:
        LY
    """
    ret:int = 153

    if (41 <= snes_line <= 184):
        ret = snes_line - 41
    elif (snes_line >= 185):
        ret = 144 + min(9, (snes_line - 185) // 8)

    return ret


@pytest.mark.parametrize("snes_line", range(262))
def test_ly_is_made_from_the_snes_line(snes_line:int) -> None:
    """
    Every line of a frame reads as the model says.
    """
    assert (line(snes_line & 0xFF, snes_line >> 8) == model(snes_line))
