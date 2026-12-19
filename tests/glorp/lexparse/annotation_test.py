"""
Tests of annotations: @annotate on whole functions, structs and classes, and
Annotated on parameters, fields and variables. They change nothing that is
built.
"""

import pytest

from ... import context
from .. import constants_test, modules_test

glorp = context.glorp
lexparse = glorp.lexparse

ANNOTATED:str = (
    "@constant()\n"
    "LIMIT:Annotated(U8, \"align(4)\") = 4\n"
    "\n"
    "count:Annotated(U8, \"zero_page\")\n"
    "\n"
    "@annotate(\"packed\", \"wire\")\n"
    "struct Pair:\n"
    "    low:Annotated(U8, \"odd\")\n"
    "    rest:Annotated(U8[2], \"even\", \"odd\")\n"
    "    room:Annotated(Pad(2), \"spare\")\n"
    "\n"
    "@annotate(\"thing\")\n"
    "class Box:\n"
    "    side:U8\n"
    "    @static\n"
    "    SIDES:Annotated(U8, \"faces\") = 6\n"
    "    @static\n"
    "    @annotate(\"maker\")\n"
    "    def make(n:Annotated(U8, \"count\")):\n"
    "        pass\n"
    "    @annotate(\"reader\")\n"
    "    def read(self) -> U8:\n"
    "        return self.side\n"
    "\n"
    "@annotate(\"hot\")\n"
    "@inline\n"
    "def f(a:Annotated(U8, \"left\"), b:Annotated(&U8, \"out\", \"late\"))"
    " -> Annotated(U8, \"nothing at all\"):\n"
    "    c:Annotated(U8, \"kept\") = a\n"
    "    b = c\n"
    "    @constant()\n"
    "    TABLE:Annotated(U8[1], \"near\") = [1]\n"
)
"""
A module with an annotation everywhere one may be.
"""


def printed(source:str) -> str:
    """
    Read a module and print it.

    Args:
        source: its text

    Returns:
        it as the printer writes it
    """
    ret:str = lexparse.Printer().print_tree(
        modules_test.read({"main": source})["main"],
    )

    return ret


def test_annotations_read_back_from_the_printer() -> None:
    """
    Checks that every annotation is kept, and printed as it reads.
    """
    first:str = printed(ANNOTATED)

    for line in ANNOTATED.split("\n"):
        assert line in first

    assert printed(first) == first


def test_an_annotation_changes_nothing_that_is_built() -> None:
    """
    Checks that a routine is the same bytes with and without them.
    """
    plain:str = "def f():\n    asm.mov(reg.a, imm8(1))\n"

    assert (
        constants_test.built("@annotate(\"hot\")\n" + plain) ==
        constants_test.built(plain)
    )


@pytest.mark.parametrize("source, message", [
    ("@annotate(\"a\")\n@annotate(\"b\")\ndef f():\n    pass\n", "twice"),
    ("@annotate()\ndef f():\n    pass\n", "STRING"),
    ("@annotate(hot)\ndef f():\n    pass\n", "STRING"),
    ("def f(a:Annotated(U8)):\n    pass\n", "what is said"),
    ("@annotate(\"a\")\n@constant()\nN = 1\n", "goes alone"),
    ("struct Pair:\n    @annotate(\"a\")\n    low:U8\n", "no decorator"),
])
def test_a_misshapen_annotation_is_refused(source:str, message:str) -> None:
    """
    Checks that each of these is an error that says why.
    """
    with pytest.raises(ValueError, match=message):
        printed(source)
