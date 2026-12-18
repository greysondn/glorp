"""
Tests of translation as a pass, on the SNES's two processors: made-up
65816 code to the 65816, and made-up SPC700 code to the SPC700. Each is
decoded from invented bytes, translated by the identity and one rule that
needs liveness, laid out, and checked byte for byte, with the cycles of
each run and the source-to-target address map.

Every address and byte is invented.
"""

from collections.abc import Sequence
from typing import Any

import pytest

from .. import context

glorp = context.glorp

# Nothing else brings it in: translation is not run by the command yet.
import glorp.translate  # noqa: E402

Address = glorp.address.Address
AddressRange = glorp.address.AddressRange
ast = glorp.lexparse.ast

W65816_START:Any = Address("snes", None, 0xC08000)
"""
Where the made-up 65816 function is.
"""

W65816_CODE:bytes = bytes.fromhex(
    "a900"      # lda #0
    "8d0002"    # sta $0200
    "ad0202"    # lda $0202
    "f003"      # beq to the rts
    "9c0102"    # stz $0201
    "60"        # rts
)
"""
The made-up 65816 function: a zero stored through a, then a test.
"""

SPC700_START:Any = Address("apu", None, 0x0400)
"""
Where the made-up SPC700 function is.
"""

SPC700_CODE:bytes = bytes.fromhex(
    "e800"      # mov a,#0
    "c410"      # mov $10,a
    "e411"      # mov a,$11
    "f003"      # beq to the ret
    "8f0112"    # mov $12,#1
    "6f"        # ret
)
"""
The made-up SPC700 function, the same shape.
"""


def decoded(isa:Any, start:Any, code:bytes, said:Any) -> Any:
    """
    Decode a made-up function.

    Args:
        isa: its processor
        start: where it is
        code: its bytes
        said: what is said of the state it is entered in, or None

    Returns:
        the tree
    """
    span:Any = AddressRange(start, start.offset + len(code))

    def read(wanted:Any) -> bytes|None:
        """
        Read the made-up copy.

        Args:
            wanted: the range

        Returns:
            its bytes, or None outside the function
        """
        ret:bytes|None = None

        if ((span.contains(wanted.start)) and (wanted.end <= span.end)):
            first:int = wanted.start.offset - start.offset
            ret = code[first:first + wanted.length]

        return ret

    states:Any = None

    if (said is not None):
        states = {start: said}

    ret:Any = glorp.decoder.Decoder(isa, read).decode(
        "made_up",
        span,
        said=states,
    )

    return ret

def zero_store(
    load:str,
    store:str,
    zero_store_mnemonic:str,
    loaded:str,
) -> Any:
    """
    Make a rule: a load of zero and a store of it become one store of zero,
    where nothing reads what the load set.

    Args:
        load: the load's mnemonic
        store: the store's
        zero_store_mnemonic: the one that stores zero
        loaded: the registers and flags the load sets, space between

    Returns:
        the rule
    """
    set_by_load:frozenset[str] = frozenset(loaded.split())

    def rule(run:Sequence[Any], facts:Sequence[Any]) -> Any:
        """
        Take a load of zero and its store.

        Args:
            run: the instructions
            facts: the facts about each

        Returns:
            two taken and one store, or None
        """
        ret:Any = None

        if (
            (len(run) >= 2) and
            (run[0].mnemonic == load) and
            (run[1].mnemonic == store) and
            (_is_zero(run[0].operands[-1])) and
            (len(facts[1].live_after & set_by_load) == 0)
        ):
            place:Any = run[1].operands[0]

            # The SPC700's store names its place first, the 65816's alone.
            ret = (2, [ast.ASTInstruction(
                run[1].isa,
                zero_store_mnemonic,
                _zero_store_operands(run[1].isa, place),
            )])

        return ret

    return rule

def _is_zero(operand:Any) -> bool:
    """
    Say whether an operand is the number zero, as an immediate.

    Args:
        operand: the operand

    Returns:
        True when it is
    """
    ret:bool = (
        (isinstance(operand, ast.ASTOperand)) and
        (operand.kind == "imm") and
        (isinstance(operand.values[0], ast.ASTNumber)) and
        (operand.values[0].value == 0)
    )

    return ret

def _zero_store_operands(isa:str, place:Any) -> list[Any]:
    """
    Write the operands of a store of zero to a place.

    Args:
        isa: the processor
        place: the place, as the store wrote it

    Returns:
        the operands
    """
    ret:list[Any] = [place]

    if (isa == "spc700"):
        ret = [place, ast.ASTOperand("imm", [ast.ASTNumber(0)], 8)]

    return ret

def translated(isa:Any, start:Any, code:bytes, said:Any, rule:Any) -> Any:
    """
    Decode and translate a made-up function to its own processor.

    Args:
        isa: the processor
        start: where it is
        code: its bytes
        said: what is said of its entry
        rule: the rule tried before the identity

    Returns:
        the translation
    """
    translator:Any = glorp.translate.Translator(
        isa,
        isa,
        [rule, glorp.translate.identity(isa.name)],
    )
    ret:Any = translator.translate(decoded(isa, start, code, said), said)

    return ret

def laid_out(isa:Any, function:Any, start:Any, said:Any) -> tuple[Any, Any]:
    """
    Lay a translated function out where its source was, and build it.

    Args:
        isa: its processor
        function: it
        start: where
        said: its entry's facts

    Returns:
        the placement, and its bytes
    """
    layout:Any = glorp.layout.Layout([isa])
    placement:Any = layout.add(function, start, entry=said)
    ret:tuple[Any, Any] = (placement, layout.build()[0]["code"])

    return ret

