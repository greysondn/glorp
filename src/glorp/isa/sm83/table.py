"""
The SM83 instruction set, as the Game Boy and Game Boy Color's CPU runs it.

The SM83 is the Sharp core people loosely call "the Game Boy's Z80". It has
no shadow registers, no IX or IY, no I/O instructions and no ED or DD or FD
prefixes, and it adds a few of its own: SWAP, the high page loads (LDH), and
the post-increment loads (LD (HL+),A).

Instead of being typed out, the table is generated from the regular shape of
the encoding: the 64 register-to-register loads, the 64 ALU operations and
the whole of the CB page are patterns.

Cycles are the clock ticks the Game Boy's own manuals use, four to a machine
cycle, counted at single speed. Games that switch a Game Boy Color to double
speed run each in half the time.
"""

from enum import Enum

from glorp.isa.base import InstructionSet, Operation


class Sm83Mode(Enum):
    """
    The shapes an SM83 operand takes.
    """

    IMPLIED = "no operand byte"
    IMMEDIATE_8 = "an 8 bit constant"
    IMMEDIATE_16 = "a 16 bit constant"
    ADDRESS_16 = "a 16 bit address"
    HIGH_PAGE = "an 8 bit offset into 0xFF00-0xFFFF"
    RELATIVE = "an 8 bit signed jump offset"
    SIGNED_8 = "an 8 bit signed offset added to SP"


REGISTERS_8:list[str] = ["b", "c", "d", "e", "h", "l", "(hl)", "a"]
"""
The eight register slots of the encoding, in the order the opcodes count
them. Slot 6 is memory at HL, not a register.
"""

REGISTERS_16:list[str] = ["bc", "de", "hl", "sp"]
"""
The 16 bit register pairs LD, INC, DEC and ADD count, in order.
"""

REGISTERS_PUSH:list[str] = ["bc", "de", "hl", "af"]
"""
The pairs PUSH and POP count, in order: AF takes the place of SP.
"""

CONDITIONS:list[str] = ["nz", "z", "nc", "c"]
"""
The four conditions of a conditional jump, call or return, in order.
"""

ALU_NAMES:list[str] = [
    "add",
    "adc",
    "sub",
    "sbc",
    "and",
    "xor",
    "or",
    "cp",
]
"""
The eight accumulator operations, in the order the opcodes count them.
"""

ROTATE_NAMES:list[str] = [
    "rlc",
    "rrc",
    "rl",
    "rr",
    "sla",
    "sra",
    "swap",
    "srl",
]
"""
The eight shifts and rotates of the CB page, in order.
"""

CB_PREFIX:int = 0xCB
"""
The prefix byte that opens the second page of opcodes.
"""

ILLEGAL_OPCODES:list[int] = [
    0xD3,
    0xDB,
    0xDD,
    0xE3,
    0xE4,
    0xEB,
    0xEC,
    0xED,
    0xF4,
    0xFC,
    0xFD,
]
"""
The eleven opcodes the SM83 leaves undefined. The processor locks up on them.
"""

VECTOR_RESET_BASE:int = 0x0000
"""
Where the eight RST targets start: RST n jumps to n times 8.
"""

VECTOR_VBLANK:int = 0x0040
"""
Where the vertical blank interrupt jumps to.
"""

VECTOR_STAT:int = 0x0048
"""
Where the LCD status interrupt jumps to.
"""

VECTOR_TIMER:int = 0x0050
"""
Where the timer interrupt jumps to.
"""

VECTOR_SERIAL:int = 0x0058
"""
Where the serial interrupt jumps to.
"""

VECTOR_JOYPAD:int = 0x0060
"""
Where the joypad interrupt jumps to.
"""

ENTRY_POINT:int = 0x0100
"""
Where the boot ROM hands over to the cartridge.
"""


