"""
How many cycles each SPC700 instruction takes, as the SNES development
manual lists them. A cycle is the sound processor's own (1.024 MHz); what
that is in the main processor's time is the platform's.

No count depends on a flag or a page, so the table is by opcode. A branch
takes two more when it is taken, and sleep and stop wait for ever.
"""

from glorp.isa.spc700.table import (
    Definition,
    Flow,
)

ROWS:tuple[str, ...] = (
    "2 8 4 5 3 4 3 6 2 6 5 4 5 4 6 8",
    "2 8 4 5 4 5 5 6 5 5 6 5 2 2 4 6",
    "2 8 4 5 3 4 3 6 2 6 5 4 5 4 5 4",
    "2 8 4 5 4 5 5 6 5 5 6 5 2 2 3 8",
    "2 8 4 5 3 4 3 6 2 6 4 4 5 4 6 6",
    "2 8 4 5 4 5 5 6 5 5 4 5 2 2 4 3",
    "2 8 4 5 3 4 3 6 2 6 4 4 5 4 5 5",
    "2 8 4 5 4 5 5 6 5 5 5 5 2 2 3 6",
    "2 8 4 5 3 4 3 6 2 6 5 4 5 2 4 5",
    "2 8 4 5 4 5 5 6 5 5 5 5 2 2 12 5",
    "3 8 4 5 3 4 3 6 2 6 4 4 5 2 4 4",
    "2 8 4 5 4 5 5 6 5 5 5 5 2 2 3 4",
    "3 8 4 5 4 5 4 7 2 5 6 4 5 2 4 9",
    "2 8 4 5 5 6 6 7 4 5 5 5 2 2 6 3",
    "2 8 4 5 3 4 3 6 2 4 5 3 4 3 4 3",
    "2 8 4 5 4 5 5 6 3 4 5 4 2 2 4 3",
)
"""
The cycles of each opcode, a row of the opcode map to a line: the line is
the high digit and the place in it the low one.
"""

TAKEN:int = 2
"""
How many more cycles a branch takes when it goes to its target.
"""

WAITING:frozenset[str] = frozenset(("sleep", "stop"))
"""
The mnemonics that wait for what never comes on the SNES.
"""


def _make_counts() -> tuple[int, ...]:
    """
    Read the rows into one count for each opcode.

    Returns:
        all 256, in order
    """
    counts:list[int] = []

    for row in ROWS:
        for word in row.split():
            counts.append(int(word))

    ret:tuple[int, ...] = tuple(counts)

    return ret


COUNTS:tuple[int, ...] = _make_counts()
"""
Each opcode's cycles, by its number.
"""


def cycles_of(definition:Definition) -> tuple[int, int|None]:
    """
    Say how many cycles one opcode takes.

    Args:
        definition: the opcode

    Returns:
        the fewest and the most, None for no bound
    """
    fewest:int = COUNTS[definition.opcode]
    most:int|None = fewest

    if (definition.flow == Flow.BRANCH):
        most = fewest + TAKEN
    elif (definition.mnemonic in WAITING):
        most = None

    ret:tuple[int, int|None] = (fewest, most)

    return ret
