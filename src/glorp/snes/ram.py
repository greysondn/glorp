"""
A model of what is known about the SNES's memory and processor while a
program is being compiled.
"""

from enum import Enum

BANK_SIZE:int = 0x10000
"""
Bytes in one bank of the SNES's 24 bit address space.
"""

BANK_COUNT:int = 256
"""
Banks in the SNES's 24 bit address space.
"""

ADDRESS_SPACE_SIZE:int = 0xFFFFFF + 1
"""
Bytes in the SNES's 24 bit address space.
"""

LOW_WINDOW_SIZE:int = 0x2000
"""
Bytes in the low window that is the first 8 KB of work RAM, and shows in the
first bytes of most banks.
"""

ROM_WINDOW_START:int = 0x8000
"""
Where the ROM window starts in a bank that is not all ROM.
"""


class RAMStatus(Enum):
    """
    What is known about whether a byte of RAM is in use.
    """

    UNKNOWN = "unknown"
    """We don't know the status of the RAM."""

    EMPTY = "empty"
    """The RAM has a known status of empty."""

    FILLED = "filled"
    """The RAM has a known status of in-use."""


class RAMValueStatus(Enum):
    """
    What is known about the value of a byte of RAM.
    """

    UNKNOWN = "unknown"
    """We can't be sure of the value of the RAM right now."""

    KNOWN = "known"
    """We know the value of the RAM now."""


class RAMByte:
    """
    One byte of RAM, and what is known about it.

    A byte can be mirrored by others, which share its value and statuses: a
    change to one shows in every one of them.
    """

    def __init__(self, value:int=0x00) -> None:
        """
        Make a byte.

        Args:
            value: the byte's starting value
        """
        self._status:RAMStatus = RAMStatus.UNKNOWN
        self._value:int = 0x00
        self._value_status:RAMValueStatus = RAMValueStatus.UNKNOWN
        self._mirrors:set[RAMByte] = set()
        self._recursive_guard:bool = False

        # Set the value.
        self.value = value

        # Set the status again just to be sure.
        self.status = RAMStatus.UNKNOWN

    def add_mirror(self, other:"RAMByte") -> None:
        """
        Make another byte a mirror of this one, and this one a mirror of it.

        Args:
            other: the byte to mirror. A byte is not its own mirror.
        """
        if (other is not self):
            self._mirrors.add(other)
            other._mirrors.add(self)

    def delete(self) -> None:
        """
        Just marks this byte as empty.

        Does not set this byte's value as zero. That's because it's
        realistic in practice.
        """
        self.status = RAMStatus.EMPTY
        self.value_status = RAMValueStatus.UNKNOWN

    def reset(self) -> None:
        """
        Just marks this byte as unknown.

        Does not set this byte's value as zero. That's because it's
        realistic in practice.
        """
        self.status = RAMStatus.UNKNOWN
        self.value_status = RAMValueStatus.UNKNOWN

    @property
    def status(self) -> RAMStatus:
        """
        Whether the byte is known to be in use.

        Returns:
            the status
        """
        ret:RAMStatus = self._status

        return ret

    @status.setter
    def status(self, value:RAMStatus) -> None:
        """
        Set the status, here and in every mirror.

        Args:
            value: the new status
        """
        if (not self._recursive_guard):
            self._recursive_guard = True

            self._status = value

            for mirror in self._mirrors:
                mirror.status = value

            self._reset_recursive_guard()

    @property
    def value(self) -> int:
        """
        The byte's value.

        Returns:
            the value, 0 to 255
        """
        ret:int = self._value

        return ret

    @value.setter
    def value(self, value:int) -> None:
        """
        Set the value, here and in every mirror. The byte becomes filled and
        its value known.

        Args:
            value: the new value, 0 to 255

        Raises:
            ValueError: when the value is not a byte
        """
        if (not self._recursive_guard):
            self._recursive_guard = True

            # Constraints.
            if ((value < 0x00) or (value > 255)):
                raise ValueError(
                    "Byte must be between 0x00 and 0xFF (0 and 255)"
                )

            # Now we set it.
            self._value = value
            self._status = RAMStatus.FILLED
            self._value_status = RAMValueStatus.KNOWN

            for mirror in self._mirrors:
                mirror.value = value

            self._reset_recursive_guard()

    @property
    def value_status(self) -> RAMValueStatus:
        """
        Whether the byte's value is known.

        Returns:
            the value status
        """
        ret:RAMValueStatus = self._value_status

        return ret

    @value_status.setter
    def value_status(self, value:RAMValueStatus) -> None:
        """
        Set the value status, here and in every mirror.

        Args:
            value: the new value status
        """
        if (not self._recursive_guard):
            self._recursive_guard = True

            self._value_status = value

            for mirror in self._mirrors:
                mirror.value_status = value

            self._reset_recursive_guard()

    def _reset_recursive_guard(self) -> None:
        """
        Clear the guard that stops a change from bouncing between mirrors,
        here and in every mirror.
        """
        # Only reset if it's not been reset yet.
        if (self._recursive_guard):
            self._recursive_guard = False

            for mirror in self._mirrors:
                mirror._reset_recursive_guard()


