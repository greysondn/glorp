"""
Conditional branches: the conditions a branch reads, in one spelling for
every processor.

A branch is written `if <condition>: goto label`. The condition is a flag a
branch reads (`flags.zero`, or `not flags.zero`) or two registers compared
(`reg.t1 == reg.zero`). It says what the instruction tests and nothing about
what set it: finding which instruction set the flag is a later piece, and
needs an analysis.
"""

from glorp.lexparse.ast import (
    ASTInstruction,
    ASTLabelReference,
    ASTOperand,
)

FLAGS_ROOT:str = "flags"
"""
What a flag condition starts with.
"""

CARRY:str = "flags.carry"
ZERO:str = "flags.zero"
NEGATIVE:str = "flags.negative"
OVERFLOW:str = "flags.overflow"

NOT:str = "not "
"""
What is written before a flag that is clear.
"""

FLAG_NAMES:tuple[str, ...] = (CARRY, ZERO, NEGATIVE, OVERFLOW)
"""
The flags a branch may read.
"""

BY_MNEMONIC:dict[str, str] = {
    "bcs": CARRY,
    "bcc": NOT + CARRY,
    "beq": ZERO,
    "bne": NOT + ZERO,
    "bmi": NEGATIVE,
    "bpl": NOT + NEGATIVE,
    "bvs": OVERFLOW,
    "bvc": NOT + OVERFLOW,
}
"""
The condition each relative branch of the 6502 family and the SPC700 takes
(the same eight mnemonics, each with one relative operand).
"""

BY_WORD:dict[str, str] = {
    "if_nz": NOT + ZERO,
    "if_z": ZERO,
    "if_nc": NOT + CARRY,
    "if_c": CARRY,
}
"""
The condition each word of the SM83's conditional jump takes.
"""


def relative_branch(
    isa:str,
    condition:str,
    label:str,
) -> ASTInstruction:
    """
    Make the relative branch of the 6502 family or the SPC700 for a
    condition.

    Args:
        isa: the processor's name
        condition: the condition
        label: where it goes

    Returns:
        the instruction

    Raises:
        ValueError: when no branch reads that
    """
    found:list[str] = [
        mnemonic for mnemonic, read in BY_MNEMONIC.items()
        if (read == condition)
    ]

    if (len(found) == 0):
        raise ValueError(
            f"{isa} has no branch on {condition!r}: it has " +
            ", ".join(f"{read!r}" for read in BY_MNEMONIC.values())
        )

    ret:ASTInstruction = ASTInstruction(
        isa,
        found[0],
        [ASTOperand("relative", [ASTLabelReference(label)])],
    )

    return ret


def relative_condition(node:ASTInstruction) -> tuple[str, str]|None:
    """
    Read a relative branch of the 6502 family or the SPC700.

    Args:
        node: an instruction

    Returns:
        its condition and label, or None when it is no such branch
    """
    ret:tuple[str, str]|None = None
    operands:list = node.operands

    if (
        (node.mnemonic in BY_MNEMONIC) and
        (len(operands) == 1) and
        (isinstance(operands[0], ASTOperand)) and
        (operands[0].kind == "relative") and
        (len(operands[0].values) == 1) and
        (isinstance(operands[0].values[0], ASTLabelReference)) and
        (operands[0].values[0].addend == 0)
    ):
        ret = (BY_MNEMONIC[node.mnemonic], operands[0].values[0].name)

    return ret


COMPARE_INVERSE:dict[str, str] = {
    "==": "!=",
    "!=": "==",
    "<": ">=",
    ">=": "<",
    ">": "<=",
    "<=": ">",
}
"""
Each way to compare, and the one that holds when it does not.
"""

COMPARES:dict[str, str] = {"a": "cmp", "x": "cpx", "y": "cpy"}
"""
The compare of each register of the 6502 family.
"""

INVERSE:dict[str, str] = {"==": "!=", "!=": "==", "<": ">=", ">=": "<"}
"""
Each relation's opposite. They are unsigned: what the carry says after a
compare.
"""


def flag_of(operator:str, borrows:bool) -> str:
    """
    Say which flag condition a compare's relation is.

    Args:
        operator: the relation, ==, !=, < or >=
        borrows: whether carry set means the register was the smaller, as on
                 the Game Boy, and not the larger or equal

    Returns:
        the condition
    """
    ret:str = ZERO

    if (operator == "!="):
        ret = NOT + ZERO
    elif (operator == "<"):
        ret = CARRY if (borrows) else NOT + CARRY
    elif (operator == ">="):
        ret = NOT + CARRY if (borrows) else CARRY

    return ret


def relation_of(condition:str, borrows:bool) -> str|None:
    """
    Say which relation a flag condition is, after a compare.

    Args:
        condition: the condition a branch reads
        borrows: as for `flag_of`

    Returns:
        the relation, or None where it is no one a compare gives
    """
    ret:str|None = None

    for operator in INVERSE:
        if (flag_of(operator, borrows) == condition):
            ret = operator

    return ret


def inverse_of(condition:str) -> str:
    """
    Give the condition that holds when another does not.

    Args:
        condition: a flag or two registers compared

    Returns:
        its opposite
    """
    ret:str = condition

    if (condition.startswith(NOT)):
        ret = condition[len(NOT):]
    elif (condition.startswith(f"{FLAGS_ROOT}.")):
        ret = NOT + condition
    elif (" == " in condition):
        ret = condition.replace(" == ", " != ")
    else:
        ret = condition.replace(" != ", " == ")

    return ret


def index_compare(
    isa:str,
    register:str,
    operand:ASTOperand,
) -> ASTInstruction:
    """
    Make the compare of a register of the 6502 family with an operand.

    Args:
        isa: the processor's name
        register: a, x or y
        operand: what it is compared with

    Returns:
        the instruction

    Raises:
        ValueError: when it is no register of the processor
    """
    if (register not in COMPARES):
        raise ValueError(f"{isa} compares a, x or y, not {register}")

    ret:ASTInstruction = ASTInstruction(isa, COMPARES[register], [operand])

    return ret


def index_compared(node:ASTInstruction) -> tuple[str, ASTOperand]|None:
    """
    Read a compare of the 6502 family.

    Args:
        node: an instruction

    Returns:
        the register and what it is compared with, or None
    """
    ret:tuple[str, ASTOperand]|None = None
    names:dict[str, str] = {mnemonic: name for name, mnemonic in COMPARES.items()}

    if (
        (node.mnemonic in names) and
        (len(node.operands) == 1) and
        (isinstance(node.operands[0], ASTOperand))
    ):
        ret = (names[node.mnemonic], node.operands[0])

    return ret
