"""
The SNES's hardware registers, by the names the community uses for them.

The picture chip answers at 0x2100 to 0x213F, the sound chip's four ports at
0x2140 to 0x2143, the work RAM port at 0x2180, the CPU's own registers at
0x4200 to 0x421F and the eight DMA channels at 0x4300 to 0x437F. All of them
show in banks 0x00 to 0x3F and 0x80 to 0xBF.
"""

PPU_REGISTERS:dict[str, int] = {
    "INIDISP": 0x2100,
    "OBSEL": 0x2101,
    "OAMADDL": 0x2102,
    "OAMADDH": 0x2103,
    "OAMDATA": 0x2104,
    "BGMODE": 0x2105,
    "MOSAIC": 0x2106,
    "BG1SC": 0x2107,
    "BG2SC": 0x2108,
    "BG3SC": 0x2109,
    "BG4SC": 0x210A,
    "BG12NBA": 0x210B,
    "BG34NBA": 0x210C,
    "BG1HOFS": 0x210D,
    "BG1VOFS": 0x210E,
    "BG2HOFS": 0x210F,
    "BG2VOFS": 0x2110,
    "BG3HOFS": 0x2111,
    "BG3VOFS": 0x2112,
    "BG4HOFS": 0x2113,
    "BG4VOFS": 0x2114,
    "VMAIN": 0x2115,
    "VMADDL": 0x2116,
    "VMADDH": 0x2117,
    "VMDATAL": 0x2118,
    "VMDATAH": 0x2119,
    "M7SEL": 0x211A,
    "M7A": 0x211B,
    "M7B": 0x211C,
    "M7C": 0x211D,
    "M7D": 0x211E,
    "M7X": 0x211F,
    "M7Y": 0x2120,
    "CGADD": 0x2121,
    "CGDATA": 0x2122,
    "W12SEL": 0x2123,
    "W34SEL": 0x2124,
    "WOBJSEL": 0x2125,
    "WH0": 0x2126,
    "WH1": 0x2127,
    "WH2": 0x2128,
    "WH3": 0x2129,
    "WBGLOG": 0x212A,
    "WOBJLOG": 0x212B,
    "TM": 0x212C,
    "TS": 0x212D,
    "TMW": 0x212E,
    "TSW": 0x212F,
    "CGWSEL": 0x2130,
    "CGADSUB": 0x2131,
    "COLDATA": 0x2132,
    "SETINI": 0x2133,
    "MPYL": 0x2134,
    "MPYM": 0x2135,
    "MPYH": 0x2136,
    "SLHV": 0x2137,
    "OAMDATAREAD": 0x2138,
    "VMDATALREAD": 0x2139,
    "VMDATAHREAD": 0x213A,
    "CGDATAREAD": 0x213B,
    "OPHCT": 0x213C,
    "OPVCT": 0x213D,
    "STAT77": 0x213E,
    "STAT78": 0x213F,
}
"""
The picture chip's registers. The write-twice ones (the scroll offsets, the
colour data and the mode 7 matrix) take a low byte and then a high byte at
the same address.
"""

APU_PORTS:dict[str, int] = {
    "APUIO0": 0x2140,
    "APUIO1": 0x2141,
    "APUIO2": 0x2142,
    "APUIO3": 0x2143,
}
"""
The four ports the main CPU talks to the sound CPU through. They show again
every four bytes up to 0x217F.
"""

WORK_RAM_PORT:dict[str, int] = {
    "WMDATA": 0x2180,
    "WMADDL": 0x2181,
    "WMADDM": 0x2182,
    "WMADDH": 0x2183,
}
"""
The port that reads and writes work RAM through a 17 bit address, which is
also what DMA uses to reach work RAM.
"""

CPU_REGISTERS:dict[str, int] = {
    "JOYA": 0x4016,
    "JOYB": 0x4017,
    "NMITIMEN": 0x4200,
    "WRIO": 0x4201,
    "WRMPYA": 0x4202,
    "WRMPYB": 0x4203,
    "WRDIVL": 0x4204,
    "WRDIVH": 0x4205,
    "WRDIVB": 0x4206,
    "HTIMEL": 0x4207,
    "HTIMEH": 0x4208,
    "VTIMEL": 0x4209,
    "VTIMEH": 0x420A,
    "MDMAEN": 0x420B,
    "HDMAEN": 0x420C,
    "MEMSEL": 0x420D,
    "RDNMI": 0x4210,
    "TIMEUP": 0x4211,
    "HVBJOY": 0x4212,
    "RDIO": 0x4213,
    "RDDIVL": 0x4214,
    "RDDIVH": 0x4215,
    "RDMPYL": 0x4216,
    "RDMPYH": 0x4217,
    "JOY1L": 0x4218,
    "JOY1H": 0x4219,
    "JOY2L": 0x421A,
    "JOY2H": 0x421B,
    "JOY3L": 0x421C,
    "JOY3H": 0x421D,
    "JOY4L": 0x421E,
    "JOY4H": 0x421F,
}
"""
The CPU's own registers: joypad strobe, interrupt enables, the hardware
multiplier and divider, the DMA triggers and the auto-read joypad results.
"""

