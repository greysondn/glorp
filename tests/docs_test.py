"""
Tests that the documentation site keeps up with the code.
"""

import re
import unittest
from pathlib import Path

ROOT:Path = Path(__file__).resolve().parent.parent
"""
The repository's folder.
"""

LISTED:re.Pattern[str] = re.compile(r"^\s*- file: (src/\S+)$", re.MULTILINE)
"""
A module in the api plugin's list in mkdocs.yaml.
"""


class TestApiList(unittest.TestCase):
    """
    The api plugin's list of modules, which is written by hand.
    """

    def test_every_module_is_listed(self) -> None:
        """
        Each module under src/glorp is in the list, and nothing else is.
        """
        text:str = (ROOT / "mkdocs.yaml").read_text(encoding="utf-8")
        found:list[str] = [
            path.relative_to(ROOT).as_posix()
            for path in (ROOT / "src" / "glorp").rglob("*")
            if (path.suffix in (".py", ".glorp"))
        ]

        self.assertEqual(sorted(LISTED.findall(text)), sorted(found))


if (__name__ == "__main__"):
    unittest.main()
