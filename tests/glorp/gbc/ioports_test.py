"""
Tests of the Game Boy's other registers on the SNES (M7c, step 12): the
registers that are kept, DIV, STAT, the DMA that fills OAM, and that every
routine a register access may call is made, from models written from what the
registers do.

Every address and byte is invented.
"""

from typing import Any

import pytest

from ... import context
from .. import w65816_trace as trace

glorp = context.glorp
Address = glorp.address.Address
access = glorp.gbc.access
boot = glorp.gbc.boot
ioports = glorp.gbc.ioports
pointer = glorp.gbc.pointer
sprites = glorp.gbc.sprites

START:int = 0xC0F000
"""
Where the routine under test is laid out.
"""

HELPERS:int = 0xC0F800
"""
Where the routines it calls are, each 0x100 on from the last.
"""

WORK:int = 0x7E0000
"""
Where bank 0x7E is on the bus.
"""


def flat(address:int) -> int:
    """
    Give a place on the bus as itself.

    Args:
        address: the place

    Returns:
        the same
    """
    return address & 0xFFFFFF


def named(name:str) -> Any:
    """
    Find a routine of the module by its name.

    Args:
        name: the name

    Returns:
        the function
    """
    ret:Any = None

    for function in ioports.all_functions():
        if (function.name == name):
            ret = function

    assert (ret is not None)

    return ret


def run(
    name:str,
    a:int=0,
    held:dict[int, int]|None=None,
    helpers:dict[str, Any]|None=None,
    counter:list[int]|None=None,
) -> Any:
    """
    Run a routine of the module with memory held as given.

    Args:
        name: the routine's name
        a: A
        held: bytes of work RAM by Game Boy address
        helpers: routines it calls, by name: a function to lay out, or a
                 callable that is the routine in the trace
        counter: what the SNES's counters give, in turn, where they are read

    Returns:
        the trace after it returned
    """
    target:Any = glorp.snes.platform.Platform().instruction_set
    where:dict[str, int] = {}
    symbols:dict[str, Any] = {}

    for number, helper in enumerate(helpers or {}):
        where[helper] = HELPERS + (number * 0x100)
        symbols[helper] = Address("snes", None, where[helper])

    layout:Any = glorp.layout.Layout([target], symbols=symbols)
    layout.add(
        named(name),
        Address("snes", None, START),
        entry={"m": 1, "x": 1},
    )
    laid:list[str] = []

    for helper, what in (helpers or {}).items():
        if (not callable(what)):
            layout.add(
                what,
                Address("snes", None, where[helper]),
                entry={"m": 1, "x": 1},
            )
            laid.append(helper)

    built:list[Any] = layout.build()
    code:bytes = built[0]["code"]
    ret:Any = trace.Trace(START, 0x1FFF, trace.hirom_spot)
    ret.poke(START, code)
    ret.poke(WORK, bytes(0x100))
    ret.poke(WORK + 0xFE00, bytes(0x200))
    ret.poke(WORK + ioports.SCRATCH, bytes((0,)))

    for place, value in (held or {}).items():
        ret.poke(WORK + place, bytes((value,)))

    for number, helper in enumerate(laid):
        ret.poke(where[helper], built[number + 1]["code"])

    for helper, what in (helpers or {}).items():
        if (callable(what)):
            ret.natives[ret.bus(where[helper])] = what

    if (counter is not None):
        real:Any = ret.peek

        def peek(address:int, size:int) -> int:
            """
            Read, giving the counters' bytes in turn.

            Args:
                address: where
                size: how many bytes

            Returns:
                them
            """
            value:int

            if (ret.bus(address) in (boot.OPVCT, ioports.OPHCT)):
                value = counter.pop(0)
            else:
                value = real(address, size)

            return value

        ret.peek = peek

    ret.poke(boot.SLHV, bytes((0,)))
    ret.db = 0x7E
    ret.a = a
    ret.y = 0x5A
    ret.set_status(trace.M | trace.X)
    ret.push(START + len(code) - 1, 2)
    ret.run(START + len(code))

    assert (ret.y == 0x5A)

    return ret


