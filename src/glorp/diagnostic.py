"""
Warnings, and the levels that say which are given and which stop a build.

The levels are after GCC's -W: none gives the warnings glorp always gives;
"all" adds those that catch bad practice; "extra" adds every other; "error"
makes every warning given an error. See docs/reference/command.md, "Warnings".
"""

from collections.abc import Iterable
from enum import Enum
from typing import NamedTuple


class Level(Enum):
    """
    Which level a warning is given from, in order.
    """

    ALWAYS = 0
    ALL = 1
    EXTRA = 2


class Diagnostic(NamedTuple):
    """
    One warning, with the level it is given from.
    """

    text:str
    """
    What it says.
    """

    level:Level = Level.ALWAYS
    """
    The level it is given from.
    """

    error_from:Level|None = None
    """
    The level from which it is an error, or None if only "error" makes it
    one.
    """


LEVEL_WORDS:dict[str, Level] = {
    "all": Level.ALL,
    "extra": Level.EXTRA,
}
"""
The words of the levels that give more warnings.
"""

ERROR_WORD:str = "error"
"""
The word that makes every warning given an error.
"""

PEDANTIC_WORD:str = "pedantic"
"""
The word for warnings on following the coding standard, which has none yet.
"""

WORDS:tuple[str, ...] = (*LEVEL_WORDS, ERROR_WORD, PEDANTIC_WORD)
"""
Every word a level may be.
"""


class Choice:
    """
    The levels chosen for one reading of a project.
    """

    def __init__(self, words:Iterable[str]=()) -> None:
        """
        Choose levels from their words.

        Args:
            words: each level's word, as -W gives it

        Raises:
            ValueError: when one is no level
        """
        self.level:Level = Level.ALWAYS
        self.is_error:bool = False
        self.is_pedantic:bool = False

        for word in words:
            if (word in LEVEL_WORDS):
                if (LEVEL_WORDS[word].value > self.level.value):
                    self.level = LEVEL_WORDS[word]
            elif (word == ERROR_WORD):
                self.is_error = True
            elif (word == PEDANTIC_WORD):
                self.is_pedantic = True
            else:
                raise ValueError(
                    f"{word!r} is no warning level. They are " +
                    ", ".join(WORDS)
                )

    def sort(
        self,
        diagnostics:Iterable[Diagnostic],
    ) -> tuple[list[str], list[str]]:
        """
        Sort warnings into those given as warnings and those that are
        errors, leaving out those of a higher level.

        Args:
            diagnostics: the warnings

        Returns:
            the warnings given, and the errors, each in order
        """
        warnings:list[str] = []
        errors:list[str] = []

        for diagnostic in diagnostics:
            if (diagnostic.level.value <= self.level.value):
                is_error:bool = self.is_error

                if (diagnostic.error_from is not None):
                    if (diagnostic.error_from.value <= self.level.value):
                        is_error = True

                if (is_error):
                    errors.append(diagnostic.text)
                else:
                    warnings.append(diagnostic.text)

        # Pedantic is a stretch goal, so it says it has nothing to say.
        if (self.is_pedantic):
            warnings.append(
                f"-W {PEDANTIC_WORD} has no warnings yet: it is not built"
            )

        ret:tuple[list[str], list[str]] = (warnings, errors)

        return ret