class RAMSegment:
    """
    A run of bytes at some address, which may share its bytes with other
    segments.
    """

    def __init__(self, start:int, length:int) -> None:
        """
        Make a segment.

        Args:
            start: the address of the segment's first byte
            length: how many bytes the segment has
        """
        self.start:int = start
        """The start address of this in memory."""

        self.length:int = length
        """How many bytes this holds."""

        self.bytes:list[RAMByte] = [RAMByte()] * length
        """The internal data from this."""

    @classmethod
    def from_segment(
        cls,
        source:"RAMSegment",
        address:int,
        length:int,
    ) -> "RAMSegment":
        """
        Make a segment that shares bytes with part of another one.

        Args:
            source: the segment whose bytes are shared
            address: where the part starts
            length: how many bytes the part has

        Returns:
            the new segment
        """
        ret:RAMSegment = cls(address, length)
        swp:list[RAMByte] = source.get_byte_handles(address, length)
        ret.set_byte_handles(address, swp)

        return ret

    def get_byte_handles(self, start:int, length:int) -> list[RAMByte]:
        """
        Get the byte objects of a run of the segment.

        Args:
            start: the index of the first byte in this segment's list
            length: how many bytes to get

        Returns:
            the bytes, which are shared and not copies
        """
        ret:list[RAMByte] = self.bytes[start:(start + length)]

        return ret

    def set_byte_handles(self, start:int, bytes_:list[RAMByte]) -> None:
        """
        Put byte objects into a run of the segment.

        Args:
            start: the index of the first byte in this segment's list
            bytes_: the bytes to put, which are shared and not copied
        """
        for i in range(len(bytes_)):
            self.bytes[start + i] = bytes_[i]

    def allocate(self, address:int, length:int) -> int:
        """
        Claim a run of the segment. Not written yet.

        Args:
            address: where the run starts
            length: how many bytes to claim

        Raises:
            NotImplementedError: always, for now
        """
        raise NotImplementedError

    def allocate_any(self, length:int) -> int:
        """
        Claim a run of the segment wherever it fits, first fit. Not written
        yet.

        Args:
            length: how many bytes to claim

        Raises:
            NotImplementedError: always, for now
        """
        raise NotImplementedError

    def deallocate(self, address:int, length:int) -> None:
        """
        Mark a run of the segment as empty.

        Args:
            address: where the run starts
            length: how many bytes to free
        """
        for i in range(length):
            self.bytes[self._offset_address(address + i)].delete()

    def get_byte(self, address:int) -> RAMByte:
        """
        Get the byte object at an address.

        Args:
            address: the address, in the segment's own address space

        Returns:
            the byte
        """
        ret:RAMByte = self.bytes[self._offset_address(address)]

        return ret

    def get_value(self, address:int) -> int:
        """
        Get the value of the byte at an address.

        Args:
            address: the address, in the segment's own address space

        Returns:
            the value
        """
        ret:int = self.bytes[self._offset_address(address)].value

        return ret

    def set_value(self, address:int, value:int) -> None:
        """
        Set the value of the byte at an address.

        Args:
            address: the address, in the segment's own address space
            value: the new value
        """
        self.bytes[self._offset_address(address)].value = value

    def _offset_address(self, address:int) -> int:
        """
        Turn an address into an index into this segment's list.

        Args:
            address: the address, in the segment's own address space

        Returns:
            the index
        """
        ret:int = address - self.start

        return ret


