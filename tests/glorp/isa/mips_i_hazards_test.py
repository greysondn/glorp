"""
Tests for MIPS I's hazard rules.

Every snippet is made up for the rule it tests.
"""

import functools

import pytest

from ... import context

glorp = context.glorp
lexparse = glorp.lexparse
mips_i = glorp.isa.mips_i

ast = lexparse.ast
Address = glorp.address.Address
AddressRange = glorp.address.AddressRange
Problem = glorp.contract.Problem

START:int = 0x80100000
"""
Where each snippet is.
"""

NOP:str = "sll(reg.zero, reg.zero, 0)"
"""
The no-op.
"""

END:list[str] = ["jr(reg.ra)", NOP]
"""
A harmless end for a snippet.
"""

def assembled(lines:list[str], start:int) -> bytes:
    """
    Encode a snippet.

    Args:
        lines: its instructions, without "asm.". A target is written as a
               number.
        start: where it is

    Returns:
        its bytes
    """
    source:list[str] = ["def a():"]

    for line in lines:
        source.append(f"    asm.{line}")

    tree:ast.AST = lexparse.Parser().parse(
        lexparse.Lexer().tokenize("\n".join(source) + "\n"),
        main_isa="mips_i",
    )
    back_end:mips_i.InstructionSet = mips_i.InstructionSet()
    ret:bytes = b""

    for node in tree.body[0].body:
        here:glorp.address.Address = Address("psx", None, start + len(ret))
        ret += back_end.encode(node, here, None, None)

    return ret

def memory_read(
    memory:dict[int, bytes],
    wanted:glorp.address.AddressRange,
) -> bytes|None:
    """
    Read from some runs of bytes.

    Args:
        memory: the runs, by where they start
        wanted: what to read

    Returns:
        the bytes, or None if they are in none of the runs
    """
    ret:bytes|None = None

    for start, code in memory.items():
        first:int = wanted.start.offset - start

        if ((first >= 0) and (wanted.end <= start + len(code))):
            ret = code[first:first + wanted.length]

    return ret

def broken(
    lines:list[str],
    entered:tuple[int, ...]=(),
    around:tuple[tuple[int, str], ...]=(),
    start:int=START,
) -> list[glorp.contract.Problem]:
    """
    Check a snippet.

    Args:
        lines: its instructions
        entered: places in it known to be jumped to
        around: single instructions that are elsewhere in memory
        start: where the snippet is

    Returns:
        the rules it breaks
    """
    memory:dict[int, bytes] = {start: assembled(lines, start)}

    for place, line in around:
        memory[place] = assembled([line], place)

    first:glorp.address.Address = Address("psx", None, start)
    places:list[glorp.address.Address] = []

    for place in entered:
        places.append(Address("psx", None, place))

    ret:list[glorp.contract.Problem] = mips_i.InstructionSet().check(
        [AddressRange(first, start + len(memory[start]))],
        places,
        functools.partial(memory_read, memory),
    )

    return ret

def rules(problems:list[glorp.contract.Problem]) -> set[str]:
    """
    Name the rules some problems break.

    Args:
        problems: the problems

    Returns:
        the rules' names
    """
    ret:set[str] = set()

    for problem in problems:
        ret.add(problem["key"][0])

    return ret

LW:str = "lw(reg.t0, offset(0, reg.a0))"
"""
A load of t0.
"""

USE:str = "addu(reg.t1, reg.t0, reg.zero)"
"""
A read of t0.
"""

IRGB_WRITE:str = "mtc2(reg.t0, reg.cop2_data28)"
"""
A write to IRGB.
"""

IR1_READ:str = "mfc2(reg.t1, reg.cop2_data9)"
"""
A read of IR1.
"""

