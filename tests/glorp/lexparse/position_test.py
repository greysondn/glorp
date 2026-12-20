"""
Tests that the lexer's and parser's errors say where they are, as numbers.
"""

import unittest

from glorp import lexparse


class TestErrorPositions(unittest.TestCase):
    """
    Where each kind of error says it is.
    """

    def _position(self, source:str) -> tuple[int, int|None]:
        """
        Read a text that is wrong and give where the error says it is.

        Args:
            source: the text

        Returns:
            the line and column on the error
        """
        with self.assertRaises(
            (NotImplementedError, SyntaxError, ValueError)
        ) as caught:
            lexparse.Parser().parse(
                lexparse.Lexer().tokenize(source),
                namespace="made_up",
                main_isa="65816",
            )

        ret:tuple[int, int|None] = (
            caught.exception.source_line,
            caught.exception.source_column,
        )

        return ret

    def test_lexer_error(self) -> None:
        """
        A character the language lacks is at its line and column.
        """
        self.assertEqual(self._position("def f():\n    $\n"), (2, 5))

    def test_statement_error(self) -> None:
        """
        A bad statement is on its own line, not on the one after it.
        """
        source = "def f():\n    pass\n    x += 1\n"

        self.assertEqual(self._position(source)[0], 3)

    def test_bare_condition(self) -> None:
        """
        An error found once the line is read still names the line.
        """
        source = "def f():\n    if a < 1:\n        pass\n    pass\n"

        self.assertEqual(self._position(source)[0], 2)

    def test_top_level_error(self) -> None:
        """
        What may not be at the top level is where it starts.
        """
        self.assertEqual(self._position("\n\nx\n"), (3, 1))


if (__name__ == "__main__"):
    unittest.main()
