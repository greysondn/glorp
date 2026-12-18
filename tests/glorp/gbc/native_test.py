"""
Tests of a source function that is bound to a native routine (M7c, step
11): a jump or call to it goes to the routine, which is not translated
code, by the name it is bound by.

Every address and byte is invented.
"""

from typing import Any

import pytest

from ... import context
from .. import w65816_trace as trace
from . import to_snes_test as base

glorp = context.glorp
Address = glorp.address.Address
ast = glorp.lexparse.ast
to_snes = glorp.gbc.to_snes

NATIVES:dict[str, str] = {"game.copy": "gb_native_copy"}
"""
The source function that has a routine of the target's.
"""

NATIVE_AT:int = 0xC0F000
"""
Where the made-up routine is.
"""


def caller(
    mnemonic:str,
    name:str,
    addend:int=0,
    condition:str|None=None,
) -> Any:
    """
    Make a made-up function that goes to a named function, then loads d
    and returns.

    Args:
        mnemonic: call or jp
        name: where it goes
        addend: how far into it
        condition: nz, z, nc or c, or None

    Returns:
        the function
    """
    function:Any = ast.ASTFunctionDef("caller", isa="sm83")
    operands:list[Any] = []

    if (condition is not None):
        operands.append(ast.ASTOperand(f"if_{condition}", []))

    operands.append(ast.ASTOperand(
        "absolute",
        [ast.ASTReference(name, addend)],
    ))
    rest:list[Any] = [
        ast.ASTInstruction("sm83", mnemonic, operands),
        ast.ASTInstruction("sm83", "ld", [
            ast.ASTRegister("d"),
            ast.ASTOperand("imm", [ast.ASTNumber(0x55)], 8),
        ]),
        ast.ASTInstruction("sm83", "ret", []),
    ]

    for number, node in enumerate(rest):
        node.annotations[ast.SOURCE_ADDRESS] = Address(
            "gb",
            None,
            0x0200 + (number * 4),
        )
        function.add_node(node)

    return function


def translate(function:Any, natives:Any) -> Any:
    """
    Translate a function with the rules.

    Args:
        function: the function
        natives: the functions bound to routines

    Returns:
        the translation
    """
    translator:Any = glorp.translate.Translator(
        glorp.isa.sm83.Reader(),
        glorp.snes.platform.Platform().instruction_set,
        to_snes.rules(natives),
    )
    ret:Any = translator.translate(function, None, base.TARGET_FACTS)

    return ret


@pytest.mark.parametrize("mnemonic", ["call", "jp"])
@pytest.mark.parametrize("condition", [None, "z", "nc"])
def test_a_jump_to_a_bound_function_goes_to_its_routine(
    mnemonic:str,
    condition:str|None,
) -> None:
    """
    The routine's name is what is called or jumped to, and without the
    binding it is the function's own.
    """
    function:Any = caller(mnemonic, "game.copy", 0, condition)

    assert (
        base.routines_used(translate(function, NATIVES).function) ==
        ["gb_native_copy"]
    )
    assert (
        base.routines_used(translate(function, None).function) ==
        ["game.copy"]
    )
    assert (
        base.routines_used(translate(function, {"other": "x"}).function) ==
        ["game.copy"]
    )


def test_a_jump_into_a_bound_function_is_refused() -> None:
    """
    A routine is entered at its start, so a jump into the middle of what it
    replaces says so and nothing is made.
    """
    with pytest.raises(ValueError, match="cannot be jumped into"):
        translate(caller("call", "game.copy", 3), NATIVES)


def test_the_routine_is_called_as_translated_code_is() -> None:
    """
    A routine is given the registers where translated code keeps them, and
    what it leaves there is what follows reads, with bytes for registers:
    the load of d after the call is encoded at all only if that is said.
    """
    result:Any = translate(caller("call", "game.copy"), NATIVES)
    target:Any = glorp.snes.platform.Platform().instruction_set
    layout:Any = glorp.layout.Layout([target], symbols={
        "gb_native_copy": Address("snes", None, NATIVE_AT),
    })
    layout.add(result.function, base.TARGET_START, entry=base.TARGET_FACTS)
    code:bytes = layout.build()[0]["code"]
    running:Any = trace.Trace(
        base.TARGET_START.offset,
        0x1FFF,
        trace.hirom_spot,
    )

    def native(machine:Any) -> None:
        """
        Be the routine: take b, give c and a.

        Args:
            machine: the trace
        """
        machine.poke(to_snes.OFFSETS["c"], bytes((machine.peek(1, 1) + 1,)))
        machine.a = 0x44
        machine.back(False)

    running.natives[running.bus(NATIVE_AT)] = native
    running.poke(base.TARGET_START.offset, code)
    running.poke(0, bytes(16))
    running.poke(1, bytes((7,)))
    running.push(base.TARGET_START.offset + len(code) - 1, 2)
    running.set_status(trace.M | trace.X)
    running.run(base.TARGET_START.offset + len(code))

    assert (running.peek(to_snes.OFFSETS["c"], 1) == 8)
    assert (running.peek(to_snes.OFFSETS["d"], 1) == 0x55)
    assert (running.a == 0x44)
