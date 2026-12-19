"""
A trace of a MIPS I, for tests, in place of an emulator.

It runs some instructions and stops on any other. It has what live writes
and lowered code turn on: load delays, delay slots, the PS1's instruction
cache, the three kernel calls the parking stub makes, and calls out to
Python for functions a test makes up. It decodes words by itself, so
that it does not agree with glorp's encoder by construction. It is not a
PlayStation: no interrupts, DMA, timing or devices.
"""

import struct
from collections.abc import Callable
from typing import Optional

RAM_BYTES:int = 0x200000
"""
How much RAM there is.
"""

PHYSICAL:int = 0x1FFFFFFF
"""
What of an address is the place.
"""

WORD:int = 0xFFFFFFFF
"""
All of a word.
"""

LINE_BYTES:int = 16
"""
How long a line of the cache is.
"""

LINES:int = 256
"""
How many lines it has.
"""

BIOS_A:int = 0xA0
"""
Where the BIOS's A table is called.
"""

FLUSH_CACHE:int = 0x44
"""
FlushCache's number there.
"""

TRASHED:tuple[int, ...] = (1, 2, 3, 4, 5, 6, 7, *range(8, 16), 24, 25)
"""
What a call may leave anything in.
"""

JUNK:int = 0xDEADBEEF
"""
What it is left as.
"""

LOADS:dict[int, tuple[int, bool]] = {
    32: (1, True),
    33: (2, True),
    35: (4, False),
    36: (1, False),
    37: (2, False),
}
"""
How long each load's value is, and whether it has a sign.
"""

STORES:dict[int, int] = {40: 1, 41: 2, 43: 4}
"""
How long each store's value is.
"""