BROKEN:list[tuple[str, list[str]]] = [
    ("load delay", [LW, USE]),
    ("load delay", [LW, "sw(reg.t0, offset(0, reg.a1))"]),
    ("load delay", [LW, "lw(reg.t1, offset(0, reg.t0))"]),
    ("load delay", [LW, "lwl(reg.t1, offset(3, reg.t0))"]),
    ("load delay", [LW, "lwr(reg.t0, offset(0, reg.t0))"]),
    ("load delay", [LW, "bne(reg.t0, reg.zero, 0x80100008)", NOP]),
    ("load delay", ["mfc2(reg.t0, reg.cop2_data1)", USE]),
    ("load delay", ["cfc2(reg.t0, reg.cop2_control1)", USE]),
    ("load delay", ["mfc0(reg.t0, reg.cop0_data13)", USE]),
    ("HI and LO read", ["mfhi(reg.t0)", "mult(reg.t1, reg.t2)"]),
    ("HI and LO read", ["mflo(reg.t0)", NOP, "mtlo(reg.t1)"]),
    ("HI and LO read", ["mfhi(reg.t0)", NOP, "divu(reg.t1, reg.t2)"]),
    ("half write", ["mult(reg.t1, reg.t2)", "mthi(reg.t3)", NOP,
                    "mflo(reg.t0)"]),
    ("half write", ["div(reg.t1, reg.t2)", "mtlo(reg.t3)", "mfhi(reg.t0)"]),
    ("delay slot", ["jal(0x80100010)", "jr(reg.t0)", NOP]),
    ("delay slot", ["jal(0x80100010)", "cop2(0x180001)"]),
    ("link register", ["jalr(reg.t9, reg.t9)", NOP]),
    ("GTE write", ["mtc2(reg.t0, reg.cop2_data0)", "cop2(0x180001)"]),
    ("GTE write", ["ctc2(reg.t0, reg.cop2_control5)", NOP,
                   "cop2(0x180001)"]),
    ("GTE write", ["lwc2(reg.cop2_data0, offset(0, reg.a0))",
                   "cop2(0x180001)"]),
    ("GTE write", ["mtc2(reg.t0, reg.cop2_data3)",
                   "mfc2(reg.t1, reg.cop2_data3)"]),
    ("GTE write", ["mtc2(reg.t0, reg.cop2_data3)", NOP,
                   "swc2(reg.cop2_data3, offset(0, reg.a0))"]),
    ("GTE write", [IRGB_WRITE, NOP, NOP, IR1_READ]),
    ("GTE switched on", ["mtc0(reg.t0, reg.cop0_data12)", NOP,
                         "cop2(0x180001)"]),
]
"""
A rule, and a snippet that breaks that rule and no other.
"""

ALLOWED:list[list[str]] = [
    [LW, NOP, USE],
    [LW, "addu(reg.t1, reg.t2, reg.t3)"],
    [LW, "addiu(reg.t0, reg.zero, 1)"],
    [LW, LW],
    [LW, "lwl(reg.t0, offset(3, reg.a0))"],
    ["lw(reg.zero, offset(0, reg.a0))",
     "addu(reg.t1, reg.zero, reg.zero)"],
    ["lwl(reg.t0, offset(3, reg.a0))", "lwr(reg.t0, offset(0, reg.a0))"],
    ["mult(reg.t1, reg.t2)", "mflo(reg.t0)"],
    ["mfhi(reg.t0)", NOP, NOP, "mult(reg.t1, reg.t2)"],
    ["mfhi(reg.t0)", "mtlo(reg.t1)"],
    ["mult(reg.t1, reg.t2)", "mfhi(reg.t0)", NOP, NOP, "mthi(reg.t3)",
     "mflo(reg.t4)"],
    ["mult(reg.t1, reg.t2)", "mthi(reg.t3)", "mtlo(reg.t4)",
     "mflo(reg.t0)"],
    ["jal(0x80100008)", NOP],
    ["jalr(reg.ra, reg.t9)", NOP],
    ["mtc2(reg.t0, reg.cop2_data0)", NOP, NOP, "cop2(0x180001)"],
    ["mtc2(reg.t0, reg.cop2_data3)", "mfc2(reg.t1, reg.cop2_data4)"],
    ["cop2(0x180001)", "mfc2(reg.t1, reg.cop2_data9)"],
    [IRGB_WRITE, NOP, NOP, NOP, IR1_READ],
    ["mtc0(reg.t0, reg.cop0_data12)", NOP, NOP, "cop2(0x180001)"],
]
"""
Snippets that break nothing, most of them just inside a rule.
"""

