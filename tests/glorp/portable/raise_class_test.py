"""
Tests of the fields of a struct held by a map variable being named where
the decoder reads them, so a function of them is raised as `player.hp =
player.hp + 1`, and the raised function does what the instructions did.

Every name and address here is made up.
"""

from typing import Any

import pytest

from ... import context
from glorp import project
from . import (
    in_place_test,
    raise_test as raising,
)

glorp = context.glorp
Address = glorp.address.Address

SOURCE:str = (
    "class Pair:\n"
    "    x:UInt8\n"
    "    y:UInt8\n\n"
    "class Player:\n"
    "    hp:UInt8\n"
    "    score:UInt16\n"
    "    pos:Pair\n"
    "    table:UInt8[2]\n"
)
"""
A struct with bytes, a word, a struct in it and an array.
"""

START:Any = Address("snes", None, 0x7E0100)
"""
Where the made-up instance is.
"""


def laid() -> dict[Any, tuple[str, int]]:
    """
    Name the fields of an instance of `Player` held at a made-up address.

    Returns:
        each field's address, name and bits
    """
    tree:Any = glorp.lexparse.Parser().parse(
        glorp.lexparse.Lexer().tokenize(SOURCE),
        namespace="main",
    )
    slots:Any = project._field_slots({"main": tree})
    ret:dict[Any, tuple[str, int]] = {}

    project._flatten_fields(
        ret,
        "main.player",
        START,
        slots["main.Player"],
    )

    return ret


def test_each_field_that_is_one_number_is_named_where_it_is() -> None:
    found:dict[Any, tuple[str, int]] = laid()

    assert found == {
        START: ("main.player.hp", 8),
        START.plus(1): ("main.player.score", 16),
        START.plus(3): ("main.player.pos.x", 8),
        START.plus(4): ("main.player.pos.y", 8),
    }


@pytest.mark.parametrize("code, text", [
    ("e220" + "18af" + raising.BYTE_AT + "6905" + "8f" + raising.BYTE_AT +
     "6b", "player.hp = player.hp + 5"),
    ("e220" + "af" + raising.BYTE_AT + "c905" + "b00b" + "af" +
     raising.BYTE_AT + "18" + "690a" + "8f" + raising.BYTE_AT + "6b",
     "if (player.hp < 5):"),
])
def test_a_function_of_a_field_does_what_it_did(
    code:str,
    text:str,
    monkeypatch:pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(raising, "NAMES", {
        Address("snes", None, in_place_test.BYTE): "main.player.hp",
    })
    monkeypatch.setattr(raising, "WIDTHS", {"main.player.hp": 8})

    function, was_raised = raising.raised(code)
    written:str = raising.text_of(function)

    assert was_raised, written
    assert text in written, written
