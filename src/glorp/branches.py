"""
Conditional branches: the conditions a branch reads, in one spelling for
every processor.

A branch is written `if <condition>: goto label`. The condition is a flag a
branch reads (`flags.zero`, or `not flags.zero`) or two registers compared
(`reg.t1 == reg.zero`). It says what the instruction tests and nothing about
what set it: finding which instruction set the flag is a later piece, and
needs an analysis.
"""

from collections.abc import Sequence

from glorp.contract import Operated
from glorp.lexparse.ast import (
    ASTInstruction,
    ASTLabelReference,
    ASTNode,
    ASTNumber,
    ASTOperand,
    ASTRegister,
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


IMMEDIATE:str = "imm"
"""
The kind of an immediate operand of the 6502 family.
"""

OPERATIONS:dict[str, tuple[str, str|None]] = {
    "+": ("adc", "clc"),
    "-": ("sbc", "sec"),
    "&": ("and", None),
    "|": ("ora", None),
    "^": ("eor", None),
}
"""
The instruction of the 6502 family that does each operation of the
accumulator, and what is done first to the carry that it reads: an add
needs it clear and a subtract needs it set, and the logic has none.
"""

SHIFTS_BY_ONE:dict[str, str] = {"<<": "asl", ">>": "lsr"}
"""
The instruction of the 6502 family that shifts the accumulator by one.
"""


def index_operate(
    isa:str,
    register:str,
    operator:str,
    operand:ASTNode,
    source:str|None=None,
) -> list[ASTInstruction]:
    """
    Make the instructions of the 6502 family that work the accumulator with
    an operand: the carry set as the operation needs, then the operation. A
    shift is by one, as the processor has no more.

    Args:
        isa: the processor's name
        register: the register, a
        operator: +, -, &, |, ^, << or >>
        operand: what it is worked with, a number or an operand
        source: the register worked on, which is a too, or None

    Returns:
        the instructions

    Raises:
        ValueError: when it is not the accumulator, or no operation
    """
    if ((register != "a") or (source not in (None, "a"))):
        raise ValueError(f"{isa} works a with an operand, not {register}")

    ret:list[ASTInstruction] = []

    if (operator in SHIFTS_BY_ONE):
        if (not (isinstance(operand, ASTNumber) and operand.value == 1)):
            raise ValueError(f"{isa} shifts a by one at a time")

        ret.append(ASTInstruction(
            isa,
            SHIFTS_BY_ONE[operator],
            [ASTRegister(register)],
        ))
    elif (operator in OPERATIONS):
        mnemonic, carry = OPERATIONS[operator]

        # A number is an immediate with no width: lowering says it, from the
        # state, where the processor's registers have more than one.
        if (isinstance(operand, ASTNumber)):
            operand = ASTOperand(IMMEDIATE, [operand])

        if (carry is not None):
            ret.append(ASTInstruction(isa, carry, []))

        ret.append(ASTInstruction(isa, mnemonic, [operand]))
    else:
        raise ValueError(f"{isa} has no {operator!r} of a register")

    return ret


def index_operated(nodes:Sequence[ASTNode]) -> Operated|None:
    """
    Read the start of some statements as an operation of the accumulator
    of the 6502 family, the inverse of `index_operate`. An add is only one
    where the carry is cleared directly before it, as it would otherwise
    take in what was left there.

    Args:
        nodes: the statements, from where to read

    Returns:
        the operation, or None
    """
    ret:Operated|None = None

    for operator, (mnemonic, carry) in OPERATIONS.items():
        used:int = 1 if (carry is None) else 2
        held:Sequence[ASTNode] = nodes[:used]

        if (
            (ret is None) and
            (len(held) == used) and
            (all(isinstance(node, ASTInstruction) for node in held)) and
            (held[-1].mnemonic == mnemonic) and
            (len(held[-1].operands) == 1) and
            (isinstance(held[-1].operands[0], ASTOperand)) and
            ((carry is None) or (
                (held[0].mnemonic == carry) and
                (len(held[0].operands) == 0)
            ))
        ):
            ret = Operated(
                "a",
                "a",
                operator,
                _raised(held[-1].operands[0]),
                used,
            )

    if ((ret is None) and (len(nodes) > 0)):
        ret = _shifted(nodes[0])

    return ret


def _shifted(node:ASTNode) -> Operated|None:
    """
    Read an instruction as a shift of the accumulator by one.

    Args:
        node: the statement

    Returns:
        the operation, or None
    """
    ret:Operated|None = None

    for operator, mnemonic in SHIFTS_BY_ONE.items():
        if (
            (isinstance(node, ASTInstruction)) and
            (node.mnemonic == mnemonic) and
            (len(node.operands) == 1) and
            (isinstance(node.operands[0], ASTRegister)) and
            (node.operands[0].name == "a")
        ):
            ret = Operated("a", "a", operator, ASTNumber(1), 1)

    return ret


def _raised(operand:ASTOperand) -> ASTNode:
    """
    Write an operand of an operation as portable code does: an immediate is
    its number, whatever width it was written with, as the width is what
    lowering chooses. The state that gave the width when it was decoded
    gives the same one again when it is laid out.

    Args:
        operand: the operand

    Returns:
        the number of an immediate, or the operand as it was
    """
    ret:ASTNode = operand

    if (
        (operand.kind == IMMEDIATE) and
        (len(operand.values) == 1) and
        (isinstance(operand.values[0], ASTNumber))
    ):
        ret = operand.values[0]

    return ret


def starts_with_a(operands:Sequence[ASTNode]) -> bool:
    """
    Say whether the operands start with the accumulator, as the Game Boy and
    the SPC700 write an operation on it: `add a, 5`.

    Args:
        operands: an instruction's operands

    Returns:
        True when the first is the register a
    """
    ret:bool = (
        (len(operands) > 0) and
        (isinstance(operands[0], ASTRegister)) and
        (operands[0].name == "a")
    )

    return ret
