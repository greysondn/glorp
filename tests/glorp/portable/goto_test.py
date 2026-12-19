"""
Tests of label and goto among portable statements: they are checked, lowered
to both processors, and run on each processor's trace.

Every body here is made up.
"""

from typing import Any

import pytest

from ... import context
from . import (
    checker_test,
    lowering_test,
    w65816_lowering_test,
)

glorp = context.glorp

LOOP:str = (
    "def tried(a:UInt16) -> UInt16:" + "\n" +
    "    total:UInt16 = 0" + "\n" +
    "    label top" + "\n" +
    "    total = total + a" + "\n" +
    "    a = a - 1" + "\n" +
    "    if (a != 0):" + "\n" +
    "        goto top" + "\n" +
    "    return total" + "\n"
)
"""
A sum of a down to 1, by a goto back from inside an if.
"""

SKIP:str = (
    "def tried(a:UInt16) -> UInt16:" + "\n" +
    "    total:UInt16 = 1" + "\n" +
    "    goto done" + "\n" +
    "    total = 7" + "\n" +
    "    label done" + "\n" +
    "    return total" + "\n"
)
"""
A goto forward over a statement that is never reached.
"""

CLASH:str = (
    "def tried(a:UInt16) -> UInt16:" + "\n" +
    "    total:UInt16 = 1" + "\n" +
    "    if (a == 0):" + "\n" +
    "        total = 2" + "\n" +
    "    else:" + "\n" +
    "        total = 3" + "\n" +
    "    goto else_1" + "\n" +
    "    total = 9" + "\n" +
    "    label else_1" + "\n" +
    "    return total" + "\n"
)
"""
A label named as the lowering would name its own.
"""


def on_mips(source:str, given:int) -> int:
    """
    Run a body on MIPS I.

    Args:
        source: the body
        given: its argument

    Returns:
        what it gives back
    """
    code:bytes = lowering_test.built(lowering_test.lowered(source))
    trace, _ = lowering_test.ran(code, [given], {}, 1)
    ret:int = trace.registers[2] & 0xFFFF

    return ret


def on_65816(source:str, given:int) -> int:
    """
    Run a body on the 65816, entered with 16-bit registers.

    Args:
        source: the body
        given: its argument

    Returns:
        what it gives back
    """
    code:bytes = w65816_lowering_test.built(
        w65816_lowering_test.lowered(source),
    )
    trace, _ = w65816_lowering_test.ran(
        code,
        [given, 0, 0],
        {},
        0,
        False,
        1,
    )
    ret:int = trace.a & 0xFFFF

    return ret


@pytest.mark.parametrize("runner", [on_mips, on_65816])
def test_a_goto_back_is_a_loop(runner:Any) -> None:
    """
    Checks a goto from inside an if to a label above, on each processor.

    Args:
        runner: runs a body
    """
    assert (runner(LOOP, 5) == 15)
    assert (runner(LOOP, 1) == 1)


@pytest.mark.parametrize("runner", [on_mips, on_65816])
def test_a_goto_forward_skips(runner:Any) -> None:
    """
    Checks that what a goto jumps over does not run.

    Args:
        runner: runs a body
    """
    assert (runner(SKIP, 0) == 1)


@pytest.mark.parametrize("runner", [on_mips, on_65816])
def test_a_label_may_be_named_as_the_lowering_names_its_own(
    runner:Any,
) -> None:
    """
    Checks that a body's own label does not meet one the lowering made.

    Args:
        runner: runs a body
    """
    assert (runner(CLASH, 0) == 2)
    assert (runner(CLASH, 4) == 3)


def test_what_is_sure_at_a_label_is_what_every_way_in_agrees_on() -> None:
    """
    Checks that a local assigned only on the way that falls in is not sure
    at a label that a goto also reaches, and is where every way assigns it.
    """
    wrong:list[str] = [
        "if (a == 0):",
        "    goto skip",
        "c:UInt32 = 1",
        "label skip",
        "return c",
    ]
    fine:list[str] = [
        "c:UInt32 = 1",
        "if (a == 0):",
        "    goto skip",
        "c = 2",
        "label skip",
        "return c",
    ]

    assert (
        "may not have a value yet" in checker_test.refused(
            wrong,
            "def tried(a:UInt32) -> UInt32:",
        )
    )

    # It is not refused, so nothing is raised by checking and lowering it.
    lowering_test.lowered(
        "def tried(a:UInt32) -> UInt32:\n" +
        "".join(f"    {line}\n" for line in fine)
    )


def test_a_label_that_a_goto_back_reaches_is_checked_round_again() -> None:
    """
    Checks that a goto back, which comes after the label, can take away what
    the way into the label had sure.
    """
    lines:list[str] = [
        "label top",
        "if (a == 0):",
        "    goto top",
        "c:UInt32 = 1",
        "return c",
    ]

    # c is assigned only after the if, and is not used before it.
    lowering_test.lowered(
        "def tried(a:UInt32) -> UInt32:\n" +
        "".join(f"    {line}\n" for line in lines)
    )

    again:list[str] = [
        "c:UInt32 = 1",
        "label top",
        "d:UInt32 = c",
        "if (a == 0):",
        "    goto top",
        "return d",
    ]

    lowering_test.lowered(
        "def tried(a:UInt32) -> UInt32:\n" +
        "".join(f"    {line}\n" for line in again)
    )


@pytest.mark.parametrize("lines, reason", [
    (["goto nowhere", "return a"], "which the body has not"),
    (["label here", "label here", "return a"], "is there twice"),
    (
        ["if (a == 0):", "    label inside", "goto inside", "return a"],
        "a jump into a block is not built",
    ),
])
def test_what_is_wrong_with_a_label_or_goto_is_said(
    lines:list[str],
    reason:str,
) -> None:
    """
    Checks the refusals.

    Args:
        lines: a body
        reason: part of what is said
    """
    assert (
        reason in checker_test.refused(lines, "def tried(a:UInt32) -> UInt32:")
    )
