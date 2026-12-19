"""
Tests for what the portable level and its lowering refuse, and allow.
"""

import pytest

from . import lowering_test


def refused(
    lines:list[str],
    head:str="def tried(a:UInt32, b:UInt8) -> UInt32:",
) -> str:
    """
    Lower a body that has to be refused.

    Args:
        lines: the body's lines, indented from the body's own level
        head: its first line

    Returns:
        why it was
    """
    source:str = head + "\n"

    for line in lines:
        source += f"    {line}\n"

    with pytest.raises(
        (LookupError, NotImplementedError, ValueError),
    ) as caught:
        lowering_test.lowered(source)

    ret:str = str(caught.value)

    return ret

@pytest.mark.parametrize("lines, reason", [
    (["return b"], "nothing converts by itself"),
    (["return a + b"], "nothing converts by itself"),
    (["c:UInt8 = 256", "return a"], "does not fit in UInt8"),
    (["c:UInt8 = UInt8(300)", "return a"], "does not fit in UInt8"),
    (["c:Int8 = 128", "return a"], "does not fit in Int8"),
    (["return a << 32"], "shifts by 0 to 31"),
    (["return a << Int8(1)"], "A count has no sign"),
    (["if (a < b):", "    pass", "return a"], "nothing converts by itself"),
    (["return a < a"], "makes a condition"),
    (["if a:", "    return a", "return a"], "A condition is"),
    (["if (1 < 2):", "    return a", "return a"], "no type to compare as"),
    (["c:UInt32 = c", "return a"], "may not have a value yet"),
    (
        ["if (a == 0):", "    c:UInt32 = 1", "return c"],
        "may not have a value yet",
    ),
    (
        ["while (a == 0):", "    c:UInt32 = 1", "    return c", "return c"],
        "may not have a value yet",
    ),
    (["seen_u8:UInt8 = 1", "a:UInt8 = 2", "return a"], "cannot " +
    "be UInt8 as well"),
    (["pass"], "can end without a return"),
    (["if (a == 0):", "    return a"], "can end without a return"),
    (["return"], "has to give back"),
    (["return missing"], "no local and no variable"),
    (["return none_given"], "is not a variable"),
    (["return seen_u32()"], "is a variable, and cannot be called"),
    (["return a()"], "is a local, and cannot be called"),
    (["return none_given(a)"], "takes 0 and is given 1"),
    (["gives_none(1, 2)", "return gives_none(1, 2)"], "gives nothing back"),
    (["UInt32(a)", "return a"], "does nothing"),
    (["return address_of(a)"], "may be only in a register"),
    (["return address_of(missing)"], "is not bound"),
    (["return load(UInt32, b)"], "nothing converts by itself"),
    (["return load(UInt32, 0x80100002)"], "aligned"),
])
def test_rule_is_refused(lines:list[str], reason:str) -> None:
    """
    Each rule of the level is refused with why.

    Args:
        lines: a body that breaks one
        reason: some of what is said
    """
    assert reason in refused(lines)

@pytest.mark.parametrize("line, reason", [
    ("asm.addiu(reg.sp, reg.sp, -8)", "uses sp"),
    ("asm.addiu(reg.t0, reg.sp, 0)", "uses sp"),
    ("asm.addu(reg.ra, reg.zero, reg.zero)", "writes ra"),
    ("asm.jr(reg.ra)", "branches or jumps"),
    ("asm.jal(none_given)", "delay slot"),
    ("asm.lw(reg.t0, offset(low(a), reg.t1))", "local a by name"),
    ('data("uint", 1, 5)', "is not built"),
])
def test_asm_that_cannot_mix_is_refused(line:str, reason:str) -> None:
    """
    Assembly that lowering cannot be round is never worked round.

    Args:
        line: the assembly
        reason: some of what is said
    """
    assert reason in refused([line, "return a"])

def test_asm_that_leaves_too_few_registers_is_refused() -> None:
    """
    Lowering never takes a register that asm names.
    """
    lines:list[str] = []

    for number in range(10):
        lines.append(f"asm.addiu(reg.t{number}, reg.zero, 1)")

    assert "left to work in" in refused([*lines, "return a"])

def test_error_says_the_line() -> None:
    """
    An error in a body says which of its lines.
    """
    assert "main.tried, line 3:" in refused(["c:UInt32 = a", "return b"])

def test_parameter_needs_a_type() -> None:
    """
    With no entry to say it, the text has to.
    """
    assert "has no type" in refused(["pass"], "def tried(given):")

def test_local_covers_the_map_for_all_of_the_body() -> None:
    """
    A declared name never means the variable, not even above where it is.
    """
    assert "may not have a value yet" in refused(
        ["c:UInt8 = seen_u8", "seen_u8:UInt8 = 1", "return a"],
    )

@pytest.mark.parametrize("lines", [
    ["a = [1, 2]", "return 1"],
])
def test_an_array_in_portable_code_is_refused_for_now(
    lines:list[str],
) -> None:
    """
    Checks that arrays are read but refused, with the reason, until the
    compilers lower them.
    """
    assert ("not lowered by either compiler yet" in refused(lines))

@pytest.mark.parametrize("lines", [
    ["return a + b"],
])
def test_a_subscript_that_is_not_known_when_building_is_refused_for_now(
    lines:list[str],
) -> None:
    """
    Checks that an element with an index only known at run time is read but
    refused by the portable level until the compilers lower it.
    """
    assert ("not lowered by either compiler yet" in refused(
        ["t[b] = 1", *lines],
        "def tried(a:UInt32, b:UInt8) -> UInt32:",
    ))


@pytest.mark.parametrize("head, line, reason", [
    (
        "def tried(a:Bool, b:Bool) -> Bool:",
        "return a + b",
        "Bool has no method add, so + is not defined on it",
    ),
    (
        "def tried(a:Bool, b:Bool) -> Bool:",
        "return -a",
        "Bool has no method neg, so - is not defined on it",
    ),
    (
        "def tried(a:Bool, b:Bool) -> Bool:",
        "return a * b",
        "Bool has no method mult, so * is not defined on it",
    ),
    (
        "def tried(a:Char, b:Char) -> Char:",
        "return a / b",
        "Char has no method div, so / is not defined on it",
    ),
    (
        "def tried(a:Char, b:Char) -> Char:",
        "return a & b",
        "Char has no method bit_and, so & is not defined on it",
    ),
])
def test_an_operator_needs_a_method_on_the_class(
    head:str,
    line:str,
    reason:str,
) -> None:
    """
    Check that an operator is refused on a class that has no method for it,
    saying which method is missing.

    Args:
        head: the function's first line
        line: the one line of its body
        reason: what the error says
    """
    assert reason in refused([line], head=head)

def test_a_comparison_needs_less_on_the_class() -> None:
    """
    Check that `<` is refused on a Bool, which can be equal and not ordered,
    and that `==` is not.
    """
    head:str = "def tried(a:Bool, b:Bool) -> UInt32:"
    ordered:list[str] = [
        "if (a < b):", "    return UInt32(1)", "return UInt32(0)",
    ]
    equal:list[str] = [
        "if (a == b):", "    return UInt32(1)", "return UInt32(0)",
    ]

    assert "Bool has no method less" in refused(ordered, head=head)

    lowering_test.lowered(head + "\n    " + "\n    ".join(equal) + "\n")
