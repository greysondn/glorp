"""
What of the 65816 changes how its bytes read, carried along as facts.

A fact is a known value or None for not known, and is never guessed. A
call is taken to come back as it was found, which is the convention: where
one does not, an entry_state after it says what is so.
"""

import dataclasses
from collections.abc import Mapping
from typing import Any

M_BIT:int = 0x20
"""
The status bit that makes the accumulator a byte.
"""

X_BIT:int = 0x10
"""
The status bit that makes the index registers a byte.
"""

LARGEST:dict[str, int] = {
    "m": 1,
    "x": 1,
    "e": 1,
    "db": 0xFF,
    "dp": 0xFFFF,
}
"""
Each fact's name in data, and the most that it can be.
"""


@dataclasses.dataclass(frozen=True)
class State:
    """
    What is known at one instruction.

    Attributes:
        m: 1 for a byte of accumulator, 0 for two, or None
        x: 1 for a byte of each index register, 0 for two, or None
        e: 1 for emulation, or None or 0 for native, which is what is
           taken where nothing says
        db: the data bank, or None
        dp: the direct page, or None
    """

    m:int|None = None
    x:int|None = None
    e:int|None = None
    db:int|None = None
    dp:int|None = None


UNKNOWN:State = State()
"""
A state with nothing known.
"""

ASSUME:str = "assume"
"""
The word that says in the text what an entry_state says in data, as in
asm.assume(m(1), x(0)). It is no instruction and takes no bytes.
"""


def from_facts(facts:Mapping[str, Any]) -> State:
    """
    Read a state as data gives it.

    Args:
        facts: each fact by its name

    Returns:
        the state

    Raises:
        ValueError: when a fact is none of these or is out of range
    """
    for name, value in facts.items():
        if (name not in LARGEST):
            raise ValueError(
                f"{name!r} is no fact of the 65816. They are " +
                ", ".join(LARGEST)
            )

        if (
            (type(value) is not int) or
            (value < 0) or
            (value > LARGEST[name])
        ):
            raise ValueError(f"{name} is 0 to {LARGEST[name]:#x}")

    ret:State = State(**facts)

    # Emulation has only bytes.
    if (ret.e == 1):
        if ((facts.get("m", 1) != 1) or (facts.get("x", 1) != 1)):
            raise ValueError("In emulation m and x are both 1")

        ret = dataclasses.replace(ret, m=1, x=1)

    return ret

def joined(first:State, second:State) -> State:
    """
    Keep what two ways in agree on.

    Args:
        first: one way's
        second: the other's

    Returns:
        the facts that are the same in both
    """
    agreed:dict[str, int] = {}

    for name in LARGEST:
        value:int|None = getattr(first, name)

        if ((value is not None) and (value == getattr(second, name))):
            agreed[name] = value

    ret:State = State(**agreed)

    return ret

def after(state:State, mnemonic:str, mask:int|None) -> State:
    """
    Say what an instruction leaves.

    Args:
        state: what was so
        mnemonic: the instruction
        mask: a rep's or sep's bits, or None where they are not known

    Returns:
        what is so after it
    """
    ret:State = state

    match mnemonic:
        case "rep" | "sep":
            ret = _flags_changed(state, mnemonic, mask)
        case "plp":
            if (state.e != 1):
                ret = dataclasses.replace(state, m=None, x=None)
        case "xce":
            ret = dataclasses.replace(state, m=None, x=None, e=None)
        case "plb":
            ret = dataclasses.replace(state, db=None)
        case "pld" | "tcd":
            ret = dataclasses.replace(state, dp=None)
        case "mvn" | "mvp":
            # It leaves the bank it wrote to as the data bank.
            ret = dataclasses.replace(state, db=mask)
        case _:
            ret = state

    return ret

def _flags_changed(state:State, mnemonic:str, mask:int|None) -> State:
    """
    Say what a rep or a sep leaves.

    Args:
        state: what was so
        mnemonic: which
        mask: its bits, or None where they are not known

    Returns:
        what is so after it
    """
    changed:dict[str, int|None] = {}
    value:int = 0

    if (mnemonic == "sep"):
        value = 1

    for name, bit in (("m", M_BIT), ("x", X_BIT)):
        if (state.e == 1):
            # Emulation holds both at 1.
            changed[name] = 1
        elif (mask is None):
            changed[name] = None
        elif ((mask & bit) != 0):
            changed[name] = value
        else:
            changed[name] = getattr(state, name)

    ret:State = dataclasses.replace(state, **changed)

    return ret

def assuming(state:State, facts:Mapping[str, Any]) -> State:
    """
    Take a person's word for some facts.

    Args:
        state: what was so
        facts: what is said

    Returns:
        that, with what is said in place of what was

    Raises:
        ValueError: when a fact is no fact
    """
    said:State = from_facts(facts)
    changed:dict[str, int] = {}

    for name in LARGEST:
        value:int|None = getattr(said, name)

        if (value is not None):
            changed[name] = value

    ret:State = dataclasses.replace(state, **changed)

    return ret
