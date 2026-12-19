"""
Types shared by every instruction set table.

An instruction set is a list of operations. Each operation is one opcode of
one machine: what it is called, how its operand is shaped, how many bytes it
takes and how long it runs. Nothing here knows about any one processor.
"""

from enum import Enum
from typing import NotRequired, TypedDict

from glorp.lexparse.ast import (
    ASTInstruction,
    ASTLabelReference,
    ASTOperand,
)

WIDE_MODE_NAMES:list[str] = [
    "IMMEDIATE_BY_M",
    "IMMEDIATE_BY_X",
]
"""
Names of the modes whose operand is one byte wider when the processor flag
that governs them is clear. Only the 65816 has any.
"""


SHORT_REACH:range = range(-128, 128)
"""
How far a short relative jump reaches, in bytes from where it ends: one
signed byte.
"""


def reaches_short(distance:int|None) -> bool:
    """
    Say whether a short relative jump can reach.

    Args:
        distance: bytes from the end of the short jump to its label, or None
                  where that is not known

    Returns:
        True when it can
    """
    ret:bool = (distance is not None) and (distance in SHORT_REACH)

    return ret


def label_targets(node:ASTInstruction) -> list[str]:
    """
    Name the labels an instruction's operands refer to, at the label itself
    and not past it.

    Args:
        node: the instruction

    Returns:
        the names
    """
    ret:list[str] = []

    for written in node.operands:
        if (isinstance(written, ASTOperand)):
            for value in written.values:
                if (
                    (isinstance(value, ASTLabelReference)) and
                    (value.addend == 0)
                ):
                    ret.append(value.name)

    return ret


def goto_instruction(
    isa:str,
    label:str,
    distance:int|None,
    short:str,
    far:str,
    far_kind:str="relative",
) -> ASTInstruction:
    """
    Give the instruction a goto is: the short relative jump where it reaches,
    and else the one that reaches anywhere it can.

    Args:
        isa: the instruction set's name
        label: the label
        distance: bytes from the end of the short jump to the label, or None
                  where that is not known
        short: the mnemonic of the short relative jump
        far: the mnemonic of the longer jump
        far_kind: the longer jump's kind of operand

    Returns:
        the instruction
    """
    mnemonic:str = far
    kind:str = far_kind

    if (reaches_short(distance)):
        mnemonic = short
        kind = "relative"

    ret:ASTInstruction = ASTInstruction(
        isa,
        mnemonic,
        [ASTOperand(kind, [ASTLabelReference(label)])],
    )

    return ret


class Operation(TypedDict):
    """
    One opcode of an instruction set.

    Keys:
        opcode: the opcode. An opcode behind a prefix byte is the prefix in
                the high byte and the opcode in the low byte, so the Game
                Boy's CB 37 is 0xCB37.
        mnemonic: the instruction's name, in lowercase
        mode: how the operand is shaped
        operands: the operand as assembly source writes it, with a letter
                  standing for each value: "d,x" is a direct page address
                  indexed by x; "b,c" is two registers. Empty when there is
                  none.
        length: bytes the instruction takes, prefix included. A mode whose
                width depends on a processor flag is given its narrow width.
        cycles: clock cycles the instruction takes, when known. For a
                conditional instruction this is the cycles when the
                condition is not met. Cycles are in the unit the
                processor's own manuals use (CPU cycles on the 6502, clock
                ticks on the Game Boy), which is why they are not
                comparable between processors.
        cycles_taken: for a conditional branch, jump, call or return: the
                      cycles when the condition is met
        adds_page_cycle: set when the instruction takes one more cycle if
                         its indexed address crosses a page
    """

    opcode:int
    mnemonic:str
    mode:Enum
    operands:str
    length:int
    cycles:NotRequired[int]
    cycles_taken:NotRequired[int]
    adds_page_cycle:NotRequired[bool]


class InstructionSet:
    """
    A processor's table of operations, indexed for lookup.
    """

    def __init__(
        self,
        name:str,
        operations:list[Operation],
        illegal_opcodes:list[int],
    ) -> None:
        """
        Make an instruction set.

        Args:
            name: the processor's name
            operations: every defined opcode
            illegal_opcodes: opcodes the processor leaves undefined or
                             locks up on, so that a table can say it is
                             complete

        Raises:
            ValueError: when two operations share an opcode
        """
        self.name:str = name
        self.operations:list[Operation] = operations
        self.illegal_opcodes:list[int] = illegal_opcodes
        self._by_opcode:dict[int, Operation] = {}

        for operation in operations:
            opcode:int = operation["opcode"]

            if (opcode in self._by_opcode):
                raise ValueError(
                    f"{name}: opcode {opcode:#04x} is defined twice"
                )

            self._by_opcode[opcode] = operation

    def operation(self, opcode:int) -> Operation:
        """
        Look an opcode up.

        Args:
            opcode: the opcode, with its prefix in the high byte if it has
                    one

        Returns:
            the operation

        Raises:
            ValueError: when the opcode is not defined
        """
        if (opcode not in self._by_opcode):
            raise ValueError(f"{self.name}: no opcode {opcode:#04x}")

        ret:Operation = self._by_opcode[opcode]

        return ret

    def find(
        self,
        mnemonic:str,
        *,
        mode:Enum|None=None,
        operands:str|None=None,
    ) -> Operation:
        """
        Find the operation for a mnemonic and operand shape.

        Name the shape by its mode or by its operand text, whichever the
        instruction set distinguishes by: the 65xx family has one operation
        for each mnemonic and mode, the Game Boy for each mnemonic and
        operand text.

        Args:
            mnemonic: the instruction's name
            mode: the operand's mode
            operands: the operand as assembly source writes it

        Returns:
            the operation

        Raises:
            ValueError: when neither mode nor operands is given, or nothing
                        matches
        """
        if ((mode is None) and (operands is None)):
            raise ValueError("At least one of mode or operands is needed!")

        ret:Operation|None = None

        for operation in self.operations:
            is_match:bool = (operation["mnemonic"] == mnemonic.lower())

            if ((mode is not None) and (operation["mode"] != mode)):
                is_match = False

            if (
                (operands is not None) and
                (operation["operands"] != operands)
            ):
                is_match = False

            if ((is_match) and (ret is None)):
                ret = operation

        if (ret is None):
            raise ValueError(
                f"{self.name}: no {mnemonic} with mode {mode} " +
                f"and operands {operands}"
            )

        return ret

    def mnemonics(self) -> list[str]:
        """
        List every mnemonic the instruction set has.

        Returns:
            the mnemonics, sorted and without repeats
        """
        names:set[str] = set()

        for operation in self.operations:
            names.add(operation["mnemonic"])

        ret:list[str] = sorted(names)

        return ret

    def length_of(self, opcode:int, *, wide_operand:bool=False) -> int:
        """
        Give how many bytes an instruction takes.

        Args:
            opcode: the opcode, with its prefix in the high byte if it has
                    one
            wide_operand: whether a flag-dependent immediate is at its wide
                          width. Only the 65816 has such operands.

        Returns:
            the length in bytes

        Raises:
            ValueError: when the opcode is not defined
        """
        operation:Operation = self.operation(opcode)
        ret:int = operation["length"]

        if ((wide_operand) and (operation["mode"].name in WIDE_MODE_NAMES)):
            ret = ret + 1

        return ret
