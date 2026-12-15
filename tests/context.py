"""
Puts the source tree on the path, so the tests can import glorp without it
being installed.
"""

import os
import sys

SOURCE_PATH:str = os.path.abspath(
    os.path.join(os.path.dirname(__file__), "..", "src")
)
"""
Where the glorp package lives, relative to the tests.
"""

sys.path.insert(0, SOURCE_PATH)

# The import has to come after the path is set.
import glorp  # noqa: E402

# Declare __all__ so that the import looks used.
__all__ = [
    "glorp",
]
