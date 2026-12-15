"""
The SNES compiler: assembles a program into a cartridge image.

Only enough of the 65816 is covered to write the start-up code so far.
"""

from enum import Enum
from typing import Any

from ..lexparse.ast import AST
from .ram import SnesRAM
from .rom import SnesROM

RESET_VECTOR_OFFSET:int = 0x7FFC
"""
Where the reset vector is in a LoROM image.
"""

CODE_START_ADDRESS:int = 0x8000
"""
Where code starts in a LoROM image.
"""

OUTPUT_PATH:str = "grey.smc"
"""
The file the compiler writes its image to.
"""


class SnesAddressMode(Enum):
    """
    The 65816's addressing modes.
    """

    ABSOLUTE = "absolute"
    ABSOLUTE_INDEXED_BY_X = "absolute indexed by x"
    ABSOLUTE_INDEXED_BY_Y = "absolute indexed by y"
    ABSOLUTE_LONG = "absolute_long"
    ABSOLUTE_LONG_INDEXED_BY_X = "absolute long indexed by x"
    DIRECT_PAGE = "direct page"
    DIRECT_PAGE_INDEXED_BY_X = "direct page indexed by x"
    DIRECT_PAGE_INDEXED_BY_Y = "direct page indexed by y"
    DIRECT_PAGE_INDEXED_INDIRECT_BY_X = "direct page indexed indirect by x"
    DIRECT_PAGE_INDIRECT = "direct page indirect"
    DIRECT_PAGE_INDIRECT_LONG = "direct page indirect long"
    DIRECT_PAGE_INDIRECT_LONG_INDEXED_BY_Y = (
        "direct page indirect long indexed by y"
    )
    IMMEDIATE = "immediate"
    IMPLIED = "implied"
    STACK_RELATIVE = "stack relative"
    STACK_RELATIVE_INDIRECT_INDEXED_BY_Y = (
        "stack_relative_indirect_indexed_by_y"
    )


OPS_BY_MENUMONIC_THEN_MODE:dict[str, dict[SnesAddressMode, int]] = {
    "clc": {
        SnesAddressMode.IMPLIED: 0x18,
    },
    "lda": {
        SnesAddressMode.ABSOLUTE_LONG: 0xAF,
        SnesAddressMode.IMMEDIATE: 0xA9,
    },
    "nop": {
        SnesAddressMode.IMPLIED: 0xEA,
    },
    "rep": {
        SnesAddressMode.IMMEDIATE: 0xE2,
    },
    "sec": {
        SnesAddressMode.IMPLIED: 0x38,
    },
    "sei": {
        SnesAddressMode.IMPLIED: 0x78,
    },
    "sep": {
        SnesAddressMode.IMMEDIATE: 0xE2,
    },
    "sta": {
        SnesAddressMode.ABSOLUTE: 0x8D,
        SnesAddressMode.ABSOLUTE_LONG: 0xAF,
    },
    "tcd": {
        SnesAddressMode.IMPLIED: 0x5B,
    },
    "xce": {
        SnesAddressMode.IMPLIED: 0xFB,
    },
}
"""
dict[mnemonic, dict[mode, opcode]]
"""