@pytest.mark.parametrize("entry", ioports.KEPT)
@pytest.mark.parametrize("value", [0x00, 0x5A, 0xFF])
def test_a_kept_register_gives_back_what_was_written(
    entry:tuple[str, int, int],
    value:int,
) -> None:
    """
    A write is kept at the register's own address with A as it was, and a
    read is it with the register's unused bits set.
    """
    name, address, ones = entry
    written:Any = run(f"gb_write_{name}", value)
    read:Any = run(f"gb_read_{name}", 0, {address: value})

    assert (written.peek(WORK + address, 1) == value)
    assert (written.a == value)
    assert (read.a == (value | ones))


def test_div_reads_the_low_byte_of_the_horizontal_counter() -> None:
    """
    Two reads of the counter, the low byte and the ninth bit, and the low
    byte comes back.
    """
    running:Any = run("gb_read_div", 0, None, None, [0xA7, 1])

    assert (running.a == 0xA7)


@pytest.mark.parametrize("snes_line", [0, 40, 41, 100, 184, 185, 230, 260])
@pytest.mark.parametrize("written", [0x00, 0x78, 0xFF])
@pytest.mark.parametrize("compare", [0, 59, 144, 153])
def test_stat_is_made_from_the_line_and_the_selects(
    snes_line:int,
    written:int,
    compare:int,
) -> None:
    """
    Bit 7 reads 1, bits 3 to 6 are what was written, bit 2 says LY is LYC,
    and the mode is 1 after the picture and 0 in it.
    """
    drawn:int
    wanted:int

    if (41 <= snes_line <= 184):
        drawn = snes_line - 41
    elif (snes_line >= 185):
        drawn = 144 + min(9, (snes_line - 185) // 8)
    else:
        drawn = 153

    wanted = 0x80 | (written & 0x78) | int(drawn >= 144)
    wanted |= 4 * int(drawn == compare)
    running:Any = run(
        "gb_read_stat",
        0,
        {ioports.STAT: written & 0x78, ioports.LYC: compare},
        {boot.LY_NAME: boot.ly_function()},
        [snes_line & 0xFF, snes_line >> 8],
    )

    assert (running.a == wanted)


def test_a_write_of_stat_keeps_only_the_selects_and_a() -> None:
    """
    Bits 3 to 6 are kept and A is as it was.
    """
    running:Any = run("gb_write_stat", 0xFF)

    assert (running.peek(WORK + ioports.STAT, 1) == 0x78)
    assert (running.a == 0xFF)


def stub(name:str, seen:list[tuple[str, int, int]]) -> Any:
    """
    Make a routine for the trace that gives a byte worked out from the
    address and notes it.

    Args:
        name: whose
        seen: what is added to

    Returns:
        what the trace calls
    """
    def routine(running:Any) -> None:
        """
        Note the address and return a byte worked out from it.

        Args:
            running: the trace
        """
        low:int = running.peek(access.ADDRESS, 1)
        high:int = running.peek(access.ADDRESS + 1, 1)
        seen.append((name, high, low))
        running.a = (low ^ high ^ 0x5A) & 0xFF
        running.back(False)

    return routine


def class_stubs(seen:list[tuple[str, int, int]]) -> dict[str, Any]:
    """
    Make the routines of the classes a DMA may read by.

    Args:
        seen: what each notes its calls in

    Returns:
        them, by name
    """
    ret:dict[str, Any] = {
        f"gb_read_{name}": stub(name, seen)
        for name in ("rom", "vram", "sram")
    }

    return ret


@pytest.mark.parametrize("page", [0xC0, 0xC1, 0xDF, 0xE0, 0xE5, 0xFD])
def test_dma_copies_work_ram_and_its_echo(page:int) -> None:
    """
    160 bytes of the page, or of the work RAM an echo page shows, are
    OAM afterwards, and nothing past them.
    """
    source:int = page

    if (page >= 0xE0):
        source = page - 0x20

    held:dict[int, int] = {
        (source << 8) + number: (number * 3 + 1) & 0xFF
        for number in range(256)
    }
    running:Any = run("gb_write_dma", page, held, class_stubs([]))

    for number in range(160):
        assert (
            running.peek(WORK + sprites.OAM + number, 1) ==
            held[(source << 8) + number]
        )

    assert (running.peek(WORK + sprites.OAM + 160, 1) == 0)
    assert (running.peek(WORK + ioports.DMA, 1) == page)
    assert (running.a == page)


@pytest.mark.parametrize("page,routine", [
    (0x00, "rom"), (0x3F, "rom"), (0x7F, "rom"),
    (0x80, "vram"), (0x9F, "vram"), (0xA0, "sram"), (0xBF, "sram"),
])
def test_dma_reads_rom_video_ram_and_cartridge_ram_by_their_routines(
    page:int,
    routine:str,
) -> None:
    """
    Each of the 160 bytes comes from its class's routine, called with the
    address of the byte.
    """
    seen:list[tuple[str, int, int]] = []
    running:Any = run("gb_write_dma", page, None, class_stubs(seen))

    assert (seen == [(routine, page, number) for number in range(160)])

    for number in range(160):
        assert (
            running.peek(WORK + sprites.OAM + number, 1) ==
            ((number ^ page ^ 0x5A) & 0xFF)
        )

    assert (running.a == page)


@pytest.mark.parametrize("page", [0xFE, 0xFF])
def test_dma_from_beyond_work_ram_copies_nothing(page:int) -> None:
    """
    A page that is OAM or above is not a source.
    """
    running:Any = run("gb_write_dma", page, None, class_stubs([]))

    assert (running.peek(WORK + sprites.OAM, 1) == 0)
    assert (running.a == page)


def test_every_register_that_is_provided_has_both_routines() -> None:
    """
    A register named by `provided` can be read and written, and no routine
    name is made twice.
    """
    names:list[str] = [function.name for function in ioports.all_functions()]

    assert (len(names) == len(set(names)))

    for address in ioports.provided():
        register:str = access.register_name(address)

        assert (f"gb_read_{register}" in names)
        assert (f"gb_write_{register}" in names)

    assert (0xFF00 in ioports.provided())
    assert (0xFF4A in ioports.provided())
    assert (0xFF10 not in ioports.provided())


def test_the_routines_make_a_whole_that_calls_only_what_is_made() -> None:
    """
    Every routine a register's access, a pointer or a DMA calls is among
    the ones made, but for the sound's and the memory classes', which are
    other modules'.
    """
    cartridge:Any = glorp.gbc.cartridge
    vram:Any = glorp.gbc.vram
    target:Any = glorp.snes.platform.Platform().instruction_set
    outside:dict[str, Any] = {
        "gb_read_rom": cartridge.read_rom_function(0xC0),
        "gb_write_rom": cartridge.write_rom_function("mbc1"),
        "gb_read_sram": cartridge.read_sram_function(),
        "gb_write_sram": cartridge.write_sram_function(),
        "gb_read_vram": vram.read_function(),
        "gb_write_vram": vram.write_function(),
    }
    functions:list[Any] = [
        *ioports.all_functions(),
        *pointer.all_functions(ioports.provided()),
        *outside.values(),
    ]
    layout:Any = glorp.layout.Layout([target], symbols={})

    for number, function in enumerate(functions):
        layout.add(
            function,
            Address("snes", None, 0xC00000 + (number * 0x400)),
            entry={"m": 1, "x": 1},
        )

    assert (len(layout.build()) == len(functions))