CASES:list[tuple[str, Any, Any, bytes, Any, Any, bytes]] = [
    (
        "w65816",
        glorp.snes.platform.Platform().instruction_set,
        W65816_START,
        W65816_CODE,
        {"m": 1, "x": 1},
        zero_store("lda", "sta", "stz", "a p.n p.z"),
        bytes.fromhex("9c0002" "ad0202" "f003" "9c0102" "60"),
    ),
    (
        "spc700",
        glorp.isa.spc700.InstructionSet(),
        SPC700_START,
        SPC700_CODE,
        None,
        zero_store("mov", "mov", "mov", "a p.n p.z"),
        bytes.fromhex("8f0010" "e411" "f003" "8f0112" "6f"),
    ),
]
"""
Each processor's case: its name, back end, start, code, entry facts, rule
and what the translation builds to.
"""


@pytest.mark.parametrize(
    "name, isa, start, code, said, rule, expected",
    CASES,
)
def test_a_translation_runs_through_the_pass(
    name:str,
    isa:Any,
    start:Any,
    code:bytes,
    said:Any,
    rule:Any,
    expected:bytes,
) -> None:
    """
    The load and store of zero become one store, as nothing reads what the
    load set before the next load writes it; the rest is kept, the branch
    to its label included; and it builds.
    """
    result:Any = translated(isa, start, code, said, rule)
    _, built = laid_out(isa, result.function, start, said)

    assert (result.function.entry_isa == name)
    assert (built == expected)
    assert ([run.taken for run in result.runs] == [2, 1, 1, 1, 1])

def test_what_is_read_later_keeps_the_load() -> None:
    """
    A load of zero whose register is read after the store is not taken by
    the rule: it leaves the function by a return, which reads all.
    """
    code:bytes = bytes.fromhex("a900" "8d0002" "60")
    result:Any = translated(
        glorp.snes.platform.Platform().instruction_set,
        W65816_START,
        code,
        {"m": 1, "x": 1},
        CASES[0][5],
    )
    mnemonics:list[str] = []

    for node in result.function.body:
        if (isinstance(node, ast.ASTInstruction)):
            mnemonics.append(node.mnemonic)

    assert (mnemonics == ["lda", "sta", "rts"])

@pytest.mark.parametrize(
    "name, isa, start, code, said, rule, expected",
    CASES,
)
def test_each_run_has_its_cycles(
    name:str,
    isa:Any,
    start:Any,
    code:bytes,
    said:Any,
    rule:Any,
    expected:bytes,
) -> None:
    """
    Each run says the cycles of what it took and of what it made, from the
    processor's own counts: the joined store is faster than the pair.
    """
    result:Any = translated(isa, start, code, said, rule)
    joined:Any = result.runs[0]

    assert (joined.target_cycles[0] < joined.source_cycles[0])

    for run in result.runs[1:]:
        assert (run.source_cycles == run.target_cycles)

@pytest.mark.parametrize(
    "name, isa, start, code, said, rule, expected",
    CASES,
)
def test_layout_gives_the_source_to_target_map(
    name:str,
    isa:Any,
    start:Any,
    code:bytes,
    said:Any,
    rule:Any,
    expected:bytes,
) -> None:
    """
    Each source place something was made from maps to where that went:
    after the joined store, everything is as much earlier as it is
    shorter, the branch's label too.
    """
    result:Any = translated(isa, start, code, said, rule)
    placement, _ = laid_out(isa, result.function, start, said)
    found:dict[Any, Any] = glorp.translate.address_map(placement)
    shorter:int = len(code) - len(expected)
    later:list[Any] = []

    for where in found:
        if (where != start):
            later.append(where)

    assert (found[start] == start)
    assert (len(later) == 4)

    for where in later:
        assert (found[where] == where.plus(-shorter))

def test_a_place_no_rule_takes_is_refused() -> None:
    """
    With no identity, an instruction the rule does not take has no
    translation, and says where it is.
    """
    isa:Any = glorp.isa.spc700.InstructionSet()
    translator:Any = glorp.translate.Translator(
        isa,
        isa,
        [zero_store("mov", "mov", "mov", "a p.n p.z")],
    )

    with pytest.raises(ValueError, match="No rule translates mov at"):
        translator.translate(decoded(isa, SPC700_START, SPC700_CODE, None))

def test_the_doc_comment_is_carried_to_the_translation() -> None:
    """
    A translated function says what its source said.
    """
    isa:Any = glorp.isa.spc700.InstructionSet()
    function:Any = decoded(isa, SPC700_START, SPC700_CODE, None)
    function.set_doc("Stores a zero.")
    translator:Any = glorp.translate.Translator(
        isa,
        isa,
        [glorp.translate.identity(isa.name)],
    )

    assert (translator.translate(function).function.doc == "Stores a zero.")

    function.set_doc(None)

    assert (translator.translate(function).function.doc is None)

def test_the_portable_level_is_not_translated() -> None:
    """
    Translation is from machine level to machine level only.
    """
    isa:Any = glorp.isa.spc700.InstructionSet()
    function:Any = ast.ASTFunctionDef("portable")
    function.add_node(ast.ASTReturn())
    translator:Any = glorp.translate.Translator(isa, isa, [])

    with pytest.raises(ValueError, match="not all at the machine level"):
        translator.translate(function)
