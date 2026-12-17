"""
Tests of what runs a translated NES program on a SNES (M7b, step 6): the
runtime at glorp:nes_snes/map.yaml, built into a made HiROM image and run
on the trace in emulation mode, and glorp.nes.shims, which names a shim for
each site.

The pads, the registers' values and the program's vectors are made up.
"""

import functools
import pathlib
import tempfile
from typing import Any

import pytest

from ... import context
from .. import w65816_trace

glorp = context.glorp

# Nothing else brings it in: it is for programs, not the command.
import glorp.analysis  # noqa: E402

ast = glorp.lexparse.ast
Trace = w65816_trace.Trace

MAP:str = """
meta:
    game: made up
    platform: snes
    versions:
        built: {files: {}}
    images:
        -   name: rom
            made: {size: 0x20000, fill: 0, layout: HiROM}
include: [glorp:nes_snes/map.yaml]
"""
"""
A project of the runtime alone, with no program in it.
"""

CALLER:int = 0x01C000
"""
Where a test's call to a shim is, as the program would be: bank 0x01.
"""

STACK:int = 0x1FF
"""
Where the stack starts, as the NES's reset leaves it.
"""

RDNMI:int = 0x4210
HVBJOY:int = 0x4212
JOY1L:int = 0x4218
"""
The SNES's registers the shims read.
"""

FLAGS:tuple[int, ...] = (
    0,
    w65816_trace.C,
    w65816_trace.V | w65816_trace.C,
    w65816_trace.N | w65816_trace.Z,
)
"""
Flags a caller might have, which a store keeps.
"""


@functools.cache
def built() -> tuple[bytes, dict[str, int]]:
    """
    Build the runtime once, into a made image of 128 KB.

    Returns:
        the image, and each function's address by its name
    """
    image:bytearray = bytearray(0x20000)

    with tempfile.TemporaryDirectory() as folder:
        path:pathlib.Path = pathlib.Path(folder) / "game.yaml"
        path.write_text(MAP, encoding="utf-8")
        analysis:Any = glorp.analysis.Analysis(path, [])

        assert (analysis.project.warnings == [])

        for run in analysis.build()["rom"]:
            image[run.offset:run.offset + len(run.data)] = run.data

    addresses:dict[str, int] = {}

    for name, address in analysis.project.symbols.items():
        addresses[name] = address.offset

    ret:tuple[bytes, dict[str, int]] = (bytes(image), addresses)

    return ret

def machine(kind:type[Trace]=Trace) -> Trace:
    """
    Make the processor as a translated program runs: emulation, the data
    bank 0x01, the image in banks 0xC0 and 0xC1, and work RAM and the
    registers it reads zeroed.

    Args:
        kind: the processor's class, which a test may make with devices

    Returns:
        it
    """
    image, _ = built()
    ret:Trace = kind(
        CALLER,
        STACK,
        bus=w65816_trace.hirom_spot,
        emulation=True,
    )
    ret.db = 0x01
    ret.poke(0xC00000, image)
    ret.poke(0x7E0000, bytes(0x2000))
    ret.poke(0x2100, bytes(0x100))
    ret.poke(0x4200, bytes(0x20))

    return ret

def call(trace:Trace, shim:str) -> list[tuple[Any, ...]]:
    """
    Call a shim, as a site does, and run until it is back.

    Args:
        trace: the processor
        shim: the shim's name in the map

    Returns:
        the registers it wrote, in order, as (address, value)
    """
    _, addresses = built()
    inside:int = addresses[shim] & 0xFFFF
    trace.poke(CALLER, bytes((0x20, inside & 0xFF, inside >> 8)))
    trace.pc = CALLER
    trace.seen = []
    trace.run(CALLER + 3)
    ret:list[tuple[Any, ...]] = []

    for kind, address, _, value in trace.seen:
        if ((kind == "write") and (0x2100 <= address < 0x4400)):
            ret.append((address, value))

    return ret

def registers(trace:Trace) -> tuple[int, int, int, int, int]:
    """
    Read what a shim must leave as it was.

    Args:
        trace: the processor

    Returns:
        A, X, Y, the flags and the stack pointer
    """
    ret:tuple[int, int, int, int, int] = (
        trace.a & 0xFF,
        trace.x,
        trace.y,
        trace.p,
        trace.s,
    )

    return ret

def state(trace:Trace, name:str) -> int:
    """
    Read one byte of the shims' state.

    Args:
        trace: the processor
        name: its name in the map

    Returns:
        it
    """
    _, addresses = built()
    ret:int = trace.peek(addresses[name], 1)

    return ret

