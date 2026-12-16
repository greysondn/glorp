"""
What the NES's hardware becomes on the SNES: each place a site names, and
the shim of glorp:nes_snes/map.yaml that each access to it calls.

A translation from the NES gives these to glorp.translate.site. Every
register is a place, so that one with no shim yet is refused, by the rule
that finds no translation, and not copied as it was, which on the SNES
would write whatever is at that address.
"""

from glorp.lexparse.ast import (
    ASTInstruction,
    ASTOperand,
)
from glorp.nes.memory import (
    APU_REGISTERS,
    PPU_REGISTERS,
)

PPU_MIRRORED:tuple[int, int] = (0x2000, 0x4000)
"""
Where the PPU's eight registers show, again and again: the start and the
end, which is not in it.
"""

PPU_REGISTER_COUNT:int = 8
"""
How many registers the PPU has, and so how often they repeat.
"""

PREFIX:str = "nes_"
"""
What starts each shim's name in the map.
"""

APU_RANGE:tuple[int, int] = (0x4000, 0x4018)
"""
Where the APU's and the I/O registers are, the end not in it.
"""

UNUSED:str = "unused"
"""
The name of an address there that is no register.
"""

INDEXED:str = "_x"
"""
What ends the name of a shim for an access indexed by X.
"""


def _places() -> dict[int, str]:
    """
    Name every NES register, the PPU's at each of their mirrors, and the
    addresses among the APU's that are none.

    Returns:
        each register's name, in lowercase, by its address
    """
    ret:dict[int, str] = {}
    by_number:dict[int, str] = {}

    for name, number in PPU_REGISTERS.items():
        by_number[number] = name.lower()

    for number in range(*PPU_MIRRORED):
        ret[number] = by_number[
            PPU_MIRRORED[0] + (number % PPU_REGISTER_COUNT)
        ]

    for number in range(*APU_RANGE):
        ret[number] = UNUSED

    for name, number in APU_REGISTERS.items():
        ret[number] = name.lower()

    return ret


PLACES:dict[int, str] = _places()
"""
Each NES register by its address, as glorp.translate.site takes them.
"""

SHIMS:frozenset[str] = frozenset((
    "ppuctrl_sta", "ppuctrl_stx", "ppuctrl_sty",
    "ppumask_sta", "ppumask_stx", "ppumask_sty",
    "ppuscroll_sta", "ppuscroll_stx", "ppuscroll_sty",
    "ppuaddr_sta", "ppuaddr_stx", "ppuaddr_sty",
    "ppustatus_lda", "ppustatus_ldx", "ppustatus_ldy", "ppustatus_bit",
    "joy1_sta", "joy1_stx", "joy1_sty",
    "joy1_lda", "joy1_ldx", "joy1_ldy", "joy1_lda_x",
    "joy2_lda", "joy2_ldx", "joy2_ldy",
    "ppudata_sta", "ppudata_stx", "ppudata_sty",
    "oamdma_sta", "oamdma_stx", "oamdma_sty",
    "oamaddr_sta", "oamaddr_stx", "oamaddr_sty",
))
"""
The shims there are, each the register, the instruction, and _x where it
is indexed by X, without PREFIX.
"""


APU_SHIMS:tuple[str, ...] = tuple(
    f"{register}_{form}"
    for register in (
        "sq1_vol", "sq1_sweep", "sq1_lo", "sq1_hi",
        "sq2_vol", "sq2_sweep", "sq2_lo", "sq2_hi",
        "tri_linear", "tri_lo", "tri_hi",
        "noise_vol", "noise_lo", "noise_hi",
        "dmc_freq", "dmc_raw", "dmc_start", "dmc_len",
        "snd_chn", "joy2",
    )
    for form in ("sta", "stx", "sty")
) + tuple(
    f"{register}_sta_x"
    for register in (
        "sq1_vol", "sq1_sweep", "sq1_lo", "sq1_hi",
        "sq2_vol", "sq2_sweep", "sq2_lo", "sq2_hi",
        "tri_linear", "tri_lo", "tri_hi",
        "noise_vol", "noise_lo", "noise_hi",
        "dmc_freq", "dmc_raw", "dmc_start", "dmc_len",
        "snd_chn",
    )
)
"""
The shims for the sound registers, which queue the write for the sound
chip. They are the same shape, and tools/make_nes_apu.py writes them.
"""

SHIMS = SHIMS | frozenset(APU_SHIMS)

def shim_of(node:ASTInstruction, place:str) -> str|None:
    """
    Choose the shim for an access to a register.

    Args:
        node: the instruction
        place: the register's name, from PLACES

    Returns:
        the shim's name in the map, or None where there is none
    """
    ret:str|None = None
    chosen:str = f"{place}_{node.mnemonic}"
    kind:str = ""

    if (
        (len(node.operands) == 1) and
        (isinstance(node.operands[0], ASTOperand))
    ):
        kind = node.operands[0].kind

    if (kind == "absolute_x"):
        chosen += INDEXED

    if ((kind in ("absolute", "absolute_x")) and (chosen in SHIMS)):
        ret = PREFIX + chosen

    return ret