class Trace:
    """
    One made-up processor and its RAM.
    """

    def __init__(self, entry:int, stack:int) -> None:
        """
        Make one that is about to run.

        Args:
            entry: where
            stack: its stack pointer
        """
        self.ram:bytearray = bytearray(RAM_BYTES)
        self.registers:list[int] = [0] * 32
        self.registers[29] = stack
        self.hi:int = 0
        self.lo:int = 0
        self._executed:int = 0
        self._moved_at:int = -3
        self.pc:int = entry
        self.next_pc:int = entry + 4
        self.interrupts:bool = True
        self.flushes:int = 0
        self.unsafe_flushes:int = 0
        self.fetched:set[int] = set()
        self.accesses:list[tuple[str, int, int, int]] = []
        self.natives:dict[int, Callable[["Trace"], None]] = {}
        self._cache:dict[int, dict[int, int]] = {}
        self._loading:tuple[int, int]|None = None
        self._written:set[int] = set()

    def poke(self, address:int, data:bytes) -> None:
        """
        Write RAM as something outside does, leaving the cache as it was.

        Args:
            address: where
            data: what
        """
        start:int = address & PHYSICAL
        self.ram[start:start + len(data)] = data

    def peek(self, address:int, length:int) -> bytes:
        """
        Read RAM.

        Args:
            address: where
            length: how much

        Returns:
            the bytes
        """
        start:int = address & PHYSICAL
        ret:bytes = bytes(self.ram[start:start + length])

        return ret

    def word(self, address:int) -> int:
        """
        Read a word of RAM.

        Args:
            address: where

        Returns:
            it
        """
        ret:int = struct.unpack("<I", self.peek(address, 4))[0]

        return ret

    def run(self, steps:int) -> None:
        """
        Run some instructions.

        Args:
            steps: how many
        """
        for _ in range(steps):
            self.step()

    def step(self) -> None:
        """
        Run one instruction.

        Raises:
            AssertionError: on what the trace does not do
        """
        if ((self.pc & PHYSICAL) == BIOS_A):
            self._bios()
        elif (self.pc in self.natives):
            self._native()
        else:
            here:int = self.pc
            word:int = self._fetch(here)

            self.fetched.add(here & PHYSICAL)
            self.pc = self.next_pc
            self.next_pc = (self.pc + 4) & WORD

            # A load lands after the instruction that follows it.
            landing:tuple[int, int]|None = self._loading
            self._loading = None
            self._written = set()
            self._execute(here, word)

            if (landing is not None):
                if (landing[0] not in self._written):
                    self.registers[landing[0]] = landing[1]

            self.registers[0] = 0

    def _fetch(self, address:int) -> int:
        """
        Fetch through the cache, which stores never update.

        Args:
            address: where

        Returns:
            the instruction
        """
        place:int = address & PHYSICAL
        line_start:int = place - (place % LINE_BYTES)
        index:int = (line_start // LINE_BYTES) % LINES
        line:dict[int, int] = self._cache.get(index, {})

        if (place not in line):
            for held in line:
                # A line holds one place in RAM at a time.
                if ((held - (held % LINE_BYTES)) != line_start):
                    line = {}
                    break

            # A miss fills from the word asked to the end of its line.
            for at in range(place, line_start + LINE_BYTES, 4):
                line[at] = self.word(at)

            self._cache[index] = line

        ret:int = line[place]

        return ret

    def _bios(self) -> None:
        """
        Do FlushCache, and leave what a call may in what it may.

        Raises:
            AssertionError: for any other call
        """
        if (self.registers[9] != FLUSH_CACHE):
            raise AssertionError("The trace only has FlushCache")

        self._cache.clear()
        self.flushes += 1

        if (self.interrupts):
            self.unsafe_flushes += 1

        for register in TRASHED:
            self.registers[register] = JUNK

        self.hi = JUNK
        self.lo = JUNK
        self.pc = self.registers[31]
        self.next_pc = self.pc + 4

    def _native(self) -> None:
        """
        Do a function that is Python, then return from it.
        """
        called:Callable[["Trace"], None] = self.natives[self.pc]
        back:int = self.registers[31]

        # What the slot loaded has landed by the time a callee reads it.
        if (self._loading is not None):
            self.registers[self._loading[0]] = self._loading[1]
            self._loading = None

        called(self)
        self.pc = back
        self.next_pc = back + 4

    def _set(self, register:int, value:int) -> None:
        """
        Write a register.

        Args:
            register: which
            value: what
        """
        self.registers[register] = value & WORD
        self._written.add(register)

    def _execute(self, here:int, word:int) -> None:
        """
        Do one instruction.

        Args:
            here: where it is
            word: the instruction

        Raises:
            AssertionError: for one the trace does not do
        """
        self._executed += 1
        op:int = word >> 26
        rs:int = (word >> 21) & 31
        rt:int = (word >> 16) & 31
        low:int = word & 0xFFFF
        signed:int = low - ((low & 0x8000) << 1)
        left:int = self.registers[rs]
        right:int = self.registers[rt]
        target:Optional[int] = None

        match op:
            case 0:
                self._special(word, left, right)
            case 2 | 3:
                target = (
                    ((here + 4) & 0xF0000000) |
                    ((word & 0x03FFFFFF) << 2)
                )

                if (op == 3):
                    self._set(31, here + 8)
            case 4 | 5:
                if ((left == right) == (op == 4)):
                    target = here + 4 + (signed << 2)
            case 9:
                self._set(rt, left + signed)
            case 10:
                self._set(rt, int(_signed(left) < signed))
            case 11:
                self._set(rt, int(left < (signed & WORD)))
            case 12:
                self._set(rt, left & low)
            case 13:
                self._set(rt, left | low)
            case 14:
                self._set(rt, left ^ low)
            case 15:
                self._set(rt, low << 16)
            case 32 | 33 | 35 | 36 | 37:
                self._load(op, rt, (left + signed) & WORD)
            case 40 | 41 | 43:
                self._store(op, right, (left + signed) & WORD)
            case _:
                raise AssertionError(f"No {word:#010x} at {here:#x}")

        if (target is not None):
            self.next_pc = target & WORD

    def _load(self, op:int, register:int, address:int) -> None:
        """
        Begin a load, which lands one instruction on.

        Args:
            op: which load
            register: what it lands in
            address: where from

        Raises:
            AssertionError: where a load would trap
        """
        size, has_sign = LOADS[op]

        if ((address % size) != 0):
            raise AssertionError(f"A load of {size} at {address:#x}")

        value:int = int.from_bytes(
            self.peek(address, size),
            "little",
            signed=has_sign,
        ) & WORD

        self.accesses.append(("read", address, size, value))
        self._loading = (register, value)

    def _store(self, op:int, held:int, address:int) -> None:
        """
        Do a store.

        Args:
            op: which store
            held: the register's value
            address: where to

        Raises:
            AssertionError: where a store would trap
        """
        size:int = STORES[op]

        if ((address % size) != 0):
            raise AssertionError(f"A store of {size} at {address:#x}")

        value:int = held & ((1 << (size * 8)) - 1)

        self.accesses.append(("write", address, size, value))
        self.poke(address, value.to_bytes(size, "little"))

    def _special(self, word:int, left:int, right:int) -> None:
        """
        Do one of the instructions under opcode zero.

        Args:
            word: the instruction
            left: what rs holds
            right: what rt holds

        Raises:
            AssertionError: for one the trace does not do
        """
        rd:int = (word >> 11) & 31

        match (word & 63):
            case 0:
                self._set(rd, right << ((word >> 6) & 31))
            case 2:
                self._set(rd, right >> ((word >> 6) & 31))
            case 3:
                self._set(rd, _signed(right) >> ((word >> 6) & 31))
            case 4:
                self._set(rd, right << (left & 31))
            case 6:
                self._set(rd, right >> (left & 31))
            case 7:
                self._set(rd, _signed(right) >> (left & 31))
            case 8:
                self.next_pc = left
            case 9:
                self.next_pc = left
                self._set(rd, self.pc + 4)
            case 12:
                self._syscall()
            case 13:
                raise AssertionError("It ran into a break")
            case 16:
                self._moved_at = self._executed
                self._set(rd, self.hi)
            case 17:
                self.hi = left
            case 18:
                self._moved_at = self._executed
                self._set(rd, self.lo)
            case 19:
                self.lo = left
            case 24 | 25 | 26 | 27:
                self._multiply_divide(word & 63, left, right)
            case 33:
                self._set(rd, left + right)
            case 35:
                self._set(rd, left - right)
            case 36:
                self._set(rd, left & right)
            case 37:
                self._set(rd, left | right)
            case 38:
                self._set(rd, left ^ right)
            case 39:
                self._set(rd, ~(left | right))
            case 42:
                self._set(rd, int(_signed(left) < _signed(right)))
            case 43:
                self._set(rd, int(left < right))
            case _:
                raise AssertionError(f"No special {word:#010x}")

    def _multiply_divide(self, code:int, left:int, right:int) -> None:
        """
        Do a multiply or divide into HI and LO.

        Args:
            code: mult, multu, div or divu
            left: what rs holds
            right: what rt holds

        Raises:
            AssertionError: when it is too soon after HI or LO was read,
                            which spoils the read
        """
        if (self._executed - self._moved_at <= 2):
            raise AssertionError("Multiply or divide too soon after a read")

        if (code in (24, 26)):
            left = _signed(left)
            right = _signed(right)

        if (code < 26):
            product:int = left * right
            self.lo = product & WORD
            self.hi = (product >> 32) & WORD
        elif (right == 0):
            # As the R3000 answers, with no trap.
            self.lo = 1 if ((code == 26) and (left < 0)) else WORD
            self.hi = left & WORD
        else:
            quotient:int = abs(left) // abs(right)

            if ((left < 0) != (right < 0)):
                quotient = -quotient

            self.lo = quotient & WORD
            self.hi = (left - (quotient * right)) & WORD

    def _syscall(self) -> None:
        """
        Turn interrupts off or on, as the kernel does.

        Raises:
            AssertionError: for any other call
        """
        match self.registers[4]:
            case 1:
                self._set(2, int(self.interrupts))
                self.interrupts = False
            case 2:
                self.interrupts = True
            case _:
                raise AssertionError("The trace has two syscalls")

def _signed(value:int) -> int:
    """
    Read a register as signed.

    Args:
        value: what it holds

    Returns:
        that, with its sign
    """
    ret:int = value - ((value & 0x80000000) << 1)

    return ret
