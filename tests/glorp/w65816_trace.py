"""
A trace of a 65816, for tests, in place of an emulator.

It runs some instructions and stops on any other, and has its own opcodes,
so that it does not agree with glorp's table by construction. It has what
lowered code and these tests' assembly turn on: the widths, the stack, the
banks, and calls out to Python for functions a test makes up, and the
emulation mode and memory instructions the NES's shims use. It is not a
SNES: no interrupts, DMA, timing or devices.
"""

import functools
from collections.abc import Callable
from typing import Any

N:int = 0x80
"""
The negative flag.
"""

V:int = 0x40
"""
The overflow flag.
"""

M:int = 0x20
"""
The flag that makes A a byte.
"""

X:int = 0x10
"""
The flag that makes the index registers bytes.
"""

DECIMAL:int = 0x08
"""
The decimal flag.
"""

Z:int = 0x02
"""
The zero flag.
"""

C:int = 0x01
"""
The carry.
"""

BRANCHES:dict[int, tuple[int, bool]] = {
    0x90: (C, False),
    0xB0: (C, True),
    0xD0: (Z, False),
    0xF0: (Z, True),
    0x10: (N, False),
    0x30: (N, True),
    0x50: (V, False),
    0x70: (V, True),
}
"""
Each conditional branch, with the flag and what it has to be.
"""

ON_A:dict[int, tuple[str, str]] = {
    0xA9: ("lda", "immediate"),
    0xA3: ("lda", "stack"),
    0xB7: ("lda", "direct_indirect_long_y"),
    0xA7: ("lda", "direct_indirect_long"),
    0x87: ("sta", "direct_indirect_long"),
    0xB1: ("lda", "direct_indirect_y"),
    0xBF: ("lda", "long_x"),
    0xAF: ("lda", "long"),
    0xBD: ("lda", "absolute_x"),
    0xAD: ("lda", "absolute"),
    0x83: ("sta", "stack"),
    0x8F: ("sta", "long"),
    0x9D: ("sta", "absolute_x"),
    0x99: ("sta", "absolute_y"),
    0x8D: ("sta", "absolute"),
    0x69: ("adc", "immediate"),
    0x63: ("adc", "stack"),
    0xE9: ("sbc", "immediate"),
    0xE3: ("sbc", "stack"),
    0x29: ("and", "immediate"),
    0x23: ("and", "stack"),
    0x09: ("ora", "immediate"),
    0x03: ("ora", "stack"),
    0x49: ("eor", "immediate"),
    0x43: ("eor", "stack"),
    0xC9: ("cmp", "immediate"),
    0x6F: ("adc", "long"),
    0xEF: ("sbc", "long"),
    0x2F: ("and", "long"),
    0x0F: ("ora", "long"),
    0x4F: ("eor", "long"),
    0x6D: ("adc", "absolute"),
    0xED: ("sbc", "absolute"),
    0x2D: ("and", "absolute"),
    0x0D: ("ora", "absolute"),
    0x4D: ("eor", "absolute"),
    0xCD: ("cmp", "absolute"),
    0xCF: ("cmp", "long"),
    0xC3: ("cmp", "stack"),
    0xA5: ("lda", "direct"),
    0x85: ("sta", "direct"),
    0x65: ("adc", "direct"),
    0xE5: ("sbc", "direct"),
    0x25: ("and", "direct"),
    0x05: ("ora", "direct"),
    0x45: ("eor", "direct"),
    0xC5: ("cmp", "direct"),
    0xB2: ("lda", "direct_indirect"),
    0x92: ("sta", "direct_indirect"),
    0x72: ("adc", "direct_indirect"),
    0xF2: ("sbc", "direct_indirect"),
    0x32: ("and", "direct_indirect"),
    0x12: ("ora", "direct_indirect"),
    0x52: ("eor", "direct_indirect"),
    0xD2: ("cmp", "direct_indirect"),
}
"""
What works on A and an operand, and where the operand is.
"""

SHIFTS:dict[int, str] = {
    0x0A: "asl",
    0x2A: "rol",
    0x4A: "lsr",
    0x6A: "ror",
}
"""
What shifts A.
"""


