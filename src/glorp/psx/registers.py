"""
The PlayStation's hardware registers, by the names psx-spx uses for them.

They are all in the 0x1F80xxxx page, which every program reads and writes at
its physical address (the segments above show it again). The widths are the
widths the hardware is used with: the interrupt, DMA and GPU registers are
words, the timers' and the SPU's are halfwords.
"""

MEMORY_CONTROL:tuple[tuple[str, int, int], ...] = (
    ("exp1_base", 0x1F801000, 4),
    ("exp2_base", 0x1F801004, 4),
    ("exp1_delay", 0x1F801008, 4),
    ("exp3_delay", 0x1F80100C, 4),
    ("bios_delay", 0x1F801010, 4),
    ("spu_delay", 0x1F801014, 4),
    ("cdrom_delay", 0x1F801018, 4),
    ("exp2_delay", 0x1F80101C, 4),
    ("com_delay", 0x1F801020, 4),
    ("ram_size", 0x1F801060, 4),
)
"""
The memory control registers, which the BIOS sets and a program leaves.
"""

PERIPHERALS:tuple[tuple[str, int, int], ...] = (
    ("joy_data", 0x1F801040, 4),
    ("joy_stat", 0x1F801044, 4),
    ("joy_mode", 0x1F801048, 2),
    ("joy_ctrl", 0x1F80104A, 2),
    ("joy_baud", 0x1F80104E, 2),
    ("i_stat", 0x1F801070, 4),
    ("i_mask", 0x1F801074, 4),
    ("dpcr", 0x1F8010F0, 4),
    ("dicr", 0x1F8010F4, 4),
    ("cdrom0", 0x1F801800, 1),
    ("cdrom1", 0x1F801801, 1),
    ("cdrom2", 0x1F801802, 1),
    ("cdrom3", 0x1F801803, 1),
    ("gp0", 0x1F801810, 4),
    ("gpuread", 0x1F801810, 4),
    ("gp1", 0x1F801814, 4),
    ("gpustat", 0x1F801814, 4),
    ("mdec0", 0x1F801820, 4),
    ("mdec1", 0x1F801824, 4),
)
"""
The controller port, the interrupt controller, the DMA's two shared registers,
the CD-ROM's four, the GPU's two and the MDEC's two. gp0 and gp1 are what is
written, gpuread and gpustat what is read from the same addresses.
"""

DMA_CHANNELS:tuple[str, ...] = (
    "mdec_in", "mdec_out", "gpu", "cdrom", "spu", "pio", "otc",
)
"""
The DMA channels, in the order of their blocks.
"""

DMA_BASE:int = 0x1F801080
"""
Where channel 0's registers start.
"""

DMA_STRIDE:int = 0x10
"""
How far apart the channels' registers are: the base address, the block
control and the channel control, a word each.
"""

DMA_REGISTERS:tuple[tuple[str, int], ...] = (
    ("madr", 0),
    ("bcr", 4),
    ("chcr", 8),
)
"""
Each of a channel's registers, and where it is in the channel's block.
"""

TIMER_COUNT:int = 3
"""
How many timers there are.
"""

TIMER_BASE:int = 0x1F801100
"""
Where timer 0's registers start.
"""

TIMER_STRIDE:int = 0x10
"""
How far apart the timers' registers are.
"""

TIMER_REGISTERS:tuple[tuple[str, int], ...] = (
    ("counter", 0),
    ("mode", 4),
    ("target", 8),
)
"""
Each of a timer's registers, a halfword, and where it is in its block.
"""

VOICE_COUNT:int = 24
"""
How many voices the sound unit has.
"""

VOICE_BASE:int = 0x1F801C00
"""
Where voice 0's registers start.
"""

VOICE_STRIDE:int = 0x10
"""
How far apart the voices' registers are.
"""

VOICE_REGISTERS:tuple[tuple[str, int], ...] = (
    ("volume_left", 0x0),
    ("volume_right", 0x2),
    ("rate", 0x4),
    ("start", 0x6),
    ("adsr_low", 0x8),
    ("adsr_high", 0xA),
    ("adsr_volume", 0xC),
    ("repeat", 0xE),
)
"""
Each of a voice's registers, a halfword, and where it is in its block.
"""

SOUND:tuple[tuple[str, int], ...] = (
    ("spu_volume_left", 0x1F801D80),
    ("spu_volume_right", 0x1F801D82),
    ("spu_reverb_left", 0x1F801D84),
    ("spu_reverb_right", 0x1F801D86),
    ("spu_key_on_low", 0x1F801D88),
    ("spu_key_on_high", 0x1F801D8A),
    ("spu_key_off_low", 0x1F801D8C),
    ("spu_key_off_high", 0x1F801D8E),
    ("spu_modulation_low", 0x1F801D90),
    ("spu_modulation_high", 0x1F801D92),
    ("spu_noise_low", 0x1F801D94),
    ("spu_noise_high", 0x1F801D96),
    ("spu_reverb_on_low", 0x1F801D98),
    ("spu_reverb_on_high", 0x1F801D9A),
    ("spu_ended_low", 0x1F801D9C),
    ("spu_ended_high", 0x1F801D9E),
    ("spu_reverb_base", 0x1F801DA2),
    ("spu_irq_address", 0x1F801DA4),
    ("spu_transfer_address", 0x1F801DA6),
    ("spu_transfer_fifo", 0x1F801DA8),
    ("spu_control", 0x1F801DAA),
    ("spu_transfer_control", 0x1F801DAC),
    ("spu_status", 0x1F801DAE),
    ("spu_cd_volume_left", 0x1F801DB0),
    ("spu_cd_volume_right", 0x1F801DB2),
    ("spu_extern_volume_left", 0x1F801DB4),
    ("spu_extern_volume_right", 0x1F801DB6),
)
"""
The sound unit's registers that are not a voice's, each a halfword.
"""


def variables() -> list[tuple[str, int, int]]:
    """
    List every register as a name a program may use.

    Returns:
        each name, its address and its length in bytes, by address
    """
    ret:list[tuple[str, int, int]] = [
        *MEMORY_CONTROL,
        *PERIPHERALS,
    ]

    for number, channel in enumerate(DMA_CHANNELS):
        for name, offset in DMA_REGISTERS:
            ret.append((
                f"dma_{channel}_{name}",
                DMA_BASE + (number * DMA_STRIDE) + offset,
                4,
            ))

    for number in range(TIMER_COUNT):
        for name, offset in TIMER_REGISTERS:
            ret.append((
                f"timer{number}_{name}",
                TIMER_BASE + (number * TIMER_STRIDE) + offset,
                2,
            ))

    for number in range(VOICE_COUNT):
        for name, offset in VOICE_REGISTERS:
            ret.append((
                f"voice{number}_{name}",
                VOICE_BASE + (number * VOICE_STRIDE) + offset,
                2,
            ))

    for name, address in SOUND:
        ret.append((name, address, 2))

    ordered:list[tuple[str, int, int]] = sorted(
        ret,
        key=lambda each: (each[1], each[0]),
    )

    return ordered
