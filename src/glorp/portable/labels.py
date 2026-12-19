"""
Names for the labels a compiler makes for itself.
"""


class LabelMaker:
    """
    Makes label names that nothing else in a body is called, for a compiler
    to build on. A body may name labels of its own, which the ones made here
    keep clear of.
    """

    def __init__(self) -> None:
        """
        Start with no names made and none kept.
        """
        self._labels:int = 0
        self._reserved:set[str] = set()

    def reserve(self, names:set[str]) -> None:
        """
        Keep some names for labels the body names itself.

        Args:
            names: the names
        """
        self._reserved.update(names)

    def new_label(self, word:str) -> str:
        """
        Name a label that nothing else is called.

        Args:
            word: what it is for

        Returns:
            the name
        """
        self._labels += 1
        ret:str = f"{word}_{self._labels}"

        while (ret in self._reserved):
            self._labels += 1
            ret = f"{word}_{self._labels}"

        return ret