def test_the_runtime_is_included_from_glorp() -> None:
    """
    The include names a file that ships with glorp, and its modules are
    named from glorp's own root.
    """
    image, addresses = built()

    assert (addresses["nes_boot"] == 0xC08000)
    assert (addresses["nes_ppuctrl_set"] == 0xC1B100)
    assert (image[0xFFC0:0xFFC9] == b"GLORP NES")
    assert (image[0xFFD5] == 0x21)

def test_the_vectors_reach_boot_and_the_interrupts() -> None:
    """
    Emulation's reset, NMI and IRQ go to the boot and the two stubs, in
    bank 0x00, which shows bank 0xC0.
    """
    image, addresses = built()

    def vector(offset:int) -> int:
        """
        Read one vector.

        Args:
            offset: where it is in the image

        Returns:
            the address it gives
        """
        ret:int = int.from_bytes(image[offset:offset + 2], "little")

        return ret

    assert (vector(0xFFFC) == addresses["nes_boot"] & 0xFFFF)
    assert (vector(0xFFFA) == addresses["nes_nmi"] & 0xFFFF)
    assert (vector(0xFFFE) == addresses["nes_irq"] & 0xFFFF)

def test_boot_clears_the_state_and_jumps_through_the_reset_vector() -> None:
    """
    Boot blanks the picture, clears the shims' state, copies the program's
    vectors, and jumps to its reset in bank 0x01 with the data bank there.
    """
    trace:Trace = machine()
    trace.poke(0xC1FFFA, bytes.fromhex("34c2" "00c0" "78c2"))
    trace.poke(0x0800, b"\x55" * 0x20)
    trace.db = 0
    trace.pc = 0x008000
    trace.s = 0x1F0
    trace.run(0x01C000)

    assert (trace.s == 0x1FF)
    assert (trace.db == 0x01)
    assert (trace.peek(0x2100, 1) == 0x80)
    assert (trace.peek(0x4200, 1) == 0x01)
    assert (trace.peek(0x2107, 1) == 0x19)
    assert (state(trace, "nes_toggle") == 0)
    assert (trace.peek(0x0810, 3) == 0x01C234)
    assert (trace.peek(0x0813, 3) == 0x01C000)
    assert (trace.peek(0x0816, 3) == 0x01C278)

def test_the_nmi_jumps_through_the_programs_vector() -> None:
    """
    The NMI's stub goes on to the program's handler, in bank 0x01.
    """
    trace:Trace = machine()
    trace.poke(0x0810, bytes.fromhex("34c201"))
    trace.pc = built()[1]["nes_nmi"] & 0xFFFF
    trace.run(0x01C234)

@pytest.mark.parametrize("flags", FLAGS)
@pytest.mark.parametrize(("shim", "register"), [
    ("nes_ppuctrl_sta", "a"),
    ("nes_ppuctrl_stx", "x"),
    ("nes_ppuctrl_sty", "y"),
])
def test_ppuctrl(shim:str, register:str, flags:int) -> None:
    """
    PPUCTRL's NMI bit turns the SNES's on, with the pad's auto read; its
    pattern table picks BG1's tiles; its high scroll bit is BG1's.
    Nothing the caller has changes.
    """
    trace:Trace = machine()
    trace.a, trace.x, trace.y = 0x11, 0x22, 0x33
    setattr(trace, register, 0x91)
    trace.p |= flags
    trace.poke(0x0803, b"\x40")
    before:tuple[int, ...] = registers(trace)
    written:list[tuple[Any, ...]] = call(trace, shim)

    assert (registers(trace) == before)
    assert (state(trace, "nes_ppuctrl") == 0x91)
    assert (written == [
        (0x4200, 0x81),
        (0x210B, 0x01),
        (0x210D, 0x40),
        (0x210D, 0x01),
    ])

@pytest.mark.parametrize(("value", "brightness", "screen", "left"), [
    (0x00, 0x80, 0x00, 0x11),
    (0x06, 0x80, 0x00, 0x00),
    (0x08, 0x0F, 0x01, 0x11),
    (0x10, 0x0F, 0x10, 0x11),
    (0x1A, 0x0F, 0x11, 0x10),
    (0x1E, 0x0F, 0x11, 0x00),
])
def test_ppumask(value:int, brightness:int, screen:int, left:int) -> None:
    """
    Nothing shown is a forced blank; the background is BG1 and the
    sprites are objects on the main screen. What the NES hides in the
    leftmost eight pixels is masked by window 1 over x 0 to 7.
    """
    trace:Trace = machine()
    trace.a = value
    trace.p |= w65816_trace.C
    before:tuple[int, ...] = registers(trace)
    written:list[tuple[Any, ...]] = call(trace, "nes_ppumask_sta")

    assert (registers(trace) == before)
    assert (written == [
        (0x2100, brightness),
        (0x212C, screen),
        (0x2126, 0x00),
        (0x2127, 0x07),
        (0x2123, 0x02),
        (0x2125, 0x02),
        (0x212E, left),
    ])

