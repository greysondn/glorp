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
