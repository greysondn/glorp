"""
Tests of constants: worked out, checked, and put where they are used.
"""

from typing import Any

import pytest

from .. import context
from .modules_test import read

glorp = context.glorp
ast = glorp.lexparse.ast


def folded(sources:dict[str, str]) -> dict[str, Any]:
    """
    Read modules, write their names in full and fold their constants.

    Args:
        sources: each module's text, by its full name

    Returns:
        each one, folded
    """
    ret:dict[str, Any] = read(sources)

    glorp.modules.resolve(ret, set())
    glorp.constants.fold(ret)

    return ret

def operands(tree:Any) -> list[Any]:
    """
    List the values in the operands of a module's first function.

    Args:
        tree: the module

    Returns:
        the values of each operand that has them, in order
    """
    ret:list[Any] = []

    for statement in tree.body[0].body:
        for operand in getattr(statement, "operands", []):
            ret.extend(getattr(operand, "values", []))

    return ret

def test_constants_are_put_in_as_numbers() -> None:
    """
    Checks that constants, worked out of each other in any order and across
    an import, are put in as numbers, with their type when they have one.
    """
    trees:dict[str, Any] = folded({
        "apu.ports": "PORT:u8 = 0xF4\n",
        "apu.driver": (
            "from .ports import PORT\n"
            "NEXT = PORT + STEP\n"
            "STEP = 1 << 2\n"
            "MASK:u16 = ~STEP & 0xFFFF\n"
            "def f():\n"
            "    asm.mov(direct(PORT), reg.a)\n"
            "    asm.mov(direct(NEXT), reg.a)\n"
            "    asm.mov(reg.a, imm8(MASK >> 8))\n"
            "    asm.mov(direct(PORT + 1), reg.a)\n"
        ),
    })
    found:list[Any] = operands(trees["apu.driver"])

    assert ([value.value for value in found] == [
        0xF4, 0xF8, 0xFF, 0xF5,
    ])
    assert ([
        value.annotations.get(ast.CONSTANT_TYPE) for value in found
    ] == ["u8", None, "u16", "u8"])

def test_arithmetic_on_a_name_is_its_addend() -> None:
    """
    Checks that a name with numbers added or taken away is the name and its
    addend, and that a constant taken away counts too.
    """
    trees:dict[str, Any] = folded({
        "m": (
            "BACK = 3\n"
            "def f():\n"
            "    asm.mov(absolute(2 + table + 1 - BACK), reg.a)\n"
            "    asm.mov(absolute(low(table + 16)), reg.a)\n"
        ),
    })
    found:list[Any] = operands(trees["m"])

    assert ((found[0].name, found[0].addend) == ("table", 0))
    assert ((found[1].addend, found[1].part) == (16, ast.Part.LOW))

def test_data_is_worked_out() -> None:
    """
    Checks that arithmetic in data is worked out as in an operand.
    """
    trees:dict[str, Any] = folded({
        "m": (
            "V = 0x10\n"
            "def f():\n"
            "    data(\"u8\", 2, V + 1, V | 0x0F)\n"
        ),
    })

    assert ([value.value for value in trees["m"].body[0].body[0].values] == [
        0x11, 0x1F,
    ])

def test_a_portable_constant_keeps_its_arithmetic() -> None:
    """
    Checks that portable code has its constants put in, with their types,
    and its arithmetic left to wrap at run time.
    """
    trees:dict[str, Any] = folded({
        "m": (
            "LIMIT:u8 = 200\n"
            "def f(x:u8) -> u8:\n"
            "    if (x < LIMIT):\n"
            "        x = x + LIMIT\n"
            "    return LIMIT\n"
        ),
    })
    body:list[Any] = trees["m"].body[0].body

    assert (body[0].condition.right.value == 200)
    assert (body[0].body[0].value.right.annotations[ast.CONSTANT_TYPE] == "u8")
    assert (isinstance(body[0].body[0].value, ast.ASTBinaryOperation))
    assert (body[1].value.value == 200)

@pytest.mark.parametrize("sources, message", [
    ({"m": "A:u8 = 0x100\n"}, "no u8"),
    ({"m": "A:s8 = 128\n"}, "no s8"),
    ({"m": "A = B\nB = A + 1\n"}, "each other"),
    ({"m": "A = A\n"}, "each other"),
    ({"m": "A = 1 << 65\n"}, "further"),
    ({"m": "A = 1 >> -1\n"}, "backwards"),
    ({"m": "A = 1\n", "n": "from m import A\nA = 2\n"}, "A is n.A and m.A"),
    ({"m": "A = table\n"}, "no constant"),
    ({"m": "A = 1\ndef f():\n    asm.mov(direct(low(A)), reg.a)\n"},
     "no parts"),
    ({"m": "def f():\n    asm.mov(direct(table & 1), reg.a)\n"},
     "only adding"),
    ({"m": "def f():\n    asm.mov(direct(1 - table), reg.a)\n"},
     "only adding"),
    ({"m": "def f():\n    asm.mov(direct(~table), reg.a)\n"},
     "only adding"),
    ({"m": "def f():\n    asm.mov(direct(low(table) + 1), reg.a)\n"},
     "around the sum"),
    ({"m": "A = 1\ndef f(x:u8) -> u8:\n    A = x\n    return x\n"},
     "assigned"),
    ({"m": "A = 1\ndef f():\n    A()\n"}, "called"),
])
def test_bad_constants_are_refused(
    sources:dict[str, str],
    message:str,
) -> None:
    """
    Checks that a constant that does not fit, refers to itself, names what
    is no constant, or is assigned or called is refused, as is arithmetic
    on a place other than moving along from it.
    """
    with pytest.raises(ValueError, match=message):
        folded(sources)

def test_a_constant_is_defined_once() -> None:
    """
    Checks that two constants of one name in a module are refused.
    """
    with pytest.raises(ValueError, match="twice"):
        folded({"m": "A = 1\nA = 2\n"})