def _make(
    opcode:int,
    mnemonic:str,
    operands:str,
    mode:Sm83Mode,
    length:int,
    cycles:int,
    cycles_taken:int|None=None,
) -> Operation:
    """
    Build one operation record.

    Args:
        opcode: the opcode, with the CB prefix in the high byte if it has it
        mnemonic: the instruction's name
        operands: the operand as assembly source writes it
        mode: the operand's shape
        length: bytes the instruction takes, prefix included
        cycles: clock ticks, or when conditional, ticks when not taken
        cycles_taken: clock ticks when the condition is met, if it has one

    Returns:
        the operation
    """
    ret:Operation = {
        "opcode": opcode,
        "mnemonic": mnemonic,
        "mode": mode,
        "operands": operands,
        "length": length,
        "cycles": cycles,
    }

    if (cycles_taken is not None):
        ret["cycles_taken"] = cycles_taken

    return ret


def _memory_cost(register:str, plain:int, memory:int) -> int:
    """
    Pick the cycle count for an operation on a register slot: operating on
    memory at HL costs more.

    Args:
        register: the slot's name
        plain: cycles for a real register
        memory: cycles for memory at HL

    Returns:
        the cycles
    """
    ret:int = plain

    if (register == "(hl)"):
        ret = memory

    return ret


def _build_loads() -> list[Operation]:
    """
    Build the 8 bit loads between registers, 0x40 to 0x7F, and HALT, which
    takes the place of LD (HL),(HL).

    Returns:
        the operations
    """
    ret:list[Operation] = []

    for destination in range(8):
        for source in range(8):
            opcode:int = 0x40 + (destination * 8) + source

            if (opcode == 0x76):
                ret.append(
                    _make(opcode, "halt", "", Sm83Mode.IMPLIED, 1, 4)
                )
            else:
                names:str = (
                    f"{REGISTERS_8[destination]},{REGISTERS_8[source]}"
                )
                cycles:int = 4

                if ((destination == 6) or (source == 6)):
                    cycles = 8

                ret.append(
                    _make(opcode, "ld", names, Sm83Mode.IMPLIED, 1, cycles)
                )

    return ret


def _build_alu() -> list[Operation]:
    """
    Build the accumulator operations: the 64 on registers, 0x80 to 0xBF, and
    the eight on a constant, 0xC6 + 8n.

    Returns:
        the operations
    """
    ret:list[Operation] = []

    for operation in range(8):
        name:str = ALU_NAMES[operation]

        for register in range(8):
            opcode:int = 0x80 + (operation * 8) + register
            cycles:int = _memory_cost(REGISTERS_8[register], 4, 8)

            ret.append(
                _make(
                    opcode,
                    name,
                    f"a,{REGISTERS_8[register]}",
                    Sm83Mode.IMPLIED,
                    1,
                    cycles,
                )
            )

        ret.append(
            _make(
                0xC6 + (operation * 8),
                name,
                "a,d8",
                Sm83Mode.IMMEDIATE_8,
                2,
                8,
            )
        )

    return ret


def _build_register_ops() -> list[Operation]:
    """
    Build the operations whose opcode counts through the register slots or
    pairs: INC, DEC, LD with a constant, the 16 bit loads, INC, DEC, ADD HL,
    PUSH, POP and RST.

    Returns:
        the operations
    """
    ret:list[Operation] = []

    for slot in range(8):
        register:str = REGISTERS_8[slot]

        ret.append(
            _make(
                0x04 + (slot * 8),
                "inc",
                register,
                Sm83Mode.IMPLIED,
                1,
                _memory_cost(register, 4, 12),
            )
        )
        ret.append(
            _make(
                0x05 + (slot * 8),
                "dec",
                register,
                Sm83Mode.IMPLIED,
                1,
                _memory_cost(register, 4, 12),
            )
        )
        ret.append(
            _make(
                0x06 + (slot * 8),
                "ld",
                f"{register},d8",
                Sm83Mode.IMMEDIATE_8,
                2,
                _memory_cost(register, 8, 12),
            )
        )

    for pair in range(4):
        name:str = REGISTERS_16[pair]
        base:int = pair * 16

        ret.append(
            _make(
                0x01 + base,
                "ld",
                f"{name},d16",
                Sm83Mode.IMMEDIATE_16,
                3,
                12,
            )
        )
        ret.append(
            _make(0x03 + base, "inc", name, Sm83Mode.IMPLIED, 1, 8)
        )
        ret.append(
            _make(0x0B + base, "dec", name, Sm83Mode.IMPLIED, 1, 8)
        )
        ret.append(
            _make(0x09 + base, "add", f"hl,{name}", Sm83Mode.IMPLIED, 1, 8)
        )
        ret.append(
            _make(
                0xC1 + base,
                "pop",
                REGISTERS_PUSH[pair],
                Sm83Mode.IMPLIED,
                1,
                12,
            )
        )
        ret.append(
            _make(
                0xC5 + base,
                "push",
                REGISTERS_PUSH[pair],
                Sm83Mode.IMPLIED,
                1,
                16,
            )
        )

    for target in range(8):
        ret.append(
            _make(
                0xC7 + (target * 8),
                "rst",
                f"{target * 8:02x}h",
                Sm83Mode.IMPLIED,
                1,
                16,
            )
        )

    return ret


