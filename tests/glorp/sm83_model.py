"""
An independent model of the SM83 for tests: one instruction at a time, on a
state that is given, worked out from the opcode's bits (the way the
processor's own documentation lays them out) and not from glorp's table.

It records what an instruction does so that a test can ask the facts
glorp's effects state: which registers and flags changed, what memory was
read and written (the stack aside), and whether a branch was taken.
"""

import dataclasses

REGISTERS:tuple[str, ...] = ("a", "b", "c", "d", "e", "h", "l")
"""
The byte registers.
"""

FLAGS:tuple[str, ...] = ("z", "n", "h", "c")
"""
The flags.
"""

SLOTS:tuple[str, ...] = ("b", "c", "d", "e", "h", "l", "(hl)", "a")
"""
The eight register slots of the encoding, in order.
"""

PAIRS:tuple[str, ...] = ("bc", "de", "hl", "sp")
"""
The register pairs a 16 bit load, inc, dec or add counts.
"""

STACK_PAIRS:tuple[str, ...] = ("bc", "de", "hl", "af")
"""
The pairs push and pop count.
"""

CONDITIONS:tuple[str, ...] = ("nz", "z", "nc", "c")
"""
The four conditions.
"""

STACK_REACH:int = 2
"""
How far from the stack pointer a push, pop, call or return touches.
"""


class Illegal(Exception):
    """
    The opcode is one the SM83 leaves undefined.
    """


@dataclasses.dataclass
class State:
    """
    The processor and what it can see.

    Attributes:
        registers: the byte registers, and sp as "sp"
        flags: z, n, h and c, each 0 or 1
        salt: what the memory holds is worked out from an address and this
        memory: bytes written, by address
        ime: the interrupt master enable
    """

    registers:dict[str, int]
    flags:dict[str, int]
    salt:int
    memory:dict[int, int] = dataclasses.field(default_factory=dict)
    ime:int = 0

    def read_byte(self, address:int) -> int:
        """
        Read memory.

        Args:
            address: where

        Returns:
            what is there
        """
        address &= 0xFFFF
        ret:int = ((address * 37) + self.salt) & 0xFF

        if (address in self.memory):
            ret = self.memory[address]

        return ret

    def copy(self) -> "State":
        """
        Make an independent copy.

        Returns:
            the copy
        """
        ret:State = State(
            dict(self.registers),
            dict(self.flags),
            self.salt,
            dict(self.memory),
            self.ime,
        )

        return ret


@dataclasses.dataclass
class Result:
    """
    What one instruction did.

    Attributes:
        state: the state after
        read: addresses read, the stack aside
        written: addresses written with a different value, the stack aside
        written_any: addresses written at all, the stack aside
        taken: whether a jump, call or return went to its target
        sp_change: how the stack pointer moved by a push, pop, call or return
    """

    state:State
    read:set[int]
    written:set[int]
    written_any:set[int]
    taken:bool
    sp_change:int