MEMORY:dict[int, tuple[str, str]] = {
    0xAE: ("ldx", "absolute"),
    0xEC: ("cpx", "absolute"),
    0xE4: ("cpx", "direct"),
    0xAC: ("ldy", "absolute"),
    0x9C: ("stz", "absolute"),
    0x9E: ("stz", "absolute_x"),
    0xEE: ("inc", "absolute"),
    0x0C: ("tsb", "absolute"),
    0x2C: ("bit", "absolute"),
    0x2E: ("rol", "absolute"),
    0x4E: ("lsr", "absolute"),
    0xCE: ("dec", "absolute"),
    0x8E: ("stx", "absolute"),
    0x8C: ("sty", "absolute"),
    0x3E: ("rol", "absolute_x"),
    0xA6: ("ldx", "direct"),
    0xA4: ("ldy", "direct"),
    0x64: ("stz", "direct"),
    0xE6: ("inc", "direct"),
    0xC6: ("dec", "direct"),
    0x86: ("stx", "direct"),
    0x84: ("sty", "direct"),
}
"""
What works on memory and not A, and where.
"""


@functools.cache
def hirom_spot(address:int) -> int:
    """
    Give the one number for a place on a HiROM bus.

    Args:
        address: any number that reaches it

    Returns:
        the number: work RAM in bank 0x7E, the registers in bank 0, and
        the cartridge as banks 0xC0 to 0xFF show it
    """
    bank:int = (address >> 16) & 0xFF
    inside:int = address & 0xFFFF
    ret:int = address & 0xFFFFFF

    if (bank in (0x7E, 0x7F)):
        pass
    elif (((bank & 0x7F) < 0x40) and (inside < 0x8000)):
        ret = inside

        if (inside < 0x2000):
            ret |= 0x7E0000
    else:
        ret = 0xC00000 | ((bank & 0x3F) << 16) | inside

    return ret

@functools.cache
def spot(address:int) -> int:
    """
    Give the one number for a place on a LoROM bus.

    Args:
        address: any number that reaches it

    Returns:
        the number
    """
    bank:int = (address >> 16) & 0xFF
    inside:int = address & 0xFFFF
    ret:int = address & 0xFFFFFF

    if (bank in (0x7E, 0x7F)):
        pass
    elif (inside >= 0x8000):
        ret |= 0x800000
    elif ((bank & 0x7F) < 0x40):
        ret = inside

        if (inside < 0x2000):
            ret |= 0x7E0000
    else:
        ret &= 0x7FFFFF

    return ret


class Stopped(Exception):
    """
    The processor ran a stp, as it does in what a replacement fills.
    """


