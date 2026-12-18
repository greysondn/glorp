"""
Writing 65816 instructions for the rules that translate the SM83: the
operand forms the rules use, so that each module that makes them says them
the same way.
"""

from glorp.isa.w65816.state import ASSUME
from glorp.lexparse.ast import (
    ASTInstruction,
    ASTLabelReference,
    ASTNode,
    ASTNumber,
    ASTOperand,
    ASTReference,
)

TARGET:str = "w65816"
"""
The processor the instructions are for.
"""


def instruction(mnemonic:str, *operands:ASTNode) -> ASTInstruction:
    """
    Make a 65816 instruction.

    Args:
        mnemonic: its name
        operands: what it works on

    Returns:
        it
    """
    ret:ASTInstruction = ASTInstruction(TARGET, mnemonic, list(operands))

    return ret


def direct(offset:int) -> ASTOperand:
    """
    Name a byte of the direct page.

    Args:
        offset: where

    Returns:
        the operand
    """
    ret:ASTOperand = ASTOperand("direct", [ASTNumber(offset)])

    return ret


def indirect(offset:int) -> ASTOperand:
    """
    Name the byte a direct page word points to.

    Args:
        offset: where the word is

    Returns:
        the operand
    """
    ret:ASTOperand = ASTOperand("direct_indirect", [ASTNumber(offset)])

    return ret


def immediate(number:int) -> ASTOperand:
    """
    Write a byte as an immediate.

    Args:
        number: its value

    Returns:
        the operand
    """
    ret:ASTOperand = ASTOperand("imm", [ASTNumber(number)], 8)

    return ret


def branch(mnemonic:str, label:str) -> ASTInstruction:
    """
    Write a branch to one of the function's own labels.

    Args:
        mnemonic: the branch
        label: where it goes

    Returns:
        it
    """
    ret:ASTInstruction = instruction(
        mnemonic,
        ASTOperand("relative", [ASTLabelReference(label)]),
    )

    return ret


def absolute(number:int) -> ASTOperand:
    """
    Name a place in the data bank by its address.

    Args:
        number: the address

    Returns:
        the operand
    """
    ret:ASTOperand = ASTOperand("absolute", [ASTNumber(number)])

    return ret


def absolute_x(number:int) -> ASTOperand:
    """
    Name a place in the data bank, by its address and X.

    Args:
        number: the address

    Returns:
        the operand
    """
    ret:ASTOperand = ASTOperand("absolute_x", [ASTNumber(number)])

    return ret


def long(number:int) -> ASTOperand:
    """
    Name a place on the whole bus by its address and bank, which is how a
    register of the SNES is reached while the data bank is work RAM.

    Args:
        number: the address, with its bank

    Returns:
        the operand
    """
    ret:ASTOperand = ASTOperand("long", [ASTNumber(number)])

    return ret


def eight_bit() -> ASTInstruction:
    """
    Say that A, X and Y are bytes from here, which is what the routines of
    the translation return with, and the one thing the width of a register
    after a call is known by.

    Returns:
        the assume, which takes no bytes
    """
    ret:ASTInstruction = instruction(
        ASSUME,
        ASTOperand("m", [ASTNumber(1)]),
        ASTOperand("x", [ASTNumber(1)]),
    )

    return ret


def pull_flags() -> list[ASTNode]:
    """
    Pull the flags from the stack, which makes the widths of the registers
    what they were pushed as, which is bytes.

    Returns:
        the plp and the word that says so
    """
    ret:list[ASTNode] = [instruction("plp"), eight_bit()]

    return ret


def call(name:str) -> list[ASTNode]:
    """
    Call a routine by its name, which a map or module supplies.

    Args:
        name: the routine's

    Returns:
        the jsr and the word that the registers come back as bytes
    """
    ret:list[ASTNode] = [
        instruction(
            "jsr",
            ASTOperand("absolute", [ASTReference(name)]),
        ),
        eight_bit(),
    ]

    return ret
