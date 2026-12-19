"""
Write the NES sound register shims of glorp:nes_snes: one function for each
register and each store that can reach it, in
src/glorp/runtime/nes_snes/apu.glorp, and their entries in map.yaml between
its markers.

There are many and each is a few lines of the same shape, with the register
that it queues a write to, so they are written by this and not by hand.
Run it from the repository's root when the shape or the registers change.
"""

import pathlib

ROOT:pathlib.Path = pathlib.Path(__file__).resolve().parent.parent
RUNTIME:pathlib.Path = ROOT / "src" / "glorp" / "runtime" / "nes_snes"

REGISTERS:list[tuple[str, int]] = [
    ("sq1_vol", 0x00), ("sq1_sweep", 0x01), ("sq1_lo", 0x02),
    ("sq1_hi", 0x03), ("sq2_vol", 0x04), ("sq2_sweep", 0x05),
    ("sq2_lo", 0x06), ("sq2_hi", 0x07), ("tri_linear", 0x08),
    ("tri_lo", 0x0A), ("tri_hi", 0x0B), ("noise_vol", 0x0C),
    ("noise_lo", 0x0E), ("noise_hi", 0x0F), ("dmc_freq", 0x10),
    ("dmc_raw", 0x11), ("dmc_start", 0x12), ("dmc_len", 0x13),
    ("snd_chn", 0x15), ("joy2", 0x17),
]
"""
Each register that is the sound chip's: the name glorp.nes.memory gives it,
in lowercase, and its number in the ring (its address less 0x4000).
"""

START:int = 0xC18A00
"""
Where the first shim is, in the lower half of bank 0xC1.
"""

BEGIN:str = "    # begin apu shims, written by tools/make_nes_apu.py\n"
END:str = "    # end apu shims\n"

FORMS:list[tuple[str, int]] = [("sta", 0x20), ("stx", 0x20), ("sty", 0x20)]
"""
Each store, and the room its shim has.
"""

INDEXED_ROOM:int = 0x30
"""
The room of the shim of an indexed store.
"""

PRELUDE:str = """# Each keeps A, X, Y and the flags. The value is in A, or X or Y; it and the
# register's number go in the ring at the write's index, which then moves on,
# and the pump is woken.
@inline
def forward_sta(register):
    asm.assume(e(1), db(NES_BANK), dp(0))
    asm.php()
    asm.phx()
    asm.ldx(absolute(nes_apu_write))
    asm.sta(absolute_x(nes_apu_values))
    asm.pha()
    asm.lda(imm8(register))
    asm.sta(absolute_x(nes_apu_registers))
    asm.inx()
    asm.stx(absolute(nes_apu_write))
    asm.jsr(absolute(nes_apu_wake))
    asm.pla()
    asm.plx()
    asm.plp()
    asm.rts()

@inline
def forward_stx(register):
    asm.assume(e(1), db(NES_BANK), dp(0))
    asm.php()
    asm.pha()
    asm.phx()
    asm.txa()
    asm.ldx(absolute(nes_apu_write))
    asm.sta(absolute_x(nes_apu_values))
    asm.lda(imm8(register))
    asm.sta(absolute_x(nes_apu_registers))
    asm.inx()
    asm.stx(absolute(nes_apu_write))
    asm.jsr(absolute(nes_apu_wake))
    asm.plx()
    asm.pla()
    asm.plp()
    asm.rts()

@inline
def forward_sty(register):
    asm.assume(e(1), db(NES_BANK), dp(0))
    asm.php()
    asm.pha()
    asm.phx()
    asm.tya()
    asm.ldx(absolute(nes_apu_write))
    asm.sta(absolute_x(nes_apu_values))
    asm.lda(imm8(register))
    asm.sta(absolute_x(nes_apu_registers))
    asm.inx()
    asm.stx(absolute(nes_apu_write))
    asm.jsr(absolute(nes_apu_wake))
    asm.plx()
    asm.pla()
    asm.plp()
    asm.rts()

# sta register,x: the register is the base and X.
@inline
def forward_sta_x(register):
    asm.assume(e(1), db(NES_BANK), dp(0))
    asm.php()
    asm.phx()
    asm.pha()
    asm.txa()
    asm.clc()
    asm.adc(imm8(register))
    asm.ldx(absolute(nes_apu_write))
    asm.sta(absolute_x(nes_apu_registers))
    asm.pla()
    asm.sta(absolute_x(nes_apu_values))
    asm.inx()
    asm.stx(absolute(nes_apu_write))
    asm.pha()
    asm.jsr(absolute(nes_apu_wake))
    asm.pla()
    asm.plx()
    asm.plp()
    asm.rts()
"""
"""
The four shapes, as they are in the source.
"""

def names() -> list[tuple[str, int, str, int]]:
    """
    List every shim.

    Returns:
        for each its name, the register's number, the form (the
        instruction, or sta_x) and its room
    """
    ret:list[tuple[str, int, str, int]] = []

    for register, number in REGISTERS:
        for form, room in FORMS:
            ret.append((f"{register}_{form}", number, form, room))

    for register, number in REGISTERS:
        if (register != "joy2"):
            ret.append((f"{register}_sta_x", number, "sta_x", INDEXED_ROOM))

    return ret

def glorp_text() -> str:
    """
    Write the shims' source.

    Returns:
        it
    """
    lines:list[str] = [
        "# The shims for the NES's sound registers: each queues the write, the",
        "# register's number and the value, in a ring that the SNES's IRQ sends",
        "# on to the sound chip. Written by tools/make_nes_apu.py: change that, not",
        "# this.",
        "",
        "@constant()",
        "NES_BANK = 0x01",
        "",
        PRELUDE,
    ]

    for name, number, form, _ in names():
        lines.append(f"def {name}():")
        lines.append(f"    forward_{form}({number})")
        lines.append("")

    return "\n".join(lines)

def map_text() -> str:
    """
    Write the shims' entries of the map.

    Returns:
        them
    """
    ret:str = BEGIN
    address:int = START

    for name, _, _, room in names():
        ret += (
            f"    -   {{name: nes_{name}, address: 0x{address:06X}, "
            f"length: 0x{room:X},\n"
            f"        bank: rom, action: {{type: replace,\n"
            f"            body: nes_snes.apu::{name}}}}}\n"
        )
        address += room

    ret += END

    return ret

def main() -> None:
    """
    Write both files.
    """
    (RUNTIME / "apu.glorp").write_text(glorp_text(), encoding="utf-8")
    path:pathlib.Path = RUNTIME / "map.yaml"
    text:str = path.read_text(encoding="utf-8")
    new:str = map_text()

    if (BEGIN in text):
        head, rest = text.split(BEGIN, 1)
        _, tail = rest.split(END, 1)
        text = head + new + tail
    else:
        text = text.replace("bodies:\n", new + "bodies:\n", 1)

    path.write_text(text, encoding="utf-8")

if (__name__ == "__main__"):
    main()