def test_ppuscroll_takes_x_then_y() -> None:
    """
    The first write is X, with PPUCTRL's high bit; the second is Y, set
    one less, and the toggle is back.
    """
    trace:Trace = machine()
    trace.poke(0x0800, b"\x01")
    trace.a = 0x12
    first:list[tuple[Any, ...]] = call(trace, "nes_ppuscroll_sta")
    trace.x = 0x34
    second:list[tuple[Any, ...]] = call(trace, "nes_ppuscroll_stx")

    assert (first == [(0x210D, 0x12), (0x210D, 0x01)])
    assert (second == [(0x210E, 0x33), (0x210E, 0x00)])
    assert (state(trace, "nes_toggle") == 0)
    assert (trace.a & 0xFF == 0x12)

def test_ppuaddr_takes_the_high_byte_then_the_low() -> None:
    """
    The address is kept for PPUDATA, in the PPU's 14 bits.
    """
    trace:Trace = machine()
    trace.a = 0x7F
    call(trace, "nes_ppuaddr_sta")
    trace.y = 0x22
    call(trace, "nes_ppuaddr_sty")
    _, addresses = built()

    assert (trace.peek(addresses["nes_ppu_address"], 2) == 0x3F22)

def test_ppustatus_clears_the_toggle() -> None:
    """
    A read between two writes starts them again, as on the NES.
    """
    trace:Trace = machine()
    trace.a = 0x12
    call(trace, "nes_ppuscroll_sta")
    call(trace, "nes_ppustatus_lda")
    trace.a = 0x56
    written:list[tuple[Any, ...]] = call(trace, "nes_ppuscroll_sta")

    assert (written[0] == (0x210D, 0x56))

@pytest.mark.parametrize("carry", [False, True])
@pytest.mark.parametrize(("flag", "value"), [(0x82, 0x80), (0x02, 0x00)])
@pytest.mark.parametrize(("shim", "register"), [
    ("nes_ppustatus_lda", "a"),
    ("nes_ppustatus_ldx", "x"),
    ("nes_ppustatus_ldy", "y"),
])
def test_ppustatus_loads(
    shim:str,
    register:str,
    flag:int,
    value:int,
    carry:bool,
) -> None:
    """
    The vertical blank's bit is the SNES's, and the load sets N and Z from
    it and keeps the carry and the other registers.
    """
    trace:Trace = machine()
    trace.a, trace.x, trace.y = 0x11, 0x22, 0x33
    trace.set_flag(w65816_trace.C, carry)
    trace.set_flag(w65816_trace.Z, (value != 0))
    trace.poke(RDNMI, bytes((flag,)))
    held:dict[str, int] = {"a": 0x11, "x": 0x22, "y": 0x33}
    held[register] = value
    call(trace, shim)

    assert ((trace.a & 0xFF, trace.x, trace.y) == (
        held["a"], held["x"], held["y"],
    ))
    assert (trace.has(w65816_trace.N) == (value == 0x80))
    assert (trace.has(w65816_trace.Z) == (value == 0))
    assert (trace.has(w65816_trace.C) == carry)
    assert (trace.s == STACK)

@pytest.mark.parametrize(("accumulator", "flag", "zero"), [
    (0x80, 0x80, False),
    (0x01, 0x80, True),
    (0xFF, 0x00, True),
])
def test_ppustatus_bit(accumulator:int, flag:int, zero:bool) -> None:
    """
    bit sets N and V from the status and Z from it and A, which it keeps.
    """
    trace:Trace = machine()
    trace.a = accumulator
    trace.set_flag(w65816_trace.V, True)
    trace.set_flag(w65816_trace.C, True)
    trace.poke(RDNMI, bytes((flag,)))
    call(trace, "nes_ppustatus_bit")

    assert (trace.a & 0xFF == accumulator)
    assert (trace.has(w65816_trace.N) == (flag == 0x80))
    assert (not trace.has(w65816_trace.V))
    assert (trace.has(w65816_trace.Z) == zero)
    assert (trace.has(w65816_trace.C))

def strobed(trace:Trace, pads:bytes) -> None:
    """
    Strobe the pads as an NES program does: 1, then 0.

    Args:
        trace: the processor
        pads: the SNES's auto read, 0x4218 to 0x421B
    """
    trace.poke(JOY1L, pads)
    trace.a = 0x01
    call(trace, "nes_joy1_sta")
    trace.a = 0x00
    call(trace, "nes_joy1_sta")