class SnesCompiler:
    """
    Assembles a program into a SNES cartridge image.
    """

    def __init__(self) -> None:
        """
        Make a compiler with an empty program and a blank cartridge.
        """
        self.src:AST = AST()
        self.rom:SnesROM = SnesROM()
        self.ram:SnesRAM = SnesRAM()

    def helper_start_segment(self, name:str) -> None:
        """
        Start a new code segment. Nothing is known about the machine at the
        start of one.

        Args:
            name: the segment's name
        """
        self.ram.state_unknown()

    def helper_end_segment(self, name:str) -> None:
        """
        End a code segment.

        Args:
            name: the segment's name
        """

    def helper_reorder_bytes(
        self,
        value:int,
        size_in_bytes:int,
    ) -> list[int]:
        """
        Splits a value into the correct ordering of bytes for 24 bit, 16
        bit, or 8 bit in the SNES.

        The SNES is little-endian. This means that, for example, the values
        go LLHH for a 16 bit hex value. (So 0x00FF becomes 0xFF00.)

        Args:
            value: the value you need to transform
            size_in_bytes: number of bytes you need back

        Returns:
            list of input bytes reordered accordingly
        """
        # Set up ret.
        ret:list[int] = [] * size_in_bytes

        # Zero out ret just to be safe.
        for i in range(len(ret)):
            ret[i] = 0x00

        # This isn't too hard, thanks to builtins.
        swp:list[int] = list(value.to_bytes(size_in_bytes, "little"))

        for i in range(len(ret)):
            ret[i] = swp[i]

        return ret

    def asm_assemble_no_args(self, op:int) -> None:
        """
        Inject an operation that's only the operator.

        Args:
            op: the opcode
        """
        self.rom.inject_next([op])

    def asm_assemble_absolute(self, **kwargs:Any) -> None:
        """
        Assemble an instruction that takes a 16 bit address.

        Args:
            kwargs: "mneumonic", the instruction's name; "mode", the
                    addressing mode; "address", the address
        """
        # Set ourselves up.
        mneumonic:str = kwargs.get("mneumonic", "NOP")
        mneumonic = mneumonic.lower()

        mode:SnesAddressMode = kwargs.get("mode", SnesAddressMode.IMPLIED)

        address:int = kwargs.get("address", 0x0000)
        address_bytes:list[int] = self.helper_reorder_bytes(address, 2)

        opcode:int = OPS_BY_MENUMONIC_THEN_MODE[mneumonic][mode]

        # Put it all together.
        asm:list[int] = [opcode, address_bytes[0], address_bytes[1]]

        # Inject.
        self.rom.inject_next(asm)

    def asm_assemble_absolute_long(self, **kwargs:Any) -> None:
        """
        Assemble an instruction that takes a 24 bit address.

        Args:
            kwargs: "mneumonic", the instruction's name; "mode", the
                    addressing mode; "address", the low 16 bits of the
                    address; "bank", the top 8 bits
        """
        # Set ourselves up.
        mneumonic:str = kwargs.get("mneumonic", "NOP")
        mneumonic = mneumonic.lower()

        mode:SnesAddressMode = kwargs.get("mode", SnesAddressMode.IMPLIED)

        address:int = kwargs.get("address", 0x0000)
        address_bytes:list[int] = self.helper_reorder_bytes(address, 2)

        bank:int = kwargs.get("bank", 0x00)

        opcode:int = OPS_BY_MENUMONIC_THEN_MODE[mneumonic][mode]

        # Put it all together.
        asm:list[int] = [opcode, address_bytes[0], address_bytes[1], bank]

        # Inject.
        self.rom.inject_next(asm)

    def asm_assemble_immediate(self, **kwargs:Any) -> None:
        """
        Assemble an instruction that takes an immediate value, as wide as
        the processor state says it should be.

        Args:
            kwargs: "mneumonic", the instruction's name; "mode", the
                    addressing mode; "address", the value
        """
        status_reg = self.ram._cpu_registers._processor_status

        # Figure out our addressing width.
        width:int = 1

        if (status_reg.emulation is not None):
            if (status_reg.emulation == 0):
                # Native mode.
                if (status_reg.memory_accumulator_select is not None):
                    if (status_reg.memory_accumulator_select == 1):
                        # 16 bit addressing?
                        width = 2

                # X is zero?
                if (self.ram._cpu_registers._x_index is not None):
                    if (self.ram._cpu_registers._x_index == 0):
                        # 16 bit addressing?
                        width = 2

        # Swing it.
        mneumonic:str = kwargs.get("mneumonic", "NOP")
        mneumonic = mneumonic.lower()

        mode:SnesAddressMode = kwargs.get("mode", SnesAddressMode.IMPLIED)

        # Certain mnemonics are always 8 bit.
        if (mneumonic == "rep"):
            width = 1

        address:int = kwargs.get("address", 0x0000)
        address_bytes:list[int] = self.helper_reorder_bytes(address, width)

        opcode:int = OPS_BY_MENUMONIC_THEN_MODE[mneumonic][mode]

        # Put it all together.
        asm:list[int] = [opcode]

        for i in range(len(address_bytes)):
            asm.append(address_bytes[i])

        # Inject.
        self.rom.inject_next(asm)

    def asm_assemble_implied(self, **kwargs:Any) -> None:
        """
        Assemble an instruction that takes nothing.

        Args:
            kwargs: "mneumonic", the instruction's name; "mode", the
                    addressing mode
        """
        # TODO: Mode 1
        # TODO: Mode 2
        # TODO: Mode 3
        mneumonic:str = kwargs.get("mneumonic", "NOP")
        mneumonic = mneumonic.lower()

        mode:SnesAddressMode = kwargs.get("mode", SnesAddressMode.IMPLIED)
        opcode:int = OPS_BY_MENUMONIC_THEN_MODE[mneumonic][mode]

        self.rom.inject_next([opcode])

    def asm_clc(self) -> None:
        """
        Clear the carry flag.
        """
        self.asm_assemble_implied(mneumonic="clc")
        self.ram._cpu_registers._processor_status.carry = 0

    def asm_lda(
        self,
        value:int,
        *,
        bank:int|None=None,
        mode:SnesAddressMode=SnesAddressMode.IMMEDIATE,
        value_length_in_bytes:int|None=None,
    ) -> None:
        """
        Load a value into the accumulator with mode.

        Not written yet. The sketch of it that used to follow the raise is
        in the git history, from before this was restyled.

        Args:
            value: the value or address to load
            bank: the bank, for a long address
            mode: the addressing mode
            value_length_in_bytes: how wide the value is, if it is known

        Raises:
            NotImplementedError: always, for now
        """
        raise NotImplementedError()

    def asm_rep(self, mask:int) -> None:
        """
        Reset status bits.

        The mask is a set of bits corresponding to which status bit(s) to
        set to zero.

        Args:
            mask: the bits to clear
        """
        # Assemble.
        self.asm_assemble_immediate(mneumonic="rep", address=mask)

        # Use what we know about the CPU to set it up.
        status = self.ram._cpu_registers._processor_status

        # Carry.
        if ((mask & 0x01) != 0):
            status.carry = 0

        # Zero.
        if ((mask & 0x02) != 0):
            status.zero = 0

        # IRQ disable.
        if ((mask & 0x04) != 0):
            status.irq_disable = 0

        # Decimal mode.
        if ((mask & 0x08) != 0):
            status.decimal_mode = 0

        # Index register select.
        if ((mask & 0x10) != 0):
            status.index_register_select = 0

        # Memory / accumulator select.
        if ((mask & 0x20) != 0):
            status.memory_accumulator_select = 0

        # Overflow.
        if ((mask & 0x40) != 0):
            status.overflow = 0

        # Negative.
        if ((mask & 0x80) != 0):
            status.negative = 0

    def asm_sta(
        self,
        value:int,
        *,
        bank:int|None=None,
        mode:SnesAddressMode=SnesAddressMode.IMMEDIATE,
        value_length_in_bytes:int|None=None,
    ) -> None:
        """
        Store accumulator.

        Not written yet. The sketch of it that used to follow the raise is
        in the git history, from before this was restyled.

        Args:
            value: the address to store to
            bank: the bank, for a long address
            mode: the addressing mode
            value_length_in_bytes: how wide the value is, if it is known

        Raises:
            NotImplementedError: always, for now
        """
        raise NotImplementedError

    def asm_tcd(self) -> None:
        """
        Transfer accumulator to direct page register.
        """
        self.asm_inject_no_args(0x5B)

    def asm_sec(self) -> None:
        """
        Set the carry flag.
        """
        self.asm_inject_no_args(0x38)

    def asm_sei(self) -> None:
        """
        Set interrupt.
        """
        self.asm_inject_no_args(0x78)

    def asm_sep(self, nvmdizc:int) -> None:
        """
        Set status bits.

        Args:
            nvmdizc: the bits to set
        """
        # TODO: optimization - see if only one bit is set and use more
        #       efficient op if available.
        self.rom.inject_next([0xE2, nvmdizc])

    def asm_xce(self) -> None:
        """
        Exchanges values of carry and emulation bits.
        """
        self.asm_inject_no_args(0xFB)

    def macro_set_mode_emulated(self) -> None:
        """
        Standard setting to set the emulation mode of the SNES processor.
        """
        self.asm_sec()
        self.asm_xce()

    def macro_set_mode_native(self) -> None:
        """
        Standard setting to set the native mode of the SNES processor.
        """
        self.asm_clc()
        self.asm_xce()

    def builtin_init(self) -> None:
        """
        Write the start-up code: the standard clean-up every SNES program
        does first.
        """
        self.helper_start_segment("SNES init")

        # TODO: Set address.
        self.asm_sei()
        self.macro_set_mode_native()
        self.asm_rep(0x30)
        self.asm_lda(
            0x0000,
            mode=SnesAddressMode.IMMEDIATE,
            value_length_in_bytes=2,
        )
        self.asm_sep(0x20)
        self.asm_lda(
            0x80,
            mode=SnesAddressMode.IMMEDIATE,
            value_length_in_bytes=1,
        )
        self.asm_sta(0x2100, mode=SnesAddressMode.IMMEDIATE)
        self.asm_lda(
            0x00,
            mode=SnesAddressMode.IMMEDIATE,
            value_length_in_bytes=1,
        )
        self.asm_sta(0x4200, mode=SnesAddressMode.IMMEDIATE)
        self.asm_lda(
            0x0200,
            bank=0x7E,
            mode=SnesAddressMode.ABSOLUTE_LONG,
        )

        # TODO: BEQ
        self.rom.inject_next([0xF0, 0xFB])

        self.asm_lda(
            0x00,
            mode=SnesAddressMode.IMMEDIATE,
            value_length_in_bytes=1,
        )

        # TODO: STA 24 bit
        self.rom.inject_next([0x8F, 0x00, 0x02, 0x7E])

        # TODO: JML 24 bit
        self.rom.inject_next([0x5C, 0x00, 0x80, 0x01])

        self.helper_end_segment("SNES init")

    def compile(self) -> None:
        """
        Compile the program and write the cartridge image.
        """
        self.rom = SnesROM()

        # Set the reset vector.
        self.rom.inject_direct(RESET_VECTOR_OFFSET, [0x00, 0x80])

        # Set the start.
        self.rom.current_address = CODE_START_ADDRESS
        self.builtin_init()

        # Try outputting the rom.
        self.rom.write(OUTPUT_PATH)
