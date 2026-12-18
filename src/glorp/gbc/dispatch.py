"""
Computed jumps in a translated Game Boy program (M7c, step 11).

A `jp hl` goes to an address that is only known as the program runs, and
the address is the Game Boy's, where the code is now somewhere else. The
translation of `jp hl` is a jump to `gb_jump_hl`, and `dispatch_function`
makes that routine from the places the program is known to jump to: it
compares hl with each address and jumps to what that address became, with
the flags and a as they were. An address it does not know stops the
processor (`stp`), so that a jump nobody found is seen and not run. It is
a chain of comparisons, one for each place, which is for a handful of
places and not for hundreds.

The places are by bus address, so two banks that show code at one address
cannot both be a target; the one name that is said is the only one there
is.

`rst` has no computed address, but where its code is is the program's to
say too, so it is a call to `gb_rst_08` and so on, bound by name like the
memory routines.
"""

from collections.abc import Mapping

from glorp.gbc import emit
from glorp.lexparse.ast import (
    ASTFunctionDef,
    ASTLabel,
    ASTNode,
    ASTOperand,
    ASTReference,
)

JUMP_NAME:str = "gb_jump_hl"
"""
What a translated jp hl jumps to, and so what the dispatch is called.
"""

LOW:int = 4
"""
Where l is in the direct page.
"""

HIGH:int = 5
"""
Where h is.
"""

STOP:str = "stp"
"""
The instruction that stops the processor where nothing was found.
"""


def rst_name(vector:int) -> str:
    """
    Name the routine that an rst calls.

    Args:
        vector: the address it goes to, 0 to 0x38

    Returns:
        its name
    """
    ret:str = f"gb_rst_{vector:02x}"

    return ret


def dispatch_function(
    targets:Mapping[int, str],
    name:str=JUMP_NAME,
) -> ASTFunctionDef:
    """
    Make the routine that jumps to where hl says.

    Args:
        targets: the name of the code each Game Boy address became
        name: the routine's name

    Returns:
        the function, for the 65816 with bytes for registers, which does
        not return

    Raises:
        ValueError: for an address that is not on the bus
    """
    ret:ASTFunctionDef = ASTFunctionDef(name, isa=emit.TARGET)
    body:list[ASTNode] = [emit.instruction("php")]

    for number, (address, target) in enumerate(sorted(targets.items())):
        if ((address < 0) or (address > 0xFFFF)):
            raise ValueError(f"{address:#x} is not an address of the Game Boy")

        skip:str = f"next_{number}"
        body += [
            emit.instruction("ldx", emit.direct(LOW)),
            emit.instruction("cpx", emit.immediate(address & 0xFF)),
            emit.branch("bne", skip),
            emit.instruction("ldx", emit.direct(HIGH)),
            emit.instruction("cpx", emit.immediate(address >> 8)),
            emit.branch("bne", skip),
            *emit.pull_flags(),
            emit.instruction(
                "jmp",
                ASTOperand("absolute", [ASTReference(target)]),
            ),
            ASTLabel(skip),
        ]

    body.append(emit.instruction(STOP))

    for node in body:
        ret.add_node(node)

    return ret