def _build_flow() -> list[Operation]:
    """
    Build the jumps, calls and returns, conditional and not.

    Returns:
        the operations
    """
    ret:list[Operation] = [
        _make(0x18, "jr", "r8", Sm83Mode.RELATIVE, 2, 12),
        _make(0xC3, "jp", "a16", Sm83Mode.ADDRESS_16, 3, 16),
        _make(0xE9, "jp", "hl", Sm83Mode.IMPLIED, 1, 4),
        _make(0xCD, "call", "a16", Sm83Mode.ADDRESS_16, 3, 24),
        _make(0xC9, "ret", "", Sm83Mode.IMPLIED, 1, 16),
        _make(0xD9, "reti", "", Sm83Mode.IMPLIED, 1, 16),
    ]

    for condition in range(4):
        name:str = CONDITIONS[condition]

        ret.append(
            _make(
                0x20 + (condition * 8),
                "jr",
                f"{name},r8",
                Sm83Mode.RELATIVE,
                2,
                8,
                12,
            )
        )
        ret.append(
            _make(
                0xC0 + (condition * 8),
                "ret",
                name,
                Sm83Mode.IMPLIED,
                1,
                8,
                20,
            )
        )
        ret.append(
            _make(
                0xC2 + (condition * 8),
                "jp",
                f"{name},a16",
                Sm83Mode.ADDRESS_16,
                3,
                12,
                16,
            )
        )
        ret.append(
            _make(
                0xC4 + (condition * 8),
                "call",
                f"{name},a16",
                Sm83Mode.ADDRESS_16,
                3,
                12,
                24,
            )
        )

    return ret