class Trace:
    """
    One processor and what it can see.
    """

    def __init__(
        self,
        pc:int,
        stack:int,
        bus:Callable[[int], int]=spot,
        emulation:bool=False,
    ) -> None:
        """
        Make one in native mode, with words everywhere, or in emulation,
        with bytes.

        Args:
            pc: where it starts, with its bank
            stack: its stack pointer
            bus: names each place, as spot does for LoROM
            emulation: whether it is in emulation mode, where the stack is
                       in page 1
        """
        self.pc:int = pc
        self.a:int = 0
        self.x:int = 0
        self.y:int = 0
        self.s:int = stack
        self.d:int = 0
        self.db:int = 0
        self.p:int = 0
        self.bus:Callable[[int], int] = bus
        self.emulation:bool = emulation
        self.memory:dict[int, int] = {}
        self.natives:dict[int, Callable[["Trace"], None]] = {}
        self.seen:list[tuple[Any, ...]] = []

        # As an interrupt would, at any instruction.
        self.spoils_below_stack:bool = False

        if (emulation):
            self.p = M | X

    def poke(self, address:int, held:bytes) -> None:
        """
        Put bytes in memory, which is not seen.

        Args:
            address: where
            held: the bytes
        """
        # Without a loop in Python, as the tests fill memory often.
        self.memory.update(zip(
            map(self.bus, range(address, address + len(held))),
            held,
        ))

    def peek(self, address:int, size:int) -> int:
        """
        Read memory, which is not seen.

        Args:
            address: where
            size: how many bytes

        Returns:
            them as one number

        Raises:
            AssertionError: where nothing was put
        """
        ret:int = 0

        for place in range(size):
            at:int = self.bus(address + place)

            assert at in self.memory, f"nothing at {at:#x}, pc {self.pc:#x}"
            ret |= self.memory[at] << (place * 8)

        return ret

    def has(self, flag:int) -> bool:
        """
        Say whether a flag is set.

        Args:
            flag: the flag

        Returns:
            True when it is
        """
        ret:bool = ((self.p & flag) != 0)

        return ret

    def set_flag(self, flag:int, is_set:bool) -> None:
        """
        Set or clear a flag.

        Args:
            flag: the flag
            is_set: which
        """
        self.p &= ~flag

        if (is_set):
            self.p |= flag

    def set_status(self, value:int) -> None:
        """
        Set every flag, with what that does to X and Y.

        Args:
            value: the flags
        """
        self.p = value & 0xFF

        if (self.has(X)):
            self.x &= 0xFF
            self.y &= 0xFF

    def push(self, value:int, size:int) -> None:
        """
        Push, the high byte first.

        Args:
            value: what
            size: how many bytes
        """
        for place in reversed(range(size)):
            self.poke(self.s, bytes(((value >> (place * 8)) & 0xFF,)))
            self.s = self._stacked(self.s - 1)

    def pull(self, size:int) -> int:
        """
        Pull.

        Args:
            size: how many bytes

        Returns:
            them as one number
        """
        ret:int = 0

        for place in range(size):
            self.s = self._stacked(self.s + 1)
            ret |= self.peek(self.s, 1) << (place * 8)

        return ret

    def _stacked(self, value:int) -> int:
        """
        Keep the stack pointer where the mode keeps it.

        Args:
            value: what it would be

        Returns:
            what it is: in page 1, in emulation
        """
        ret:int = value & 0xFFFF

        if (self.emulation):
            ret = 0x100 | (ret & 0xFF)

        return ret

    def back(self, is_far:bool) -> None:
        """
        Return from a function.

        Args:
            is_far: whether by rtl
        """
        bank:int = self.pc >> 16
        inside:int = self.pull(2)

        if (is_far):
            bank = self.pull(1)

        self.pc = (bank << 16) | ((inside + 1) & 0xFFFF)

    def run(self, end:int, most:int=300000) -> None:
        """
        Run until it gets somewhere.

        Args:
            end: where
            most: how many steps that may take
        """
        for _ in range(most):
            if (self.pc == end):
                break

            self.step()

        assert self.pc == end, f"it did not end: pc {self.pc:#x}"

    def step(self) -> None:
        """
        Run one instruction, or one made-up function.
        """
        if (self.spoils_below_stack):
            for below in range(8):
                self.poke(self.s - below, b"\xa5")

        if (self.bus(self.pc) in self.natives):
            self.natives[self.bus(self.pc)](self)
        else:
            opcode:int = self._fetch(1)

            if (opcode in BRANCHES):
                self._branch(opcode)
            elif (opcode in ON_A):
                self._on_a(*ON_A[opcode])
            elif (opcode in SHIFTS):
                self._shift(SHIFTS[opcode])
            elif (opcode in MEMORY):
                self._on_memory(*MEMORY[opcode])
            elif (not self._moved(opcode)):
                self._other(opcode)
            else:
                # It moved a register or the stack, which is all.
                pass

    def _fetch(self, size:int) -> int:
        """
        Read what is at the program counter and pass it.

        Args:
            size: how many bytes

        Returns:
            them as one number
        """
        ret:int = self.peek(self.pc, size)
        inside:int = (self.pc + size) & 0xFFFF
        self.pc = (self.pc & 0xFF0000) | inside

        return ret

    def _width(self, flag:int) -> int:
        """
        Say how many bytes a register is.

        Args:
            flag: M or X

        Returns:
            1 or 2
        """
        ret:int = 2

        if (self.has(flag)):
            ret = 1

        return ret

    def _note(self, value:int, size:int) -> None:
        """
        Set N and Z.

        Args:
            value: what of
            size: its bytes
        """
        bits:int = size * 8

        self.set_flag(Z, ((value & ((1 << bits) - 1)) == 0))
        self.set_flag(N, (((value >> (bits - 1)) & 1) == 1))

    def _set_a(self, value:int, size:int) -> None:
        """
        Set A, or its low byte, and N and Z.

        Args:
            value: the value
            size: how much of A
        """
        mask:int = (1 << (size * 8)) - 1

        self.a = (self.a & ~mask & 0xFFFF) | (value & mask)
        self._note(value, size)

    def _jump_by(self, size:int) -> None:
        """
        Take a relative branch.

        Args:
            size: the distance's bytes
        """
        distance:int = self._fetch(size)

        if (distance >= (1 << ((size * 8) - 1))):
            distance -= (1 << (size * 8))

        inside:int = (self.pc + distance) & 0xFFFF
        self.pc = (self.pc & 0xFF0000) | inside

    def _branch(self, opcode:int) -> None:
        """
        Run a conditional branch.

        Args:
            opcode: which
        """
        flag, wanted = BRANCHES[opcode]

        if (self.has(flag) == wanted):
            self._jump_by(1)
        else:
            self._fetch(1)

    def _on_a(self, name:str, mode:str) -> None:
        """
        Run what works on A and an operand.

        Args:
            name: what it does
            mode: where the operand is
        """
        size:int = self._width(M)
        address:int|None = None
        value:int = 0

        match mode:
            case "immediate":
                value = self._fetch(size)
            case "stack":
                address = (self.s + self._fetch(1)) & 0xFFFF
            case "long":
                address = self._fetch(3)
            case "direct":
                address = (self.d + self._fetch(1)) & 0xFFFF
            case "direct_indirect":
                pointer = (self.d + self._fetch(1)) & 0xFFFF
                address = ((self.db << 16) + self.peek(pointer, 2)) & 0xFFFFFF
            case "long_x":
                address = (self._fetch(3) + self.x) & 0xFFFFFF
            case "direct_indirect_long":
                pointer = (self.d + self._fetch(1)) & 0xFFFF
                address = self.peek(pointer, 3)
            case "direct_indirect_long_y":
                pointer:int = (self.d + self._fetch(1)) & 0xFFFF
                address = (self.peek(pointer, 3) + self.y) & 0xFFFFFF
            case "direct_indirect_y":
                pointer = (self.d + self._fetch(1)) & 0xFFFF
                address = (
                    (self.db << 16) + self.peek(pointer, 2) + self.y
                ) & 0xFFFFFF
            case "absolute":
                address = (self.db << 16) | self._fetch(2)
            case "absolute_y":
                address = ((self.db << 16) + self._fetch(2) + self.y)
                address &= 0xFFFFFF
            case _:
                address = ((self.db << 16) + self._fetch(2) + self.x)
                address &= 0xFFFFFF

        mask:int = (1 << (size * 8)) - 1

        if (address is not None):
            if (name == "sta"):
                value = self.a & mask
                self.poke(address, value.to_bytes(size, "little"))
            else:
                value = self.peek(address, size)

            if (mode != "stack"):
                kind:str = "read"

                if (name == "sta"):
                    kind = "write"

                self.seen.append((kind, self.bus(address), size, value))

        self._combine(name, value, size)

    def _on_memory(self, name:str, mode:str) -> None:
        """
        Run what works on memory itself, or loads an index register.

        Args:
            name: what it does
            mode: direct, absolute or absolute_x
        """
        size:int = self._width(M)
        address:int

        if (mode == "direct"):
            address = (self.d + self._fetch(1)) & 0xFFFF
        else:
            address = (self.db << 16) + self._fetch(2)

        if (mode == "absolute_x"):
            address += self.x

        address &= 0xFFFFFF

        if (name in ("ldx", "ldy", "stx", "sty", "cpx")):
            size = self._width(X)

        mask:int = (1 << (size * 8)) - 1
        held:int = 0
        value:int|None = None

        if (name not in ("stz", "stx", "sty")):
            held = self.peek(address, size)
            self.seen.append(("read", self.bus(address), size, held))

        match name:
            case "cpx":
                self.set_flag(C, (self.x >= held))
                self._note((self.x - held) & mask, size)
            case "ldx":
                self.x = held
                self._note(held, size)
            case "ldy":
                self.y = held
                self._note(held, size)
            case "stz":
                value = 0
            case "stx":
                value = self.x & mask
            case "sty":
                value = self.y & mask
            case "inc":
                value = (held + 1) & mask
                self._note(value, size)
            case "dec":
                value = (held - 1) & mask
                self._note(value, size)
            case "tsb":
                self.set_flag(Z, ((held & self.a & mask) == 0))
                value = held | (self.a & mask)
            case "bit":
                self.set_flag(Z, ((held & self.a & mask) == 0))
                self.set_flag(N, (((held >> ((size * 8) - 1)) & 1) == 1))
                self.set_flag(V, (((held >> ((size * 8) - 2)) & 1) == 1))
            case "lsr":
                value = held >> 1
                self.set_flag(C, ((held & 1) == 1))
                self._note(value, size)
            case _:
                value = ((held << 1) | (self.p & C)) & mask
                self.set_flag(C, (((held >> ((size * 8) - 1)) & 1) == 1))
                self._note(value, size)

        if (value is not None):
            self.poke(address, value.to_bytes(size, "little"))
            self.seen.append(("write", self.bus(address), size, value))

    def _combine(self, name:str, value:int, size:int) -> None:
        """
        Combine an operand with A.

        Args:
            name: how
            value: the operand
            size: its bytes
        """
        held:int = self.a & ((1 << (size * 8)) - 1)

        match name:
            case "lda":
                self._set_a(value, size)
            case "and":
                self._set_a(held & value, size)
            case "ora":
                self._set_a(held | value, size)
            case "eor":
                self._set_a(held ^ value, size)
            case "cmp":
                self.set_flag(C, (held >= value))
                self._note(held - value, size)
            case "adc":
                self._add(held, value, size)
            case "sbc":
                self._add(held, value ^ ((1 << (size * 8)) - 1), size)
            case _:
                # A store changes nothing here.
                pass

    def _add(self, held:int, value:int, size:int) -> None:
        """
        Add with the carry.

        Args:
            held: A
            value: what to add
            size: their bytes
        """
        assert not self.has(DECIMAL), "decimal"

        total:int = held + value + (self.p & C)
        bits:int = size * 8
        overflowed:int = (held ^ total) & (value ^ total)

        self.set_flag(C, (total >= (1 << bits)))
        self.set_flag(V, (((overflowed >> (bits - 1)) & 1) == 1))
        self._set_a(total, size)

    def _shift(self, name:str) -> None:
        """
        Shift A.

        Args:
            name: how
        """
        size:int = self._width(M)
        bits:int = size * 8
        held:int = self.a & ((1 << bits) - 1)
        carry:int = self.p & C
        value:int = 0
        out:int = held & 1

        match name:
            case "asl":
                value = held << 1
                out = held >> (bits - 1)
            case "rol":
                value = (held << 1) | carry
                out = held >> (bits - 1)
            case "lsr":
                value = held >> 1
            case _:
                value = (held >> 1) | (carry << (bits - 1))

        self.set_flag(C, (out == 1))
        self._set_a(value, size)

    def _moved(self, opcode:int) -> bool:
        """
        Run it if it only moves registers or uses the stack.

        Args:
            opcode: which

        Returns:
            whether it was one
        """
        ret:bool = True

        match opcode:
            case 0x08:
                self.push(self.p, 1)
            case 0x28:
                self.set_status(self.pull(1))
            case 0x48:
                self.push(self.a, self._width(M))
            case 0x68:
                width:int = self._width(M)
                self._set_a(self.pull(width), width)
            case 0xDA:
                self.push(self.x, self._width(X))
            case 0xFA:
                self.x = self.pull(self._width(X))
                self._note(self.x, self._width(X))
            case 0x5A:
                self.push(self.y, self._width(X))
            case 0x7A:
                self.y = self.pull(self._width(X))
                self._note(self.y, self._width(X))
            case 0x8B:
                self.push(self.db, 1)
            case 0xAB:
                self.db = self.pull(1)
                self._note(self.db, 1)
            case 0x0B:
                self.push(self.d, 2)
            case 0x2B:
                self.d = self.pull(2)
                self._note(self.d, 2)
            case 0xF4:
                self.push(self._fetch(2), 2)
            case 0xD4:
                pointer:int = (self.d + self._fetch(1)) & 0xFFFF
                self.push(self.peek(pointer, 2), 2)
            case 0x3B:
                self._set_a(self.s, 2)
            case 0x1B:
                self.s = self.a
            case 0xAA:
                size:int = self._width(X)
                self.x = self.a & ((1 << (size * 8)) - 1)
                self._note(self.x, size)
            case 0xA8:
                size = self._width(X)
                self.y = self.a & ((1 << (size * 8)) - 1)
                self._note(self.y, size)
            case 0x8A:
                self._set_a(self.x, self._width(M))
            case 0x98:
                self._set_a(self.y, self._width(M))
            case 0x9A:
                self.s = self._stacked(self.x)
            case 0xA2:
                size = self._width(X)
                self.x = self._fetch(size)
                self._note(self.x, size)
            case 0x1A:
                size = self._width(M)
                self._set_a((self.a + 1) & ((1 << (size * 8)) - 1), size)
            case 0x3A:
                size = self._width(M)
                self._set_a((self.a - 1) & ((1 << (size * 8)) - 1), size)
            case 0xE8 | 0xC8 | 0x88:
                size = self._width(X)
                mask:int = (1 << (size * 8)) - 1

                if (opcode == 0xE8):
                    self.x = (self.x + 1) & mask
                    self._note(self.x, size)
                elif (opcode == 0xC8):
                    self.y = (self.y + 1) & mask
                    self._note(self.y, size)
                else:
                    self.y = (self.y - 1) & mask
                    self._note(self.y, size)
            case 0xA0:
                size = self._width(X)
                self.y = self._fetch(size)
                self._note(self.y, size)
            case 0xC0:
                size = self._width(X)
                held:int = self._fetch(size)
                self.set_flag(C, (self.y >= held))
                self._note((self.y - held) & ((1 << (size * 8)) - 1), size)
            case 0xE0:
                size = self._width(X)
                held = self._fetch(size)
                self.set_flag(C, (self.x >= held))
                self._note((self.x - held) & ((1 << (size * 8)) - 1), size)
            case 0xFB:
                was:bool = self.emulation
                self.emulation = self.has(C)
                self.set_flag(C, was)

                if (self.emulation):
                    self.p |= M | X
                    self.s = 0x100 | (self.s & 0xFF)
            case 0xCA:
                size = self._width(X)
                self.x = (self.x - 1) & ((1 << (size * 8)) - 1)
                self._note(self.x, size)
            case _:
                ret = False

        return ret

    def _other(self, opcode:int) -> None:
        """
        Run what is left: flags, jumps, calls and returns.

        Args:
            opcode: which

        Raises:
            AssertionError: for what it does not have
        """
        match opcode:
            case 0x18 | 0x38:
                self.set_flag(C, (opcode == 0x38))
            case 0xC2:
                self.set_status(self.p & ~self._fetch(1))
            case 0xE2:
                self.set_status(self.p | self._fetch(1))
            case 0x80:
                self._jump_by(1)
            case 0x82:
                self._jump_by(2)
            case 0x20:
                inside:int = self._fetch(2)
                self.push((self.pc - 1) & 0xFFFF, 2)
                self.pc = (self.pc & 0xFF0000) | inside
            case 0x22:
                target:int = self._fetch(3)
                after:int = (self.pc - 1) & 0xFFFF
                self.push((self.pc & 0xFF0000) | after, 3)
                self.pc = target
            case 0x4C:
                inside = self._fetch(2)
                self.pc = (self.pc & 0xFF0000) | inside
            case 0x5C:
                self.pc = self._fetch(3)
            case 0xDC:
                self.pc = self.peek(self._fetch(2), 3)
            case 0x78:
                # There are no interrupts here to turn off.
                pass
            case 0xD8:
                self.set_flag(DECIMAL, False)
            case 0xEA:
                pass
            case 0xDB:
                raise Stopped(f"stp at {(self.pc - 1) & 0xFFFFFF:#x}")
            case 0x40:
                self.set_status(self.pull(1))
                inside = self.pull(2)
                bank = self.pc & 0xFF0000

                if (not self.emulation):
                    bank = self.pull(1) << 16

                self.pc = bank | inside
            case 0x5B:
                self.d = self.a & 0xFFFF
                self._note(self.d, 2)
            case 0xEB:
                self.a = ((self.a & 0xFF) << 8) | ((self.a >> 8) & 0xFF)
                self._note(self.a, 1)
            case 0x60:
                self.back(False)
            case 0x6B:
                self.back(True)
            case _:
                raise AssertionError(
                    f"{opcode:#04x} before {self.pc:#x} is not in the trace"
                )
