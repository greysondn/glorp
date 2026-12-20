"""
Where in the source an error of the lexer or the parser is.

Their messages say it in words, for a person. An editor wants it as numbers,
so it is put on the error as source_line and source_column, both counting
from 1. The column is None where only the line is known.
"""

import re

SAID_POSITIONS:tuple[re.Pattern[str], ...] = (
    re.compile(r"\b(?:line|ln) (\d+)(?:, (?:column|col) (\d+))?"),
    re.compile(r"\bat (\d+):(\d+)"),
)
"""
The ways a message says where: a line, maybe with a column, or line:column.
"""


def locate(error:Exception, line:int, column:int|None) -> None:
    """
    Put on an error where in the source it is.

    What the message says wins, the first that it says, as that is the
    innermost. Where it says nothing, it is where the reading stopped.

    Args:
        error: the error, which gains source_line and source_column
        line: the line the reading stopped on
        column: the column it stopped at, or None if that is not known
    """
    said:list[re.Match[str]] = []

    # Take whichever way of saying it comes first in the message.
    for pattern in SAID_POSITIONS:
        found = pattern.search(str(error))

        if (found is not None):
            said.append(found)

    if (len(said) > 0):
        first:re.Match[str] = min(said, key=re.Match.start)
        said_column:str|None = first.group(2)

        # A column the message leaves out is known where the reading
        # stopped on that same line.
        if (said_column is not None):
            column = int(said_column)
        elif (int(first.group(1)) != line):
            column = None
        else:
            # The column the reading stopped at is on the line named.
            pass

        line = int(first.group(1))

    error.source_line = line
    error.source_column = column