class _Run:
    """
    One instruction being run.
    """

    def __init__(self, state:State, code:bytes) -> None:
        """
        Start running.

        Args:
            state: the state before, which is left as it was
            code: the instruction's bytes
        """
        self.state:State = state.copy()
        self.before:State = state
        self.code:bytes = code
        self.read:set[int] = set()
        self.written:set[int] = set()
        self.taken:bool = False
        self.sp_change:int = 0
        self.stacked:set[int] = set()

    def register(self, name:str) -> int:
        """
        Read a register.

        Args:
            name: its name

        Returns:
            its value
        """
        ret:int = self.state.registers[name]

        return ret

    def set_register(self, name:str, value:int) -> None:
        """
        Write a register.

        Args:
            name: its name
            value: the value
        """
        self.state.registers[name] = value & 0xFF

    def pair(self, name:str) -> int:
        """
        Read a pair.

        Args:
            name: bc, de, hl, sp or af

        Returns:
            its value
        """
        ret:int

        if (name == "sp"):
            ret = self.state.registers["sp"]
        elif (name == "af"):
            ret = (self.register("a") << 8) | self.flag_byte()
        else:
            ret = (self.register(name[0]) << 8) | self.register(name[1])

        return ret

    def set_pair(self, name:str, value:int) -> None:
        """
        Write a pair.

        Args:
            name: bc, de, hl, sp or af
            value: the value
        """
        value &= 0xFFFF

        if (name == "sp"):
            self.state.registers["sp"] = value
        elif (name == "af"):
            self.set_register("a", value >> 8)
            self.set_flag_byte(value & 0xFF)
        else:
            self.set_register(name[0], value >> 8)
            self.set_register(name[1], value & 0xFF)

    def flag_byte(self) -> int:
        """
        Pack the flags as the processor's F register.

        Returns:
            the byte
        """
        flags:dict[str, int] = self.state.flags
        ret:int = (
            (flags["z"] << 7) | (flags["n"] << 6) |
            (flags["h"] << 5) | (flags["c"] << 4)
        )

        return ret

    def set_flag_byte(self, value:int) -> None:
        """
        Unpack the F register, whose low four bits are always zero.

        Args:
            value: the byte
        """
        self.state.flags = {
            "z": (value >> 7) & 1,
            "n": (value >> 6) & 1,
            "h": (value >> 5) & 1,
            "c": (value >> 4) & 1,
        }

    def set_flags(
        self,
        z:int|None,
        n:int|None,
        h:int|None,
        c:int|None,
    ) -> None:
        """
        Set the flags that are given and leave the rest.

        Args:
            z: the zero flag, or None
            n: the subtract flag, or None
            h: the half carry, or None
            c: the carry, or None
        """
        for name, value in (("z", z), ("n", n), ("h", h), ("c", c)):
            if (value is not None):
                self.state.flags[name] = int(bool(value))

    def load(self, address:int) -> int:
        """
        Read memory that is not the stack.

        Args:
            address: where

        Returns:
            the byte
        """
        address &= 0xFFFF
        self.read.add(address)
        ret:int = self.state.read_byte(address)

        return ret

    def store(self, address:int, value:int) -> None:
        """
        Write memory that is not the stack.

        Args:
            address: where
            value: the byte
        """
        address &= 0xFFFF
        self.written.add(address)
        self.state.memory[address] = value & 0xFF

    def slot(self, number:int) -> int:
        """
        Read a register slot, memory at HL included.

        Args:
            number: 0 to 7

        Returns:
            its value
        """
        name:str = SLOTS[number]
        ret:int = 0

        if (name == "(hl)"):
            ret = self.load(self.pair("hl"))
        else:
            ret = self.register(name)

        return ret

    def set_slot(self, number:int, value:int) -> None:
        """
        Write a register slot.

        Args:
            number: 0 to 7
            value: the value
        """
        name:str = SLOTS[number]

        if (name == "(hl)"):
            self.store(self.pair("hl"), value)
        else:
            self.set_register(name, value)

    def push(self, value:int) -> None:
        """
        Push a 16 bit value.

        Args:
            value: the value
        """
        sp:int = (self.register("sp") - 2) & 0xFFFF
        self.state.memory[sp] = value & 0xFF
        self.state.memory[(sp + 1) & 0xFFFF] = (value >> 8) & 0xFF
        self.stacked.update((sp, (sp + 1) & 0xFFFF))
        self.state.registers["sp"] = sp
        self.sp_change -= 2

    def pop(self) -> int:
        """
        Pop a 16 bit value.

        Returns:
            the value
        """
        sp:int = self.register("sp")
        ret:int = (
            self.state.read_byte(sp) |
            (self.state.read_byte((sp + 1) & 0xFFFF) << 8)
        )
        self.state.registers["sp"] = (sp + 2) & 0xFFFF
        self.sp_change += 2

        return ret

    def holds(self, condition:int) -> bool:
        """
        Say whether a condition holds.

        Args:
            condition: 0 to 3, for nz, z, nc and c

        Returns:
            True when it does
        """
        flags:dict[str, int] = self.state.flags
        ret:bool = bool([
            1 - flags["z"], flags["z"], 1 - flags["c"], flags["c"],
        ][condition])

        return ret

    def arithmetic(self, operation:int, value:int) -> None:
        """
        Do one of the eight accumulator operations.

        Args:
            operation: 0 to 7, for add, adc, sub, sbc, and, xor, or, cp
            value: the other operand
        """
        a:int = self.register("a")
        carry:int = 0
        result:int

        if (operation in (1, 3)):
            carry = self.state.flags["c"]

        if (operation in (0, 1)):
            total:int = a + value + carry
            result = total & 0xFF
            self.set_flags(
                result == 0, 0,
                (a & 0xF) + (value & 0xF) + carry > 0xF,
                total > 0xFF,
            )
        elif (operation in (2, 3, 7)):
            total = a - value - carry
            result = total & 0xFF
            self.set_flags(
                result == 0, 1,
                (a & 0xF) - (value & 0xF) - carry < 0,
                total < 0,
            )
        elif (operation == 4):
            result = a & value
            self.set_flags(result == 0, 0, 1, 0)
        elif (operation == 5):
            result = a ^ value
            self.set_flags(result == 0, 0, 0, 0)
        else:
            result = a | value
            self.set_flags(result == 0, 0, 0, 0)

        if (operation != 7):
            self.set_register("a", result)

    def shifted(self, operation:int, value:int) -> int:
        """
        Do one of the eight rotates and shifts of the CB page.

        Args:
            operation: 0 to 7, for rlc, rrc, rl, rr, sla, sra, swap, srl
            value: the byte

        Returns:
            the result, with the flags set
        """
        carry_in:int = self.state.flags["c"]
        carry:int
        result:int

        if (operation == 0):
            carry = value >> 7
            result = ((value << 1) | carry) & 0xFF
        elif (operation == 1):
            carry = value & 1
            result = (value >> 1) | (carry << 7)
        elif (operation == 2):
            carry = value >> 7
            result = ((value << 1) | carry_in) & 0xFF
        elif (operation == 3):
            carry = value & 1
            result = (value >> 1) | (carry_in << 7)
        elif (operation == 4):
            carry = value >> 7
            result = (value << 1) & 0xFF
        elif (operation == 5):
            carry = value & 1
            result = (value >> 1) | (value & 0x80)
        elif (operation == 6):
            carry = 0
            result = ((value << 4) | (value >> 4)) & 0xFF
        else:
            carry = value & 1
            result = value >> 1

        self.set_flags(result == 0, 0, 0, carry)

        return result

    def signed_byte(self) -> int:
        """
        Read the instruction's signed operand.

        Returns:
            -128 to 127
        """
        ret:int = int.from_bytes(self.code[1:2], "little", signed=True)

        return ret

    def jump_to(self, target:int) -> None:
        """
        Note that a jump went.

        Args:
            target: where, which the model does not follow
        """
        self.taken = True