DMA_CHANNEL_COUNT:int = 8
"""
How many DMA channels there are. HDMA uses the same ones.
"""

DMA_CHANNEL_BASE:int = 0x4300
"""
Where channel 0's registers start.
"""

DMA_CHANNEL_STRIDE:int = 0x10
"""
How far apart the channels' registers are.
"""

DMA_REGISTER_OFFSETS:dict[str, int] = {
    "DMAP": 0x0,
    "BBAD": 0x1,
    "A1TL": 0x2,
    "A1TH": 0x3,
    "A1B": 0x4,
    "DASL": 0x5,
    "DASH": 0x6,
    "DASB": 0x7,
    "A2AL": 0x8,
    "A2AH": 0x9,
    "NLTR": 0xA,
}
"""
Where each of a DMA channel's registers sits within the channel's block.
DASB is the indirect bank of HDMA, and the others are as DMA uses them: DMAP
the control byte, BBAD the low byte of the 0x21xx register written to, A1T
the source address and A1B its bank, DAS the byte count.
"""


DMA_WIDE:tuple[str, ...] = ("A1T", "DAS", "A2A")
"""
The stems of a DMA channel's two byte registers: the source address, the
byte count and the HDMA table's address. Each has an L byte and an H byte.
"""

WIDE_PARTS:tuple[tuple[str, ...], ...] = (
    ("L", "M", "H"),
    ("L", "H"),
)
"""
The endings of the bytes that make up one wider register, longest first: a
24 bit one such as WMADD, then a 16 bit one such as VMADD.
"""


def variables() -> list[tuple[str, int, int]]:
    """
    List every register as a name a program may use: each byte by the
    manual's name, in lowercase, and each of the wider ones whose bytes are
    next to each other (vmaddl and vmaddh, and vmadd of both) by its stem.

    Returns:
        each name, its address and its length in bytes, by address
    """
    named:dict[str, int] = {}

    for table in (
        PPU_REGISTERS,
        APU_PORTS,
        WORK_RAM_PORT,
        CPU_REGISTERS,
    ):
        for name, address in table.items():
            named[name.lower()] = address

    for channel in range(DMA_CHANNEL_COUNT):
        for name in DMA_REGISTER_OFFSETS:
            named[f"{name.lower()}{channel}"] = dma_register(channel, name)

    ret:dict[str, tuple[int, int]] = {}

    for name, address in named.items():
        ret[name] = (address, 1)

    for name, address in named.items():
        for parts in WIDE_PARTS:
            _widen(named, ret, name, address, parts)

    for channel in range(DMA_CHANNEL_COUNT):
        for stem in DMA_WIDE:
            ret[f"{stem.lower()}{channel}"] = (
                dma_register(channel, f"{stem}L"),
                2,
            )

    ordered:list[tuple[str, int, int]] = sorted(
        ((name, held[0], held[1]) for name, held in ret.items()),
        key=lambda each: (each[1], each[2], each[0]),
    )

    return ordered


def _widen(
    named:dict[str, int],
    ret:dict[str, tuple[int, int]],
    name:str,
    address:int,
    parts:tuple[str, ...],
) -> None:
    """
    Add the wider register that a byte starts, if the bytes after it are the
    rest of one.

    Args:
        named: every byte's name and address
        ret: the registers so far, by name: address and length
        name: a byte
        address: its address
        parts: the endings of the bytes of one register, lowest first
    """
    low:str = parts[0].lower()
    stem:str = name[:-len(low)]
    is_first:bool = ((name.endswith(low)) and (len(stem) > 0))

    if (is_first):
        wanted:list[str] = [f"{stem}{each.lower()}" for each in parts]
        is_whole:bool = True

        for place, each in enumerate(wanted):
            if (named.get(each) != address + place):
                is_whole = False

        if ((is_whole) and (stem not in named)):
            ret[stem] = (address, len(parts))


def dma_register(channel:int, name:str) -> int:
    """
    Find the address of one of a DMA channel's registers.

    Args:
        channel: the channel, 0 to 7
        name: the register, one of the keys of DMA_REGISTER_OFFSETS

    Returns:
        the register's address

    Raises:
        ValueError: when the channel or the name does not exist
    """
    if ((channel < 0) or (channel >= DMA_CHANNEL_COUNT)):
        raise ValueError(f"There is no DMA channel {channel}")

    if (name not in DMA_REGISTER_OFFSETS):
        raise ValueError(f"There is no DMA register {name}")

    ret:int = (
        DMA_CHANNEL_BASE +
        (channel * DMA_CHANNEL_STRIDE) +
        DMA_REGISTER_OFFSETS[name]
    )

    return ret
