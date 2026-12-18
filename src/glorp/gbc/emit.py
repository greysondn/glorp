"""
Writing 65816 instructions for the rules that translate the SM83: the
operand forms the rules use, so that each module that makes them says them
the same way.
"""

from collections.abc import Sequence
from typing import Any

from glorp.isa.w65816.state import ASSUME
from glorp.lexparse.ast import (
    ASTFunctionDef,
    ASTInstruction,
    ASTLabel,
    ASTLabelReference,
    ASTNode,
    ASTNumber,
    ASTOperand,
    ASTReference,
    ASTRegister,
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


def absolute_y(number:int) -> ASTOperand:
    """
    Name a place in the data bank, by its address and Y.

    Args:
        number: the address

    Returns:
        the operand
    """
    ret:ASTOperand = ASTOperand("absolute_y", [ASTNumber(number)])

    return ret


def indirect_y(offset:int) -> ASTOperand:
    """
    Name the byte a direct page word points to, plus Y.

    Args:
        offset: where the word is

    Returns:
        the operand
    """
    ret:ASTOperand = ASTOperand("direct_indirect_y", [ASTNumber(offset)])

    return ret


def indirect_long(offset:int) -> ASTOperand:
    """
    Name the byte a direct page pointer of three bytes points to, which
    is how a place in any bank is reached by a number that is worked out.

    Args:
        offset: where the pointer is

    Returns:
        the operand
    """
    ret:ASTOperand = ASTOperand("direct_indirect_long", [ASTNumber(offset)])

    return ret


def immediate_word(number:int) -> ASTOperand:
    """
    Write a word as an immediate, for a register that is sixteen bits.

    Args:
        number: its value

    Returns:
        the operand
    """
    ret:ASTOperand = ASTOperand("imm", [ASTNumber(number)], 16)

    return ret


def reference(name:str) -> ASTOperand:
    """
    Name a place by what the map or a module calls it.

    Args:
        name: the name

    Returns:
        the operand
    """
    ret:ASTOperand = ASTOperand("absolute", [ASTReference(name)])

    return ret


def far_reference(name:str) -> ASTOperand:
    """
    Name a place in any bank by what the map or a module calls it.

    Args:
        name: the name

    Returns:
        the operand
    """
    ret:ASTOperand = ASTOperand("long", [ASTReference(name)])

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


Step = tuple[Any, ...]
"""
One line of a routine, as `routine` takes it: a mnemonic and its operand,
which is a kind and a number or a label, or a lone label.
"""


def _line(line:Step) -> ASTNode:
    """
    Make one line of a routine.

    Args:
        line: ("call", name), ("label", name), (mnemonic,), (mnemonic, "a"),
              (mnemonic, kind, number) with the kind imm, abs, abs_x,
              abs_y, long, ref_long (a name in any bank), dir, ind (the byte a
              direct page word points to),
              ind_y (that, plus Y), or
              (mnemonic, "br", label)

    Returns:
        the node
    """
    ret:ASTNode
    kinds:dict[str, Any] = {
        "imm": immediate,
        "imm16": immediate_word,
        "ref": reference,
        "ref_long": far_reference,
        "abs": absolute,
        "abs_x": absolute_x,
        "abs_y": absolute_y,
        "ind_y": indirect_y,
        "indl": indirect_long,
        "long": long,
        "dir": direct,
        "ind": indirect,
    }

    if (line[0] == "label"):
        ret = ASTLabel(line[1])
    elif (len(line) == 1):
        ret = instruction(line[0])
    elif (line[1] == "a"):
        ret = instruction(line[0], ASTRegister("a"))
    elif (line[1] == "br"):
        ret = branch(line[0], line[2])
    else:
        ret = instruction(line[0], kinds[line[1]](line[2]))

    return ret


def routine(name:str, lines:Sequence[Step]) -> ASTFunctionDef:
    """
    Make a routine for the 65816 with bytes for registers, from lines.

    Args:
        name: its name
        lines: what it does

    Returns:
        the function
    """
    ret:ASTFunctionDef = ASTFunctionDef(name, isa=TARGET)

    for line in lines:
        if (line[0] == "call"):
            for node in call(line[1]):
                ret.add_node(node)
        else:
            ret.add_node(_line(line))

    return ret
