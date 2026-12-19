"""
Choosing between forms of the same thing: of equal meaning, the one with
the fewest bytes, and of those the one with the fewest cycles.

A form is its instructions, each as the mnemonic and its operand. What is
costed is the instruction's bytes and its cycles in the width the
accumulator is in, so two forms are compared the way a person would count
them from the manual.
"""

from collections.abc import Sequence

from glorp.isa.w65816 import cycles
from glorp.isa.w65816.definitions import (
    ACCUMULATOR,
    IMMEDIATE,
)
from glorp.isa.w65816.state import State
from glorp.lexparse.ast import (
    ASTOperand,
    ASTRegister,
)

Step = tuple[str, ASTOperand|ASTRegister|None]
"""
One instruction of a form: its mnemonic and its operand, or None for none.
"""

Cost = tuple[int, int]
"""
The bytes and then the cycles, so that comparing two compares the bytes
first.
"""

OPERAND_BYTES:dict[str, int] = {
    "absolute": 2,
    "long": 3,
    "stack": 1,
    "direct": 1,
}
"""
The bytes that each kind of operand, but an immediate, takes after the
opcode.
"""

BYTE_BITS:int = 8
"""
Bits in a byte.
"""


def cost(form:Sequence[Step], is_wide:bool) -> Cost:
    """
    Count a form's bytes and cycles.

    Args:
        form: its instructions
        is_wide: whether the accumulator is a word

    Returns:
        the bytes and the fewest cycles
    """
    state:State = State(m=0 if is_wide else 1, x=0)
    size:int = 0
    time:int = 0

    for mnemonic, written in form:
        kind:str|None = None
        extra:int = 0

        if (isinstance(written, ASTRegister)):
            kind = ACCUMULATOR
        elif (written is not None):
            kind = written.kind

            if (kind == IMMEDIATE):
                extra = (written.width or BYTE_BITS) // BYTE_BITS
            else:
                extra = OPERAND_BYTES[kind]

        size += 1 + extra
        time += cycles.cycles_of(mnemonic, kind, state)[0]

    ret:Cost = (size, time)

    return ret


def cheapest(forms:Sequence[Sequence[Step]], is_wide:bool) -> Sequence[Step]:
    """
    Choose the form that is smallest, and of those the fastest. Where two
    cost the same, the first of them.

    Args:
        forms: the forms, which mean the same
        is_wide: whether the accumulator is a word

    Returns:
        the form
    """
    ret:Sequence[Step] = forms[0]
    best:Cost = cost(ret, is_wide)

    for form in forms[1:]:
        found:Cost = cost(form, is_wide)

        if (found < best):
            ret = form
            best = found

    return ret