def _build_odds() -> list[Operation]:
    """
    Build the operations that follow no pattern.

    Returns:
        the operations
    """
    ret:list[Operation] = [
        _make(0x00, "nop", "", Sm83Mode.IMPLIED, 1, 4),
        _make(0x10, "stop", "", Sm83Mode.IMPLIED, 2, 4),
        _make(0x02, "ld", "(bc),a", Sm83Mode.IMPLIED, 1, 8),
        _make(0x12, "ld", "(de),a", Sm83Mode.IMPLIED, 1, 8),
        _make(0x22, "ld", "(hl+),a", Sm83Mode.IMPLIED, 1, 8),
        _make(0x32, "ld", "(hl-),a", Sm83Mode.IMPLIED, 1, 8),
        _make(0x0A, "ld", "a,(bc)", Sm83Mode.IMPLIED, 1, 8),
        _make(0x1A, "ld", "a,(de)", Sm83Mode.IMPLIED, 1, 8),
        _make(0x2A, "ld", "a,(hl+)", Sm83Mode.IMPLIED, 1, 8),
        _make(0x3A, "ld", "a,(hl-)", Sm83Mode.IMPLIED, 1, 8),
        _make(0x07, "rlca", "", Sm83Mode.IMPLIED, 1, 4),
        _make(0x0F, "rrca", "", Sm83Mode.IMPLIED, 1, 4),
        _make(0x17, "rla", "", Sm83Mode.IMPLIED, 1, 4),
        _make(0x1F, "rra", "", Sm83Mode.IMPLIED, 1, 4),
        _make(0x08, "ld", "(a16),sp", Sm83Mode.ADDRESS_16, 3, 20),
        _make(0x27, "daa", "", Sm83Mode.IMPLIED, 1, 4),
        _make(0x2F, "cpl", "", Sm83Mode.IMPLIED, 1, 4),
        _make(0x37, "scf", "", Sm83Mode.IMPLIED, 1, 4),
        _make(0x3F, "ccf", "", Sm83Mode.IMPLIED, 1, 4),
        _make(0xE0, "ldh", "(a8),a", Sm83Mode.HIGH_PAGE, 2, 12),
        _make(0xF0, "ldh", "a,(a8)", Sm83Mode.HIGH_PAGE, 2, 12),
        _make(0xE2, "ld", "(c),a", Sm83Mode.IMPLIED, 1, 8),
        _make(0xF2, "ld", "a,(c)", Sm83Mode.IMPLIED, 1, 8),
        _make(0xEA, "ld", "(a16),a", Sm83Mode.ADDRESS_16, 3, 16),
        _make(0xFA, "ld", "a,(a16)", Sm83Mode.ADDRESS_16, 3, 16),
        _make(0xE8, "add", "sp,e8", Sm83Mode.SIGNED_8, 2, 16),
        _make(0xF8, "ld", "hl,sp+e8", Sm83Mode.SIGNED_8, 2, 12),
        _make(0xF9, "ld", "sp,hl", Sm83Mode.IMPLIED, 1, 8),
        _make(0xF3, "di", "", Sm83Mode.IMPLIED, 1, 4),
        _make(0xFB, "ei", "", Sm83Mode.IMPLIED, 1, 4),
    ]

    return ret


def _build_cb_page() -> list[Operation]:
    """
    Build the CB page: the shifts and rotates, BIT, RES and SET. Every
    opcode in it is two bytes, the prefix and then the opcode.

    Returns:
        the operations
    """
    ret:list[Operation] = []

    for number in range(256):
        group:int = number // 8
        register:str = REGISTERS_8[number % 8]
        opcode:int = (CB_PREFIX * 0x100) + number

        if (group < 8):
            ret.append(
                _make(
                    opcode,
                    ROTATE_NAMES[group],
                    register,
                    Sm83Mode.IMPLIED,
                    2,
                    _memory_cost(register, 8, 16),
                )
            )
        else:
            bit:int = group % 8
            name:str = ["bit", "res", "set"][(group // 8) - 1]
            memory_cycles:int = 16

            if (name == "bit"):
                memory_cycles = 12

            ret.append(
                _make(
                    opcode,
                    name,
                    f"{bit},{register}",
                    Sm83Mode.IMPLIED,
                    2,
                    _memory_cost(register, 8, memory_cycles),
                )
            )

    return ret


def build_operations() -> list[Operation]:
    """
    Build every operation the SM83 has.

    Returns:
        the 244 operations on the first page and the 256 on the CB page,
        sorted by opcode
    """
    ret:list[Operation] = []

    ret.extend(_build_loads())
    ret.extend(_build_alu())
    ret.extend(_build_register_ops())
    ret.extend(_build_flow())
    ret.extend(_build_odds())
    ret.extend(_build_cb_page())

    ret.sort(key=_opcode_of)

    return ret


def _opcode_of(operation:Operation) -> int:
    """
    Give an operation's opcode, for sorting.

    Args:
        operation: the operation

    Returns:
        its opcode
    """
    ret:int = operation["opcode"]

    return ret


ISA:InstructionSet = InstructionSet(
    "SM83",
    build_operations(),
    ILLEGAL_OPCODES,
)
"""
The SM83's instruction set.
"""
