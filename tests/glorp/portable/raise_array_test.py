"""
Tests of raising a decoded function that reads and writes the elements of an
array: where the bytes after an array's name are a whole element inside it,
the operand is `table[2]`, and the raised text builds as the same address.

Every name, address and byte here is made up.
"""

import functools
import pathlib
from typing import Any

import pytest

from ... import context
from .. import goto_test
from ..snes import main_test
from . import in_place_test

glorp = context.glorp
Address = glorp.address.Address
AddressRange = glorp.address.AddressRange

TABLE:int = 0x7E2000
"""
Where the made-up byte array is.
"""

WORDS:int = 0x7E2100
"""
Where the made-up half word array is.
"""

NAMES:dict[Any, str] = {
    Address("snes", None, in_place_test.BYTE): "main.seen_u8",
    Address("snes", None, in_place_test.WORD): "main.seen_u16",
    Address("snes", None, TABLE): "main.table",
    Address("snes", None, WORDS): "main.words",
}
"""
What each is called where the decoder finds it.
"""

WIDTHS:dict[str, int] = {
    "main.seen_u8": 8,
    "main.seen_u16": 16,
    "main.table": 32,
    "main.words": 48,
}
"""
How many bits each is, an array's all of it.
"""

ARRAYS:dict[str, tuple[int, int]] = {
    "main.table": (8, 4),
    "main.words": (16, 3),
}
"""
Each array's element bits and its length.
"""

ELEMENTS:dict[Any, tuple[str, int]] = {
    Address("snes", None, TABLE + 1): ("main.table", 1),
    Address("snes", None, TABLE + 2): ("main.table", 2),
    Address("snes", None, TABLE + 3): ("main.table", 3),
    Address("snes", None, WORDS + 2): ("main.words", 2),
    Address("snes", None, WORDS + 4): ("main.words", 4),
}
"""
What the map says of where the elements past the first are.
"""

B:str = "34127e"
"""
The long address of the byte.
"""

W:str = "ff3f7e"
"""
The long address of the half word.
"""


def raised(code:str) -> tuple[str, bool]:
    """
    Decode a made-up function, lift its jumps, and try to raise it.

    Args:
        code: its bytes, in hex

    Returns:
        its source, with names as written there, and whether it was raised
    """
    isa:Any = goto_test.snes_isa()
    start:Any = goto_test.SNES_START
    held:bytes = bytes.fromhex(code)
    function:Any = glorp.decoder.Decoder(
        isa,
        functools.partial(goto_test.copy_read, {start: held}),
        NAMES,
        ELEMENTS,
    ).decode("tried", AddressRange(start, start.offset + len(held)), "main")

    glorp.decoder.lift_jumps(function, isa)

    was:bool = glorp.decoder.raise_function(
        function,
        isa,
        WIDTHS,
        NAMES,
        ARRAYS,
    )
    tree:Any = glorp.lexparse.ast.AST()

    tree.add_node(function)

    ret:tuple[str, bool] = (
        glorp.lexparse.Printer().print_tree(tree).replace("main.", ""),
        was,
    )

    return ret


@pytest.mark.parametrize("code, text", [
    ("e220" + "af" + "02207e" + "8f" + B + "6b",
     "seen_u8 = table[2]"),
    ("e220" + "af" + B + "8f" + "01207e" + "6b", "table[1] = seen_u8"),
    ("e220" + "af" + "00207e" + "8f" + B + "6b", "seen_u8 = table[0]"),
    ("e220" + "18af" + "03207e" + "6901" + "8f" + "03207e" + "6b",
     "table[3] = table[3] + 1"),
    ("c220" + "af" + "02217e" + "8f" + W + "6b", "seen_u16 = words[1]"),
    ("c220" + "af" + W + "8f" + "04217e" + "6b", "words[2] = seen_u16"),
])
def test_an_element_at_a_known_index_is_raised_as_the_element(
    code:str,
    text:str,
) -> None:
    written, was = raised(code)

    assert was, written
    assert text in written, written
    assert "asm." not in written, written


@pytest.mark.parametrize("code", [
    # Half way into a half word.
    "c220" + "af" + "01217e" + "8f" + W + "6b",
    # Past the end of four.
    "e220" + "af" + "04207e" + "8f" + B + "6b",
    # A byte of a half word array.
    "e220" + "af" + "02217e" + "8f" + B + "6b",
])
def test_bytes_that_are_no_element_leave_the_function_as_it_is(
    code:str,
) -> None:
    written, was = raised(code)

    assert not was, written


def test_the_raised_elements_build_as_the_same_addresses(
    tmp_path:pathlib.Path,
    monkeypatch:pytest.MonkeyPatch,
) -> None:
    """
    Checks that what is raised is lowered again to the long addresses it was
    read from: the array's start and the bytes to the element.
    """
    monkeypatch.setattr(
        main_test,
        "MAP",
        main_test.MAP.replace(
            "bodies:\n",
            "variables:\n" +
            "    -   {name: table, address: 0x7E2000, length: 4, " +
            "type: 'UInt8[4]'}\n" +
            "    -   {name: seen_u8, address: 0x7E1234, length: 1, " +
            "format: uint}\n" +
            "bodies:\n",
            1,
        ),
    )

    image:bytes = main_test.built(
        tmp_path,
        "from snes.entry import SnesEntry\n\n"
        "class Main(SnesEntry):\n"
        "    @static\n"
        "    def emulation_reset():\n"
        "        seen_u8 = table[2]\n"
        "        table[1] = seen_u8\n"
        "        table[3] = table[3] + 1\n"
        "        return\n",
    ).hex()

    for loaded in ("af02207e", "8f01207e", "af03207e", "8f03207e"):
        assert loaded in image, loaded