class SnesSystemRam:
    """
    The SNES's whole 24 bit address space, with its mirrors wired up.

    This is the base mirrored model: every byte that shows in two places is
    one byte object shared by both.
    """

    def __init__(self) -> None:
        """
        Build the address space and its mirrors.
        """
        self.all:RAMSegment = RAMSegment(0, ADDRESS_SPACE_SIZE)

        # Now we can just get all the banks together.
        self.banks:list[RAMSegment] = []

        for i in range(BANK_COUNT):
            bank_start:int = i * BANK_SIZE

            bank:RAMSegment = RAMSegment.from_segment(
                self.all,
                bank_start,
                BANK_SIZE,
            )
            self.banks.append(bank)

        self._build_wram()
        self._build_hardware_registers()
        self._build_rom()

        # That should be all the virtual memory set up and mirrored.

    def _build_wram(self) -> None:
        """
        Set up the work RAM segments and its mirrors.
        """
        # Basic setup.
        self.wram_all:RAMSegment = RAMSegment.from_segment(
            self.all,
            0x7E0000,
            0x10000,
        )
        self.wram_stack:RAMSegment = RAMSegment.from_segment(
            self.all,
            0x7E0000,
            0x1FFF + 1,
        )
        self.wram_scratch:RAMSegment = RAMSegment.from_segment(
            self.all,
            0x7E2000,
            0xDFFF + 1,
        )

        # Mirroring: all of it, bank 0x7E to bank 0x7F.
        for byte_address in range(BANK_SIZE):
            left:RAMByte = self.all.get_byte(0x7E0000 + byte_address)
            right:RAMByte = self.all.get_byte(0x7F0000 + byte_address)

            left.add_mirror(right)

        # Mirroring: the first 8 KB shows in banks 0x00 to 0x3F and 0x7E to
        # 0xBF.
        for byte_address in range(LOW_WINDOW_SIZE):
            mirror_bytes:list[RAMByte] = []

            for bank_value in range(0x00, 0x40):
                mirror_address:int = (bank_value * BANK_SIZE) + byte_address
                mirror_bytes.append(self.all.get_byte(mirror_address))

            for bank_value in range(0x7E, 0xC0):
                mirror_address = (bank_value * BANK_SIZE) + byte_address
                mirror_bytes.append(self.all.get_byte(mirror_address))

            self._chain_mirrors(mirror_bytes)

    def _build_hardware_registers(self) -> None:
        """
        Set up the segments for the hardware registers, which mirror in the
        low banks.
        """
        # PPU and APU.
        self.ppu_apu:RAMSegment = RAMSegment.from_segment(
            self.all,
            0x002000,
            0x1FFF + 1,
        )
        self._mirror_common(0x2000, 0x4000)

        # Controller.
        self.controller:RAMSegment = RAMSegment.from_segment(
            self.all,
            0x4000,
            0x01FF + 1,
        )
        self._mirror_common(0x4000, 0x4200)

        # CPU and DMA.
        self.cpu_dma:RAMSegment = RAMSegment.from_segment(
            self.all,
            0x4200,
            0x1DFF + 1,
        )
        self._mirror_common(0x4200, 0x6000)

        # Expansion.
        self.expansion:RAMSegment = RAMSegment.from_segment(
            self.all,
            0x6000,
            0x1FFF + 1,
        )
        self._mirror_common(0x4200, 0x6000)

    def _build_rom(self) -> None:
        """
        Set up the ROM segment and its mirrors.
        """
        # ROM sort of defies basic setup but we can at least get all the
        # addresses together. This is sparse, you better know what you're
        # doing.
        self.rom:RAMSegment = RAMSegment(0x000000, 0x7DFFFF + 1)

        for bank_index in range(0x00, 0x3F + 1):
            swp_start:int = (bank_index * BANK_SIZE) + ROM_WINDOW_START
            swp:list[RAMByte] = self.all.get_byte_handles(
                swp_start,
                0x7FFF + 1,
            )
            self.rom.set_byte_handles(swp_start, swp)

        for bank_index in range(0x40, 0x7D + 1):
            swp_start = bank_index * BANK_SIZE
            swp = self.all.get_byte_handles(swp_start, 0xFFFF + 1)
            self.rom.set_byte_handles(swp_start, swp)

        for bank_index in range(0xFE, 0xFF + 1):
            # There's no mirrors for these two banks.
            swp_start = bank_index * BANK_SIZE
            swp = self.all.get_byte_handles(swp_start, 0xFFFF + 1)
            self.rom.set_byte_handles(swp_start, swp)

        # ROM mirroring. Think we can do it in two very similar loops.
        self._mirror_rom(0x8000, 0x00, 0x3F)
        self._mirror_rom(0x0000, 0x40, 0x7D)

    def _mirror_rom(
        self,
        first_address:int,
        first_bank:int,
        last_bank:int,
    ) -> None:
        """
        Make banks mirror the same banks plus 0x80.

        Args:
            first_address: the first address in each bank to mirror
            first_bank: the first bank to mirror
            last_bank: the last bank to mirror
        """
        for byte_address in range(first_address, 0xFFFF + 1):
            for bank_offset in range(first_bank, last_bank + 1):
                left_address:int = (BANK_SIZE * bank_offset) + byte_address
                right_address:int = 0x800000 + left_address

                left:RAMByte = self.all.get_byte(left_address)
                right:RAMByte = self.all.get_byte(right_address)

                left.add_mirror(right)

    def _mirror_common(self, range_start:int, range_end:int) -> None:
        """
        Mirror a range of addresses across banks 0x00 to 0x3F and 0x80 to
        0xBF, the way the hardware registers show.

        Args:
            range_start: the first address in each bank
            range_end: one past the last address in each bank
        """
        for byte_address in range(range_start, range_end):
            mirror_bytes:list[RAMByte] = []

            for bank_value in range(0x00, 0x40):
                mirror_address:int = (bank_value * BANK_SIZE) + byte_address
                mirror_bytes.append(self.all.get_byte(mirror_address))

            for bank_value in range(0x80, 0xC0):
                mirror_address = (bank_value * BANK_SIZE) + byte_address
                mirror_bytes.append(self.all.get_byte(mirror_address))

            self._chain_mirrors(mirror_bytes)

    def _chain_mirrors(self, mirror_bytes:list[RAMByte]) -> None:
        """
        Make each byte in a list a mirror of the next one.

        Args:
            mirror_bytes: the bytes that show the same thing
        """
        for left_index in range(len(mirror_bytes) - 1):
            left:RAMByte = mirror_bytes[left_index]
            right:RAMByte = mirror_bytes[left_index + 1]
            left.add_mirror(right)