@pytest.mark.parametrize("rule,lines", BROKEN)
def test_each_rule_is_found(rule:str, lines:list[str]) -> None:
    """
    Checks a snippet that breaks a rule is found, as that rule only.
    """
    assert (rules(broken([*lines, *END])) == {rule})

@pytest.mark.parametrize("lines", ALLOWED)
def test_what_is_allowed_passes(lines:list[str]) -> None:
    """
    Checks a snippet that breaks nothing.
    """
    assert (broken([*lines, *END]) == [])

def test_the_fix_that_is_given_is_the_fix() -> None:
    """
    Checks that the error's count of no-ops, put where it says, passes.
    """
    write:str = "mtc2(reg.t0, reg.cop2_data0)"
    command:str = "cop2(0x180001)"
    found:list[glorp.contract.Problem] = broken([write, command, *END])

    assert (len(found) == 1)
    assert ("put 2 x asm.sll" in found[0]["message"])
    assert ("after psx 0x80100000" in found[0]["message"])
    assert (broken([write, NOP, NOP, command, *END]) == [])

def test_a_load_in_a_slot_meets_the_target() -> None:
    """
    Checks that what follows a delay slot is the jump's target, and that
    the advice is not to write between a jump and its slot.
    """
    lines:list[str] = ["j(0x8010000c)", LW, NOP, USE, *END]
    found:list[glorp.contract.Problem] = broken(lines)

    assert (rules(found) == {"load delay"})
    assert ("move it before the jump" in found[0]["message"])
    assert (broken(["j(0x80100008)", LW, NOP, USE, *END]) == [])

def test_a_branch_has_two_nexts() -> None:
    """
    Checks both ways out of a branch's slot, and that a branch which is
    always taken has only one.
    """
    taken:list[str] = ["bne(reg.a0, reg.a1, 0x8010000c)", LW, NOP, USE]
    passed:list[str] = ["bne(reg.a0, reg.a1, 0x8010000c)", LW, USE, NOP]
    always:list[str] = ["beq(reg.zero, reg.zero, 0x8010000c)", LW, USE, NOP]

    assert (rules(broken([*taken, *END])) == {"load delay"})
    assert (rules(broken([*passed, *END])) == {"load delay"})
    assert (broken([*always, *END]) == [])

def test_a_slot_that_is_jumped_to_also_falls_through() -> None:
    """
    Checks the next that is easy to miss: the one under an entered slot.
    """
    lines:list[str] = ["j(0x80100010)", LW, USE, NOP, *END]

    assert (broken(lines) == [])
    assert (rules(broken(lines, entered=(START + 4,))) == {"load delay"})

    # A jump in the code says it is entered without being told.
    back:list[str] = [*lines, "j(0x80100004)", NOP]

    assert (rules(broken(back)) == {"load delay"})

def test_what_is_out_of_sight_is_taken_to_collide() -> None:
    """
    Checks a load and a read of LO in a return's slot.
    """
    assert (rules(broken(["jr(reg.ra)", LW])) == {"load delay"})
    assert (
        rules(broken(["jr(reg.ra)", "mflo(reg.t0)"])) == {"HI and LO read"}
    )

def test_what_is_around_the_code_is_looked_at() -> None:
    """
    Checks a load in a call's slot against the callee's first instruction.
    """
    callee:int = 0x80200000
    lines:list[str] = ["jal(0x80200000)", LW, *END]

    assert (rules(broken(lines)) == {"load delay"})
    assert (broken(lines, around=((callee, "addiu(reg.v0, reg.zero, 1)"),)) ==
        [])
    assert (
        rules(broken(lines, around=((callee, USE),))) == {"load delay"}
    )

def test_an_empty_delay_slot_is_found() -> None:
    """
    Checks a jump with nothing after it.
    """
    assert (rules(broken(["jr(reg.ra)"])) == {"delay slot"})

def test_a_problem_is_the_same_wherever_the_code_is() -> None:
    """
    Checks that moving code changes no key, so the count of what the
    user's copy has still covers it.
    """
    here:list[glorp.contract.Problem] = broken([LW, USE, *END])
    there:list[glorp.contract.Problem] = broken(
        [LW, USE, *END],
        start=0x80180000,
    )

    assert (here[0]["key"] == there[0]["key"])
    assert (here[0]["address"] != there[0]["address"])