def run(state:State, code:bytes) -> Result:
    """
    Run one instruction.

    Args:
        state: the state before, which is left as it was
        code: the instruction's bytes, with an opcode first

    Returns:
        what happened

    Raises:
        Illegal: when the opcode is undefined
    """
    running:_Run = _Run(state, code)
    opcode:int = code[0]
    block:int = opcode >> 6
    middle:int = (opcode >> 3) & 7
    low:int = opcode & 7

    if (block == 0):
        _block_zero(running, middle, low)
    elif (block == 1):
        if (opcode != 0x76):
            running.set_slot(middle, running.slot(low))
    elif (block == 2):
        running.arithmetic(middle, running.slot(low))
    else:
        _block_three(running, opcode, middle, low)

    kept:set[int] = running.stacked
    original:State = running.before
    written:set[int] = {
        address for address in running.written
        if (running.state.memory[address] != original.read_byte(address))
    }
    ret:Result = Result(
        running.state,
        running.read - kept,
        written - kept,
        running.written - kept,
        running.taken,
        running.sp_change,
    )

    return ret


def _block_zero(running:_Run, middle:int, low:int) -> None:
    """
    Run an opcode from 0x00 to 0x3F.

    Args:
        running: the run
        middle: bits 3 to 5
        low: bits 0 to 2
    """
    code:bytes = running.code
    word:int = int.from_bytes(code[1:3], "little")

    if (low == 0):
        _relative_and_misc(running, middle)
    elif (low == 1):
        pair:str = PAIRS[middle >> 1]

        if (middle % 2 == 0):
            running.set_pair(pair, word)
        else:
            hl:int = running.pair("hl")
            other:int = running.pair(pair)
            total:int = hl + other
            running.set_pair("hl", total)
            running.set_flags(
                None, 0,
                (hl & 0xFFF) + (other & 0xFFF) > 0xFFF,
                total > 0xFFFF,
            )
    elif (low == 2):
        _indirect_load(running, middle)
    elif (low == 3):
        pair = PAIRS[middle >> 1]
        step:int = -1

        if (middle % 2 == 0):
            step = 1

        running.set_pair(pair, running.pair(pair) + step)
    elif (low in (4, 5)):
        value:int = running.slot(middle)
        result:int = (value + 1) & 0xFF
        subtract:int = 0
        half:bool = ((value & 0xF) == 0xF)

        if (low == 5):
            result = (value - 1) & 0xFF
            subtract = 1
            half = ((value & 0xF) == 0)

        running.set_slot(middle, result)
        running.set_flags(result == 0, subtract, half, None)
    elif (low == 6):
        running.set_slot(middle, code[1])
    else:
        _accumulator_odds(running, middle)