@pytest.mark.parametrize(("pads", "nes"), [
    (bytes.fromhex("0000" "0000"), 0x00),
    (bytes.fromhex("8000" "0000"), 0x80),
    (bytes.fromhex("4000" "0000"), 0x80),
    (bytes.fromhex("0080" "0000"), 0x40),
    (bytes.fromhex("0040" "0000"), 0x40),
    (bytes.fromhex("003f" "0000"), 0x3F),
    (bytes.fromhex("3000" "0000"), 0x00),
])
def test_the_strobe_latches_the_nes_buttons(pads:bytes, nes:int) -> None:
    """
    A or X is A, B or Y is B, Select to Right are the same bits, and L and
    R are nothing.
    """
    trace:Trace = machine()
    strobed(trace, pads)

    assert (state(trace, "nes_pads") == nes)

def test_a_strobe_of_1_alone_latches_nothing() -> None:
    """
    The pads are latched when the strobe falls.
    """
    trace:Trace = machine()
    trace.poke(JOY1L, bytes.fromhex("8000"))
    trace.x = 0x01
    call(trace, "nes_joy1_stx")

    assert (state(trace, "nes_pads") == 0)

@pytest.mark.parametrize("carry", [False, True])
def test_reads_give_a_button_each_then_1s(carry:bool) -> None:
    """
    Each read gives the next button in bit 0, A first, with 0x40 above it,
    and 1s after the eighth; N and Z are from it and the carry is kept.
    """
    trace:Trace = machine()
    strobed(trace, bytes.fromhex("4090" "0000"))
    read:list[int] = []

    for _ in range(9):
        trace.set_flag(w65816_trace.C, carry)
        call(trace, "nes_joy1_lda")
        read.append(trace.a & 0xFF)

        assert (trace.has(w65816_trace.C) == carry)
        assert (not trace.has(w65816_trace.Z))

    assert (read == [0x41, 0x41, 0x40, 0x41, 0x40, 0x40, 0x40, 0x40, 0x41])

def test_reads_by_x_and_of_the_second_pad() -> None:
    """
    lda $4016,x reads the pad X says, and $4017 the second; ldy keeps A.
    """
    trace:Trace = machine()
    strobed(trace, bytes.fromhex("0000" "8000"))
    trace.x = 0x01
    call(trace, "nes_joy1_lda_x")
    by_x:int = trace.a & 0xFF
    trace.a = 0x77
    call(trace, "nes_joy2_ldy")

    assert (by_x == 0x41)
    assert (trace.y == 0x40)
    assert (trace.a & 0xFF == 0x77)

@pytest.mark.parametrize(("mnemonic", "kind", "number", "wanted"), [
    ("sta", "absolute", 0x2000, "nes_ppuctrl_sta"),
    ("stx", "absolute", 0x2008, "nes_ppuctrl_stx"),
    ("bit", "absolute", 0x2002, "nes_ppustatus_bit"),
    ("lda", "absolute_x", 0x4016, "nes_joy1_lda_x"),
    ("ldy", "absolute", 0x4017, "nes_joy2_ldy"),
    ("sta", "absolute", 0x2007, "nes_ppudata_sta"),
    ("sta", "absolute", 0x4014, "nes_oamdma_sta"),
    ("sta", "absolute", 0x2003, "nes_oamaddr_sta"),
    ("sta", "absolute", 0x2004, None),
    ("lda", "absolute", 0x2007, None),
    ("sta", "absolute", 0x4017, "nes_joy2_sta"),
    ("sta", "absolute_x", 0x4000, "nes_sq1_vol_sta_x"),
    ("lda", "absolute", 0x4015, None),
    ("lda", "absolute_y", 0x4016, None),
    ("inc", "absolute", 0x2000, None),
])
def test_shim_of(
    mnemonic:str,
    kind:str,
    number:int,
    wanted:str|None,
) -> None:
    """
    A shim is chosen by the register, at any of its mirrors, the
    instruction and the mode; what has none is left for the translator to
    refuse.
    """
    node:Any = ast.ASTInstruction(
        "mos6502",
        mnemonic,
        [ast.ASTOperand(kind, [ast.ASTNumber(number)])],
    )
    shims:Any = glorp.nes.shims
    found:str|None = shims.shim_of(node, shims.PLACES[number])
    _, addresses = built()

    assert (found == wanted)

    if (found is not None):
        assert (found in addresses)

def test_every_register_is_a_place() -> None:
    """
    Every PPU register, at every mirror, and every address of the APU's
    and I/O's is a place, so none is copied unshimmed.
    """
    places:dict[int, str] = glorp.nes.shims.PLACES

    assert (places[0x3FFE] == "ppuaddr")
    assert (places[0x4015] == "snd_chn")
    assert (places[0x4009] == "unused")
    assert (len(places) == 0x2000 + 0x18)

def test_every_shim_is_in_the_map() -> None:
    """
    The names glorp.nes.shims gives are the map's.
    """
    _, addresses = built()
    shims:Any = glorp.nes.shims

    for name in shims.SHIMS:
        assert (shims.PREFIX + name in addresses)