class SnesProcessStatusRegister:
    """
    The 65816's processor status register, plus the emulation flag.

    Each flag is 0, 1, or None for "not known".
    """

    def __init__(self) -> None:
        """
        Make a register where nothing is known.
        """
        self._emulation:int|None = None
        self._carry:int|None = None
        self._zero:int|None = None
        self._irq_disable:int|None = None
        self._decimal_mode:int|None = None
        self._index_register_select:int|None = None
        self._memory_accumulator_select:int|None = None
        self._overflow:int|None = None
        self._negative:int|None = None

    def set(self, value:int) -> None:
        """
        Set every flag from a status byte.

        Args:
            value: the byte, with carry in bit 0 and negative in bit 7
        """
        # Carry.
        if ((value & 0x01) != 0):
            self._carry = 1
        else:
            self._carry = 0

        # Zero.
        if ((value & 0x02) != 0):
            self._zero = 1
        else:
            self._zero = 0

        # IRQ disable.
        if ((value & 0x04) != 0):
            self._irq_disable = 1
        else:
            self._irq_disable = 0

        # Decimal mode.
        if ((value & 0x08) != 0):
            self._decimal_mode = 1
        else:
            self._decimal_mode = 0

        # Index register select.
        if ((value & 0x10) != 0):
            self._index_register_select = 1
        else:
            self._index_register_select = 0

        # Memory / accumulator select. A clear bit here clears the index
        # register select, not this flag. That looks like a slip, but it is
        # what this has always done.
        if ((value & 0x20) != 0):
            self._memory_accumulator_select = 1
        else:
            self._index_register_select = 0

        # Overflow.
        if ((value & 0x40) != 0):
            self._overflow = 1
        else:
            self._overflow = 0

        # Negative.
        if ((value & 0x80) != 0):
            self._negative = 1
        else:
            self._negative = 0

    def get(self) -> int|None:
        """
        Pack the flags into a status byte. The emulation flag is not part
        of it.

        Returns:
            the byte, or None if any flag is not known
        """
        ret:int|None = None

        bits:list[int|None] = [
            self._carry,
            self._zero,
            self._irq_disable,
            self._decimal_mode,
            self._index_register_select,
            self._memory_accumulator_select,
            self._overflow,
            self._negative,
        ]

        # Any flag we don't know makes the whole byte unknown.
        have_none:bool = False

        for bit in bits:
            if (bit is None):
                have_none = True

        if (not have_none):
            ret = 0

            for i in range(len(bits)):
                ret += (2 ** i) * bits[i]

        return ret

    def state_unknown(self) -> None:
        """
        Forget every flag.
        """
        self._carry = None
        self._zero = None
        self._irq_disable = None
        self._decimal_mode = None
        self._index_register_select = None
        self._memory_accumulator_select = None
        self._overflow = None
        self._negative = None
        self._emulation = None

    @property
    def carry(self) -> int|None:
        """
        The carry flag.

        Returns:
            0, 1, or None if not known
        """
        ret:int|None = self._carry

        return ret

    @carry.setter
    def carry(self, value:int) -> None:
        """
        Set the carry flag.

        Args:
            value: 0 or 1
        """
        self._validate_bit(value)
        self._carry = value

    @property
    def decimal_mode(self) -> int|None:
        """
        The decimal mode flag.

        Returns:
            0, 1, or None if not known
        """
        ret:int|None = self._decimal_mode

        return ret

    @decimal_mode.setter
    def decimal_mode(self, value:int) -> None:
        """
        Set the decimal mode flag.

        Args:
            value: 0 or 1
        """
        self._validate_bit(value)
        self._decimal_mode = value

    @property
    def emulation(self) -> int|None:
        """
        The emulation flag: 1 when the CPU acts as a 6502.

        Returns:
            0, 1, or None if not known
        """
        ret:int|None = self._emulation

        return ret

    @emulation.setter
    def emulation(self, value:int) -> None:
        """
        Set the emulation flag.

        Args:
            value: 0 or 1
        """
        self._validate_bit(value)
        self._emulation = value

    @property
    def index_register_select(self) -> int|None:
        """
        The index register select flag: 1 for 8 bit index registers.

        Returns:
            0, 1, or None if not known
        """
        ret:int|None = self._index_register_select

        return ret

    @index_register_select.setter
    def index_register_select(self, value:int) -> None:
        """
        Set the index register select flag.

        Args:
            value: 0 or 1
        """
        self._validate_bit(value)
        self._index_register_select = value

    @property
    def irq_disable(self) -> int|None:
        """
        The IRQ disable flag.

        Returns:
            0, 1, or None if not known
        """
        ret:int|None = self._irq_disable

        return ret

    @irq_disable.setter
    def irq_disable(self, value:int) -> None:
        """
        Set the IRQ disable flag.

        Args:
            value: 0 or 1
        """
        self._validate_bit(value)
        self._irq_disable = value

    @property
    def memory_accumulator_select(self) -> int|None:
        """
        The memory / accumulator select flag: 1 for an 8 bit accumulator.

        Returns:
            0, 1, or None if not known
        """
        ret:int|None = self._memory_accumulator_select

        return ret

    @memory_accumulator_select.setter
    def memory_accumulator_select(self, value:int) -> None:
        """
        Set the memory / accumulator select flag.

        Args:
            value: 0 or 1
        """
        self._validate_bit(value)
        self._memory_accumulator_select = value

    @property
    def negative(self) -> int|None:
        """
        The negative flag.

        Returns:
            0, 1, or None if not known
        """
        ret:int|None = self._negative

        return ret

    @negative.setter
    def negative(self, value:int) -> None:
        """
        Set the negative flag.

        Args:
            value: 0 or 1
        """
        self._validate_bit(value)
        self._negative = value

    @property
    def overflow(self) -> int|None:
        """
        The overflow flag.

        Returns:
            0, 1, or None if not known
        """
        ret:int|None = self._overflow

        return ret

    @overflow.setter
    def overflow(self, value:int) -> None:
        """
        Set the overflow flag.

        Args:
            value: 0 or 1
        """
        self._validate_bit(value)
        self._overflow = value

    @property
    def zero(self) -> int|None:
        """
        The zero flag.

        Returns:
            0, 1, or None if not known
        """
        ret:int|None = self._zero

        return ret

    @zero.setter
    def zero(self, value:int) -> None:
        """
        Set the zero flag.

        Args:
            value: 0 or 1
        """
        self._validate_bit(value)
        self._zero = value

    def _validate_bit(self, value:int) -> None:
        """
        Make sure a value is a single bit.

        Args:
            value: the value to check

        Raises:
            ValueError: when the value is not 0 or 1
        """
        if ((value != 0) and (value != 1)):
            raise ValueError("You're setting a bit, not an integer.")


class SnesCPURegisters:
    """
    What is known about the 65816's registers.
    """

    def __init__(self) -> None:
        """
        Make a set of registers where nothing is known.
        """
        self._accumulator:int|None = None
        self._x_index:int|None = None
        self._y_index:int|None = None
        self._processor_status:SnesProcessStatusRegister = (
            SnesProcessStatusRegister()
        )
        self._stack:int|None = None
        self._program_counter:int|None = None

    def state_unknown(self) -> None:
        """
        Forget every register.
        """
        self._accumulator = None
        self._x_index = None
        self._y_index = None
        self._stack = None
        self._program_counter = None

        self._processor_status.state_unknown()


class SnesRAM:
    """
    What is known about the SNES while a program is being compiled.
    """

    def __init__(self) -> None:
        """
        Make a model where nothing is known.
        """
        self._cpu_registers:SnesCPURegisters = SnesCPURegisters()

    def state_unknown(self) -> None:
        """
        Forget everything.
        """
        self._cpu_registers.state_unknown()