def _relative_and_misc(running:_Run, middle:int) -> None:
    """
    Run 0x00, 0x08, 0x10, 0x18 and the conditional jr.

    Args:
        running: the run
        middle: bits 3 to 5
    """
    code:bytes = running.code

    if (middle == 0):
        pass
    elif (middle == 1):
        address:int = int.from_bytes(code[1:3], "little")
        sp:int = running.pair("sp")
        running.store(address, sp & 0xFF)
        running.store(address + 1, sp >> 8)
    elif (middle == 2):
        pass
    elif (middle == 3):
        running.jump_to(0)
    elif (running.holds(middle - 4)):
        running.jump_to(0)


def _indirect_load(running:_Run, middle:int) -> None:
    """
    Run the loads through bc, de and hl with a step: 0x02, 0x0A and so on.

    Args:
        running: the run
        middle: bits 3 to 5
    """
    pair:str = ("bc", "de", "hl", "hl")[middle >> 1]
    address:int = running.pair(pair)

    if (middle % 2 == 0):
        running.store(address, running.register("a"))
    else:
        running.set_register("a", running.load(address))

    if (middle >= 4):
        step:int = -1

        if (middle < 6):
            step = 1

        running.set_pair("hl", address + step)


def _accumulator_odds(running:_Run, middle:int) -> None:
    """
    Run the opcodes from 0x07 by eights: the rotates of A, daa and so on.

    Args:
        running: the run
        middle: bits 3 to 5
    """
    a:int = running.register("a")
    flags:dict[str, int] = running.state.flags

    if (middle < 4):
        carry_in:int = flags["c"]
        carry:int = a & 1
        new_bit:int = carry_in

        if (middle in (0, 2)):
            carry = a >> 7

        if (middle < 2):
            new_bit = carry

        if (middle in (0, 2)):
            result:int = ((a << 1) | new_bit) & 0xFF
        else:
            result = (a >> 1) | (new_bit << 7)

        running.set_register("a", result)
        running.set_flags(0, 0, 0, carry)
    elif (middle == 4):
        adjust:int = 0
        carry = flags["c"]

        if ((flags["h"]) or ((not flags["n"]) and ((a & 0xF) > 9))):
            adjust |= 6

        if ((flags["c"]) or ((not flags["n"]) and (a > 0x99))):
            adjust |= 0x60
            carry = 1

        result = a + adjust

        if (flags["n"]):
            result = a - adjust

        running.set_register("a", result)
        running.set_flags((result & 0xFF) == 0, None, 0, carry)
    elif (middle == 5):
        running.set_register("a", a ^ 0xFF)
        running.set_flags(None, 1, 1, None)
    elif (middle == 6):
        running.set_flags(None, 0, 0, 1)
    else:
        running.set_flags(None, 0, 0, 1 - flags["c"])


def _block_three(
    running:_Run,
    opcode:int,
    middle:int,
    low:int,
) -> None:
    """
    Run an opcode from 0xC0 to 0xFF.

    Args:
        running: the run
        opcode: the opcode
        middle: bits 3 to 5
        low: bits 0 to 2
    """
    code:bytes = running.code
    word:int = int.from_bytes(code[1:3], "little")

    if (low == 0):
        _high_and_returns(running, middle)
    elif (low == 1):
        if (middle % 2 == 0):
            running.set_pair(STACK_PAIRS[middle >> 1], running.pop())
        elif (middle == 1):
            running.pop()
            running.jump_to(0)
        elif (middle == 3):
            running.pop()
            running.state.ime = 1
            running.jump_to(0)
        elif (middle == 5):
            running.jump_to(0)
        else:
            running.set_pair("sp", running.pair("hl"))
    elif (low == 2):
        if (middle < 4):
            if (running.holds(middle)):
                running.jump_to(word)
        elif (middle == 4):
            running.store(
                0xFF00 | running.register("c"),
                running.register("a"),
            )
        elif (middle == 5):
            running.store(word, running.register("a"))
        elif (middle == 6):
            running.set_register(
                "a", running.load(0xFF00 | running.register("c")),
            )
        else:
            running.set_register("a", running.load(word))
    elif (low == 3):
        _threes(running, opcode, middle)
    elif (low == 4):
        if (middle < 4):
            if (running.holds(middle)):
                running.push(0)
                running.jump_to(word)
        else:
            raise Illegal(opcode)
    elif (low == 5):
        if (middle % 2 == 0):
            running.push(running.pair(STACK_PAIRS[middle >> 1]))
        elif (middle == 1):
            running.push(0)
            running.jump_to(word)
        else:
            raise Illegal(opcode)
    elif (low == 6):
        running.arithmetic(middle, code[1])
    else:
        running.push(0)
        running.jump_to(middle * 8)


def _high_and_returns(running:_Run, middle:int) -> None:
    """
    Run 0xC0, 0xC8 and so on: the conditional returns, ldh and the sp adds.

    Args:
        running: the run
        middle: bits 3 to 5
    """
    code:bytes = running.code

    if (middle < 4):
        if (running.holds(middle)):
            running.pop()
            running.jump_to(0)
    elif (middle == 4):
        running.store(0xFF00 | code[1], running.register("a"))
    elif (middle == 6):
        running.set_register("a", running.load(0xFF00 | code[1]))
    else:
        sp:int = running.pair("sp")
        offset:int = running.signed_byte()
        low_byte:int = code[1]
        half:bool = ((sp & 0xF) + (low_byte & 0xF)) > 0xF
        carry:bool = ((sp & 0xFF) + low_byte) > 0xFF
        running.set_flags(0, 0, half, carry)

        if (middle == 5):
            running.set_pair("sp", sp + offset)
        else:
            running.set_pair("hl", sp + offset)


def _threes(running:_Run, opcode:int, middle:int) -> None:
    """
    Run 0xC3, 0xCB, 0xF3 and 0xFB.

    Args:
        running: the run
        opcode: the opcode
        middle: bits 3 to 5

    Raises:
        Illegal: for the rest
    """
    code:bytes = running.code

    if (middle == 0):
        running.jump_to(0)
    elif (middle == 1):
        prefixed:int = code[1]
        group:int = prefixed >> 6
        number:int = (prefixed >> 3) & 7
        slot:int = prefixed & 7
        value:int = running.slot(slot)

        if (group == 0):
            running.set_slot(slot, running.shifted(number, value))
        elif (group == 1):
            running.set_flags(((value >> number) & 1) == 0, 0, 1, None)
        elif (group == 2):
            running.set_slot(slot, value & ~(1 << number))
        else:
            running.set_slot(slot, value | (1 << number))
    elif (middle == 6):
        running.state.ime = 0
    elif (middle == 7):
        running.state.ime = 1
    else:
        raise Illegal(opcode)
