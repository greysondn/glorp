"""
Rules that translate SM83 code to the 65816, for a Game Boy program that
runs on the SNES (M7c, step 10). They are rules for `glorp.translate`, and
each takes one instruction, or a compare and the jump that reads its carry.

The register mapping:

| SM83 | 65816 |
|---|---|
| a | the accumulator, 8 bits; X and Y are 8 bit scratch |
| b, c, d, e, h, l | bytes of the direct page, at the offsets in `OFFSETS` |
| bc, de, hl | two bytes, low first: a word, so (hl) is direct indirect |
| f.z, f.c | the 65816's Z and C |
| f.n, f.h | not kept |

The direct page register is the program's to set, so that the registers
are where `OFFSETS` says; the 65816 runs with 8 bit A, X and Y. Z is native
for every instruction that sets it, and a sequence that would spoil Z or C
when something reads it afterwards saves and puts back the flags (php and
plp), which is skipped where the liveness of the translation says nothing
reads them. The carry of a subtraction is the other way round on the 65816:
`sub` and `cp` leave the borrow as its opposite, which is put right on the
spot when anything reads it, and when the next instruction is the only
reader, a jump on c or nc, the jump is flipped and the carry is left as it
is (`fused_compare`).

Jumps are written to reach any distance: a conditional jump is the opposite
branch over a `jmp`, call or `rts`, and only to a name. A target that is a
bare number is a place the rules do not know, so no rule takes it and the
translation stops there.

What these rules do not translate yet is left for the later slices of the
step: the stack and push and pop, the shifts, rotates and bit
instructions, decimal adjust (which is what would read f.n and f.h, so
neither is kept), add to hl, loads from an address, and the high page.
No rule takes those, so a function that has one stops with a place no rule
took. `daa` and `push af` are refused outright, so that the flags that are
not kept are never read without saying so.
"""

from collections.abc import Sequence

from glorp.address import Address
from glorp.lexparse.ast import (
    SOURCE_ADDRESS,
    ASTInstruction,
    ASTLabel,
    ASTLabelReference,
    ASTNode,
    ASTNumber,
    ASTOperand,
    ASTReference,
    ASTRegister,
)
from glorp.translate import (
    Facts,
    Rule,
)

SOURCE:str = "sm83"
"""
The processor translated from.
"""

TARGET:str = "w65816"
"""
The processor translated to.
"""

OFFSETS:dict[str, int] = {
    "c": 0,
    "b": 1,
    "e": 2,
    "d": 3,
    "l": 4,
    "h": 5,
}
"""
Where each register is in the direct page. Each pair is two bytes in a row,
low first.
"""

PAIR_OFFSETS:dict[str, int] = {"bc": 0, "de": 2, "hl": 4}
"""
Where each pair's low byte is, which is where its word is.
"""

SCRATCH:int = 6
"""
A direct page byte the rules may spoil, where A has to be an operand.
"""

SCRATCH_TWO:int = 7
"""
A second, for a rule that needs two.
"""

SCRATCH_THREE:int = 8
"""
A third.
"""

ROTATES:dict[str, str] = {
    "rlca": "rlc",
    "rrca": "rrc",
    "rla": "rl",
    "rra": "rr",
}
"""
The instructions that rotate a, by the rotate they are and which also
clear Z.
"""

SHIFTS:frozenset[str] = frozenset((
    "rlc", "rrc", "rl", "rr", "sla", "sra", "srl", "swap",
))
"""
The shifts, rotates and swap of one register or (hl).
"""

POINTERS:dict[str, str] = {
    "at_hl": "hl",
    "at_hl_increment": "hl",
    "at_hl_decrement": "hl",
    "at_bc": "bc",
    "at_de": "de",
}
"""
Each operand that is memory at an address in a pair, and which pair.
"""

ARITHMETIC:dict[str, str] = {
    "add": "adc",
    "adc": "adc",
    "sub": "sbc",
    "sbc": "sbc",
    "and": "and",
    "or": "ora",
    "xor": "eor",
    "cp": "cmp",
}
"""
The 65816's instruction for each of the SM83's that work on a.
"""

BORROWS:frozenset[str] = frozenset(("sub", "sbc", "cp"))
"""
The ones whose carry is a borrow, which the 65816 keeps the other way up.
"""

LOGIC:frozenset[str] = frozenset(("and", "or", "xor"))
"""
The ones that leave the carry clear.
"""

REFUSED:frozenset[str] = frozenset(("daa",))
"""
What reads the flags that are not kept.
"""

BRANCH_OVER:dict[str, str] = {
    "z": "bne",
    "nz": "beq",
    "c": "bcc",
    "nc": "bcs",
}
"""
The branch that goes over a jump that is taken on a condition, by the
condition as the SM83 says it and as the carry is kept at rest.
"""

BRANCH_OVER_BORROW:dict[str, str] = {
    "c": "bcs",
    "nc": "bcc",
}
"""
The same where the carry is the other way up, as it is just after a
subtraction or a compare.
"""

JUMPS:dict[str, str] = {"jr": "jmp", "jp": "jmp", "call": "jsr"}
"""
The 65816's instruction for each of the SM83's that goes to a place.
"""

def _instruction(mnemonic:str, *operands:ASTNode) -> ASTInstruction:
    """
    Make a 65816 instruction.

    Args:
        mnemonic: its name
        operands: what it works on

    Returns:
        it
    """
    ret:ASTInstruction = ASTInstruction(TARGET, mnemonic, list(operands))

    return ret


def _direct(offset:int) -> ASTOperand:
    """
    Name a byte of the direct page.

    Args:
        offset: where

    Returns:
        the operand
    """
    ret:ASTOperand = ASTOperand("direct", [ASTNumber(offset)])

    return ret


def _indirect(offset:int) -> ASTOperand:
    """
    Name the byte a direct page word points to.

    Args:
        offset: where the word is

    Returns:
        the operand
    """
    ret:ASTOperand = ASTOperand("direct_indirect", [ASTNumber(offset)])

    return ret


def _immediate(number:int) -> ASTOperand:
    """
    Write a byte as an immediate.

    Args:
        number: its value

    Returns:
        the operand
    """
    ret:ASTOperand = ASTOperand("imm", [ASTNumber(number)], 8)

    return ret


def _branch(mnemonic:str, label:str) -> ASTInstruction:
    """
    Write a branch to one of the function's own labels.

    Args:
        mnemonic: the branch
        label: where it goes

    Returns:
        it
    """
    ret:ASTInstruction = _instruction(
        mnemonic,
        ASTOperand("relative", [ASTLabelReference(label)]),
    )

    return ret


def _label_of(first:ASTInstruction) -> str:
    """
    Make the start of the names of the labels a rule needs, from where the
    instruction was, so that no two are alike in a function.

    Args:
        first: the first instruction a rule took

    Returns:
        the start of the names, which a rule adds to

    Raises:
        ValueError: when the instruction does not say where it was
    """
    where:Address|None = first.annotations.get(SOURCE_ADDRESS)

    if (where is None):
        raise ValueError(f"{first.mnemonic} has no source address")

    named:str = str(where.bank).replace(":", "_")
    ret:str = f"gb_{named}_{where.offset:04x}"

    return ret


def _preserving(
    nodes:list[ASTNode],
    live:frozenset[str],
    spoils:bool,
) -> list[ASTNode]:
    """
    Keep Z as it was across a sequence that would spoil it, if anything
    reads it later.

    Args:
        nodes: the sequence
        live: what may be read after it
        spoils: whether it changes Z, which is what it would spoil

    Returns:
        the sequence, between php and plp when it is needed
    """
    ret:list[ASTNode] = nodes

    if ((spoils) and ("f.z" in live)):
        ret = [_instruction("php"), *nodes, _instruction("plp")]

    return ret


def _flip(base:str) -> list[ASTNode]:
    """
    Put the carry the other way up, leaving Z as it is.

    Args:
        base: the start of the names for the labels it needs

    Returns:
        the sequence
    """
    ret:list[ASTNode] = [
        _branch("bcc", f"{base}_set"),
        _instruction("clc"),
        _branch("bra", f"{base}_end"),
        ASTLabel(f"{base}_set"),
        _instruction("sec"),
        ASTLabel(f"{base}_end"),
    ]

    return ret


def _name_of(operand:ASTNode) -> str|None:
    """
    Name a register operand.

    Args:
        operand: the operand

    Returns:
        the register, or None
    """
    ret:str|None = None

    if (isinstance(operand, ASTRegister)):
        ret = operand.name

    return ret


def _kind_of(operand:ASTNode) -> str|None:
    """
    Say what kind an operand says.

    Args:
        operand: the operand

    Returns:
        its kind, or None for a register or a number
    """
    ret:str|None = None

    if (isinstance(operand, ASTOperand)):
        ret = operand.kind

    return ret


def _number_in(operand:ASTNode) -> int|None:
    """
    Read the number an operand holds.

    Args:
        operand: the operand

    Returns:
        the number, or None where it holds a name or none
    """
    ret:int|None = None

    if (
        (isinstance(operand, ASTOperand)) and
        (len(operand.values) > 0) and
        (isinstance(operand.values[0], ASTNumber))
    ):
        ret = operand.values[0].value

    return ret


def _target_of(operand:ASTNode) -> ASTNode|None:
    """
    Find the name a jump goes to.

    Args:
        operand: a jump's operand, relative or absolute

    Returns:
        the name's reference, or None for a bare number
    """
    ret:ASTNode|None = None

    if (
        (isinstance(operand, ASTOperand)) and
        (len(operand.values) > 0) and
        (isinstance(operand.values[0], ASTReference))
    ):
        ret = operand.values[0]

    return ret


def _stepped(pair:str, step:int, base:str) -> list[ASTNode]:
    """
    Move a pair by one, as a word, which spoils Z.

    Args:
        pair: bc, de or hl
        step: 1 or -1
        base: the start of the name for the label it needs

    Returns:
        the sequence, which uses X
    """
    low:int = PAIR_OFFSETS[pair]
    skip:str = f"{base}_step"
    ret:list[ASTNode]

    if (step > 0):
        ret = [
            _instruction("inc", _direct(low)),
            _branch("bne", skip),
            _instruction("inc", _direct(low + 1)),
            ASTLabel(skip),
        ]
    else:
        ret = [
            _instruction("ldx", _direct(low)),
            _branch("bne", skip),
            _instruction("dec", _direct(low + 1)),
            ASTLabel(skip),
            _instruction("dec", _direct(low)),
        ]

    return ret


def _source_of(operand:ASTNode) -> ASTOperand|None:
    """
    Say how a byte that is read is reached on the 65816 by an instruction
    that takes a memory operand: a register's byte, an immediate, or what
    a pair points to.

    Args:
        operand: the SM83's operand

    Returns:
        the 65816's, or None where the accumulator is it or it is not
        reached this way
    """
    ret:ASTOperand|None = None
    name:str|None = _name_of(operand)
    kind:str|None = _kind_of(operand)

    if ((name is not None) and (name in OFFSETS)):
        ret = _direct(OFFSETS[name])
    elif ((kind == "imm") and (_number_in(operand) is not None)):
        ret = _immediate(_number_in(operand) or 0)
    elif ((kind is not None) and (kind in POINTERS)):
        ret = _indirect(PAIR_OFFSETS[POINTERS[kind]])

    return ret


def _after_pointer(operand:ASTNode, base:str) -> list[ASTNode]:
    """
    Make the step that follows a load or store through (hl+) or (hl-).

    Args:
        operand: the memory operand
        base: the start of the name for the label it needs

    Returns:
        the step, or nothing
    """
    ret:list[ASTNode] = []
    kind:str|None = _kind_of(operand)

    if (kind == "at_hl_increment"):
        ret = _stepped("hl", 1, base)
    elif (kind == "at_hl_decrement"):
        ret = _stepped("hl", -1, base)

    return ret


def _load(
    run:Sequence[ASTInstruction],
    live:frozenset[str],
) -> list[ASTNode]|None:
    """
    Translate a load of a byte.

    Args:
        run: the instructions, of which the first is the load
        live: what may be read after it

    Returns:
        what it becomes, or None where no rule takes it
    """
    target, source = run[0].operands
    ret:list[ASTNode]|None = None
    name:str|None = _name_of(target)
    kind:str|None = _kind_of(target)
    held:ASTOperand|None = _source_of(source)
    base:str = _label_of(run[0])

    if (name == "a"):
        ret = _load_a(source, held, live, base)
    elif ((name is not None) and (name in OFFSETS)):
        ret = _load_register(OFFSETS[name], source, held, live, base)
    elif ((kind is not None) and (kind in POINTERS)):
        ret = _store_byte(target, source, live, base)

    return ret


def _load_a(
    source:ASTNode,
    held:ASTOperand|None,
    live:frozenset[str],
    base:str,
) -> list[ASTNode]|None:
    """
    Translate a load into a.

    Args:
        source: the SM83's source operand
        held: how the 65816 reaches it, or None
        live: what may be read after it
        base: the start of the names of labels it needs

    Returns:
        what it becomes, or None where no rule takes it
    """
    ret:list[ASTNode]|None = None

    if (_name_of(source) == "a"):
        ret = []
    elif (held is not None):
        nodes:list[ASTNode] = [_instruction("lda", held)]
        nodes += _after_pointer(source, base)
        ret = _preserving(nodes, live, True)

    return ret


def _load_register(
    offset:int,
    source:ASTNode,
    held:ASTOperand|None,
    live:frozenset[str],
    base:str,
) -> list[ASTNode]|None:
    """
    Translate a load into one of b, c, d, e, h or l.

    Args:
        offset: where the register is in the direct page
        source: the SM83's source operand
        held: how the 65816 reaches it, or None
        live: what may be read after it
        base: the start of the names of labels it needs

    Returns:
        what it becomes, or None where no rule takes it
    """
    ret:list[ASTNode]|None = None
    kind:str|None = _kind_of(source)

    if (_name_of(source) == "a"):
        ret = [_instruction("sta", _direct(offset))]
    elif ((kind == "imm") and (_number_in(source) == 0)):
        ret = [_instruction("stz", _direct(offset))]
    elif ((held is not None) and (held.kind in ("imm", "direct"))):
        ret = _preserving([
            _instruction("ldx", held),
            _instruction("stx", _direct(offset)),
        ], live, True)
    elif (held is not None):
        # A is parked in Y while it loads.
        nodes:list[ASTNode] = [
            _instruction("tay"),
            _instruction("lda", held),
            _instruction("sta", _direct(offset)),
            _instruction("tya"),
        ]
        nodes += _after_pointer(source, base)
        ret = _preserving(nodes, live, True)

    return ret


def _store_byte(
    target:ASTNode,
    source:ASTNode,
    live:frozenset[str],
    base:str,
) -> list[ASTNode]|None:
    """
    Translate a store of a byte through a pair.

    Args:
        target: the SM83's memory operand
        source: what it stores: a, a register or an immediate
        live: what may be read after it
        base: the start of the names of labels it needs

    Returns:
        what it becomes, or None where no rule takes it
    """
    ret:list[ASTNode]|None = None
    pair:str = POINTERS[_kind_of(target) or ""]
    place:ASTOperand = _indirect(PAIR_OFFSETS[pair])
    held:ASTOperand|None = _source_of(source)
    nodes:list[ASTNode]|None = None

    if (_name_of(source) == "a"):
        nodes = [_instruction("sta", place)]
    elif (held is not None):
        # A is parked in X while it takes the byte.
        nodes = [
            _instruction("tax"),
            _instruction("lda", held),
            _instruction("sta", place),
            _instruction("txa"),
        ]

    if (nodes is not None):
        nodes += _after_pointer(target, base)
        ret = _preserving(nodes, live, len(nodes) > 1)

    return ret


def _load_word(
    run:Sequence[ASTInstruction],
    live:frozenset[str],
) -> list[ASTNode]|None:
    """
    Translate a load of an immediate into bc, de or hl.

    Args:
        run: the instructions, of which the first is the load
        live: what may be read after it

    Returns:
        what it becomes, or None where no rule takes it
    """
    target, source = run[0].operands
    ret:list[ASTNode]|None = None
    name:str|None = _name_of(target)
    number:int|None = _number_in(source)

    if (
        (name in PAIR_OFFSETS) and
        (_kind_of(source) == "imm") and
        (number is not None)
    ):
        low:int = PAIR_OFFSETS[name or ""]
        nodes:list[ASTNode] = []
        spoils:bool = False

        for offset, value in ((low, number % 0x100), (low + 1, number >> 8)):
            if (value == 0):
                nodes.append(_instruction("stz", _direct(offset)))
            else:
                nodes.append(_instruction("ldx", _immediate(value)))
                nodes.append(_instruction("stx", _direct(offset)))
                spoils = True

        ret = _preserving(nodes, live, spoils)

    return ret


def _step(
    run:Sequence[ASTInstruction],
    live:frozenset[str],
) -> list[ASTNode]|None:
    """
    Translate inc and dec.

    Args:
        run: the instructions, of which the first is the inc or dec
        live: what may be read after it

    Returns:
        what it becomes, or None where no rule takes it
    """
    mnemonic:str = run[0].mnemonic
    operand:ASTNode = run[0].operands[0]
    name:str|None = _name_of(operand)
    kind:str|None = _kind_of(operand)
    step:int = 1
    ret:list[ASTNode]|None = None

    if (mnemonic == "dec"):
        step = -1

    if (name == "a"):
        ret = [_instruction(mnemonic, ASTRegister("a"))]
    elif ((name is not None) and (name in OFFSETS)):
        ret = [_instruction(mnemonic, _direct(OFFSETS[name]))]
    elif ((name is not None) and (name in PAIR_OFFSETS)):
        ret = _preserving(_stepped(name, step, _label_of(run[0])), live, True)
    elif (kind == "at_hl"):
        # A is parked in X; plp puts Z back after the txa spoils it.
        place:ASTOperand = _indirect(PAIR_OFFSETS["hl"])
        ret = [
            _instruction("tax"),
            _instruction("lda", place),
            _instruction(mnemonic, ASTRegister("a")),
            _instruction("sta", place),
        ]

        if ("f.z" in live):
            ret += [_instruction("php"), _instruction("txa")]
            ret.append(_instruction("plp"))
        else:
            ret.append(_instruction("txa"))

    return ret


def _arithmetic(
    run:Sequence[ASTInstruction],
    live:frozenset[str],
    keeps_borrow:bool=False,
) -> list[ASTNode]|None:
    """
    Translate an add, subtract, logic or compare on a.

    Args:
        run: the instructions, of which the first is the one
        live: what may be read after it
        keeps_borrow: whether the carry of a subtraction or compare is left
                      the other way up, because the jump after reads it

    Returns:
        what it becomes, or None where no rule takes it
    """
    node:ASTInstruction = run[0]
    ret:list[ASTNode]|None = None
    source:ASTNode = node.operands[-1]
    held:ASTOperand|None = _source_of(source)
    nodes:list[ASTNode] = []
    base:str = _label_of(node)

    if (_name_of(source) == "a"):
        nodes.append(_instruction("sta", _direct(SCRATCH)))
        held = _direct(SCRATCH)

    if (held is not None):
        mnemonic:str = node.mnemonic
        is_borrow:bool = (mnemonic in BORROWS)

        if (mnemonic == "add"):
            nodes.append(_instruction("clc"))
        elif (mnemonic == "sub"):
            nodes.append(_instruction("sec"))
        elif (mnemonic == "sbc"):
            nodes += _flip(f"{base}_in")

        nodes.append(_instruction(ARITHMETIC[mnemonic], held))

        if (mnemonic in LOGIC):
            nodes.append(_instruction("clc"))
        elif ((is_borrow) and (not keeps_borrow) and ("f.c" in live)):
            nodes += _flip(f"{base}_out")

        ret = nodes

    return ret


def _jump(
    run:Sequence[ASTInstruction],
    borrow:bool=False,
) -> list[ASTNode]|None:
    """
    Translate a jump, call or return, conditional or not.

    Args:
        run: the instructions, of which the first is it
        borrow: whether the carry is the other way up, as after a
                subtraction or compare that the jump is the only reader of

    Returns:
        what it becomes, or None where no rule takes it
    """
    node:ASTInstruction = run[0]
    condition:str|None = None
    place:ASTNode|None = None
    ret:list[ASTNode]|None = None
    goes:str = "rts"

    for operand in node.operands:
        kind:str|None = _kind_of(operand)

        if ((kind is not None) and (kind.startswith("if_"))):
            condition = kind[3:]
        elif (kind in ("relative", "absolute")):
            place = _target_of(operand)

    if (node.mnemonic in JUMPS):
        goes = JUMPS[node.mnemonic]

    if (
        (node.mnemonic in ("ret", "reti")) or
        ((node.mnemonic in JUMPS) and (place is not None))
    ):
        operands:list[ASTNode] = []

        if (place is not None):
            operands = [ASTOperand("absolute", [place])]

        ret = _conditionally(
            _instruction(goes, *operands),
            condition,
            borrow,
            _label_of(node),
        )

    return ret


def _conditionally(
    taken:ASTInstruction,
    condition:str|None,
    borrow:bool,
    base:str,
) -> list[ASTNode]:
    """
    Make an instruction happen only where a condition holds.

    Args:
        taken: the instruction
        condition: nz, z, nc or c, or None for always
        borrow: whether the carry is the other way up
        base: the start of the name for the label it needs

    Returns:
        the opposite branch over it, or it alone
    """
    ret:list[ASTNode] = [taken]

    if (condition is not None):
        over:str = BRANCH_OVER[condition]

        if ((borrow) and (condition in BRANCH_OVER_BORROW)):
            over = BRANCH_OVER_BORROW[condition]

        ret = [_branch(over, f"{base}_over"), taken, ASTLabel(f"{base}_over")]

    return ret


def _reads_carry_only(first:Facts, second:ASTInstruction, then:Facts) -> bool:
    """
    Say whether the next instruction is a jump on c or nc, and nothing
    after it reads the carry. A call is not one: what it calls may read it,
    and a return or a jump out is read by whatever it leaves for.

    Args:
        first: the facts of the subtraction or compare
        second: the jump
        then: the jump's facts

    Returns:
        True when the carry can stay the other way up
    """
    kinds:list[str|None] = [_kind_of(op) for op in second.operands]
    ret:bool = (
        (second.mnemonic in ("jr", "jp")) and
        (("if_c" in kinds) or ("if_nc" in kinds)) and
        ("f.c" not in then.live_after)
    )

    return ret


def fused_compare(
    run:Sequence[ASTInstruction],
    facts:Sequence[Facts],
) -> tuple[int, list[ASTNode]]|None:
    """
    A rule: a subtract or compare and the jump on its carry, where nothing
    else reads the carry, leave the carry as the 65816 has it and flip the
    jump.

    Args:
        run: the instructions
        facts: the facts about each

    Returns:
        two taken and what they become, or None
    """
    ret:tuple[int, list[ASTNode]]|None = None

    if (
        (len(run) >= 2) and
        (run[0].isa == SOURCE) and
        (run[0].mnemonic in ("sub", "cp")) and
        (_reads_carry_only(facts[0], run[1], facts[1]))
    ):
        first:list[ASTNode]|None = _arithmetic(run, facts[0].live_after, True)
        second:list[ASTNode]|None = _jump(run[1:], borrow=True)

        if ((first is not None) and (second is not None)):
            ret = (2, first + second)

    return ret


def each_instruction(
    run:Sequence[ASTInstruction],
    facts:Sequence[Facts],
) -> tuple[int, list[ASTNode]]|None:
    """
    A rule: one SM83 instruction becomes the 65816's, with the flags that
    are read afterwards.

    Args:
        run: the instructions
        facts: the facts about each

    Returns:
        one taken and what it becomes, or None where it has no rule

    Raises:
        ValueError: for an instruction that reads the flags that are not
                    kept
    """
    node:ASTInstruction = run[0]
    live:frozenset[str] = facts[0].live_after
    made:list[ASTNode]|None = None

    if (node.isa == SOURCE):
        made = _translated(run, live)

    ret:tuple[int, list[ASTNode]]|None = None

    if (made is not None):
        ret = (1, made)

    return ret


def _translated(
    run:Sequence[ASTInstruction],
    live:frozenset[str],
) -> list[ASTNode]|None:
    """
    Translate the first of a run by its mnemonic.

    Args:
        run: the instructions
        live: what may be read after the first

    Returns:
        what it becomes, or None where it has no rule

    Raises:
        ValueError: for an instruction that reads the flags not kept
    """
    mnemonic:str = run[0].mnemonic
    ret:list[ASTNode]|None = None

    if (mnemonic in REFUSED):
        raise ValueError(
            f"{mnemonic} reads the flags n and h, which are not kept"
        )

    if (mnemonic == "nop"):
        ret = [_instruction("nop")]
    elif (mnemonic == "ld"):
        ret = _load(run, live)

        if (ret is None):
            ret = _load_word(run, live)
    elif (mnemonic in ("inc", "dec")):
        ret = _step(run, live)
    elif ((mnemonic == "add") and (_name_of(run[0].operands[0]) == "hl")):
        ret = _add_hl(run, live)
    elif (mnemonic in ARITHMETIC):
        ret = _arithmetic(run, live)
    elif (mnemonic in SHIFTS):
        ret = _shift(run, live)
    elif (mnemonic in ROTATES):
        ret = _rotate_a(run, live)
    elif (mnemonic in ("bit", "res", "set")):
        ret = _bits(run, live)
    elif (mnemonic in ("push", "pop")):
        ret = _stacked(run, live)
    elif (mnemonic in ("cpl", "scf", "ccf")):
        ret = _flags(run, live)
    elif (mnemonic in ("jr", "jp", "call", "ret", "reti")):
        ret = _jump(run)

    return ret


def rules() -> list[Rule]:
    """
    Give the rules, in the order they are tried.

    Returns:
        the compare and its jump first, then each instruction alone
    """
    ret:list[Rule] = [fused_compare, each_instruction]

    return ret


def _shift_ops(mnemonic:str) -> list[ASTNode]:
    """
    Say how a shift or rotate is done on A, leaving Z as the result's and C
    as the bit that went out.

    Args:
        mnemonic: rlc, rrc, rl, rr, sla, sra, srl or swap

    Returns:
        the sequence, which may use the scratch bytes
    """
    a:ASTRegister = ASTRegister("a")
    held:ASTOperand = _direct(SCRATCH)
    ret:list[ASTNode] = []

    if (mnemonic == "sla"):
        ret = [_instruction("asl", a)]
    elif (mnemonic == "srl"):
        ret = [_instruction("lsr", a)]
    elif (mnemonic == "rl"):
        ret = [_instruction("rol", a)]
    elif (mnemonic == "rr"):
        ret = [_instruction("ror", a)]
    elif (mnemonic == "rlc"):
        # The shift puts the top bit in C; the rotate takes it back in.
        ret = [
            _instruction("sta", held),
            _instruction("asl", a),
            _instruction("lda", held),
            _instruction("rol", a),
        ]
    elif (mnemonic == "rrc"):
        ret = [
            _instruction("sta", held),
            _instruction("lsr", a),
            _instruction("lda", held),
            _instruction("ror", a),
        ]
    elif (mnemonic == "sra"):
        # Comparing with 0x80 puts the top bit in C, which the rotate
        # takes in at the top.
        ret = [_instruction("cmp", _immediate(0x80)), _instruction("ror", a)]
    else:
        ret = _swap_ops()

    return ret


def _swap_ops() -> list[ASTNode]:
    """
    Say how the halves of A are swapped, which clears C.

    Returns:
        the sequence
    """
    a:ASTRegister = ASTRegister("a")
    ret:list[ASTNode] = [_instruction("sta", _direct(SCRATCH))]
    ret += [_instruction("lsr", a)] * 4
    ret += [
        _instruction("sta", _direct(SCRATCH_TWO)),
        _instruction("lda", _direct(SCRATCH)),
    ]
    ret += [_instruction("asl", a)] * 4
    ret += [
        _instruction("ora", _direct(SCRATCH_TWO)),
        _instruction("clc"),
    ]

    return ret


def _on_byte(
    target:ASTNode,
    operations:list[ASTNode],
    live:frozenset[str],
    keeps_flags:bool,
) -> list[ASTNode]|None:
    """
    Do something to A, or to a register or the byte hl points to by way of
    A, which is parked in X meanwhile.

    Args:
        target: the SM83's operand: a, a register or (hl)
        operations: what is done to A, which sets the flags it sets
        live: what may be read after it
        keeps_flags: whether Z and C as the operations leave them are what
                     is wanted, rather than what they were

    Returns:
        what it becomes, or None where no rule takes it
    """
    ret:list[ASTNode]|None = None
    name:str|None = _name_of(target)
    place:ASTOperand|None = None

    if (name == "a"):
        ret = list(operations)
    elif ((name is not None) and (name in OFFSETS)):
        place = _direct(OFFSETS[name])
    elif (_kind_of(target) == "at_hl"):
        place = _indirect(PAIR_OFFSETS["hl"])

    if (place is not None):
        ret = [
            _instruction("tax"),
            _instruction("lda", place),
            *operations,
            _instruction("sta", place),
        ]

        # txa sets Z, so what the operations set is put back after it.
        if ((keeps_flags) and ("f.z" in live)):
            ret += [_instruction("php"), _instruction("txa")]
            ret.append(_instruction("plp"))
        else:
            ret.append(_instruction("txa"))

    return ret


def _shift(
    run:Sequence[ASTInstruction],
    live:frozenset[str],
) -> list[ASTNode]|None:
    """
    Translate a shift, rotate or swap of a register or (hl).

    Args:
        run: the instructions, of which the first is it
        live: what may be read after it

    Returns:
        what it becomes, or None where no rule takes it
    """
    node:ASTInstruction = run[0]
    ret:list[ASTNode]|None = _on_byte(
        node.operands[0],
        _shift_ops(node.mnemonic),
        live,
        True,
    )

    return ret


def _rotate_a(
    run:Sequence[ASTInstruction],
    live:frozenset[str],
) -> list[ASTNode]:
    """
    Translate rlca, rrca, rla and rra, which are rotates of a that leave Z
    clear.

    Args:
        run: the instructions, of which the first is it
        live: what may be read after it

    Returns:
        what it becomes
    """
    ret:list[ASTNode] = _shift_ops(ROTATES[run[0].mnemonic])

    if ("f.z" in live):
        # Loading a one into X is what clears Z without touching C or A.
        ret.append(_instruction("ldx", _immediate(1)))

    return ret


def _bit_mask(run:Sequence[ASTInstruction]) -> int|None:
    """
    Read the mask of the bit that bit, res or set names.

    Args:
        run: the instructions, of which the first is it

    Returns:
        the mask, or None where the bit is not a number
    """
    ret:int|None = None
    number:ASTNode = run[0].operands[0]

    if (isinstance(number, ASTNumber)):
        ret = 1 << number.value

    return ret


def _bits(
    run:Sequence[ASTInstruction],
    live:frozenset[str],
) -> list[ASTNode]|None:
    """
    Translate bit, res and set.

    Args:
        run: the instructions, of which the first is it
        live: what may be read after it

    Returns:
        what it becomes, or None where no rule takes it
    """
    node:ASTInstruction = run[0]
    mask:int|None = _bit_mask(run)
    target:ASTNode = node.operands[1]
    ret:list[ASTNode]|None = None

    if (mask is not None):
        if (node.mnemonic == "bit"):
            ret = _tested(target, mask, live)
        elif (node.mnemonic == "res"):
            ret = _changed(target, "and", 0xFF ^ mask, live)
        else:
            ret = _changed(target, "ora", mask, live)

    return ret


def _tested(
    target:ASTNode,
    mask:int,
    live:frozenset[str],
) -> list[ASTNode]|None:
    """
    Translate bit: Z is set where the bit is clear, and nothing else
    changes.

    Args:
        target: the SM83's operand
        mask: the bit
        live: what may be read after it

    Returns:
        what it becomes, nothing where Z is not read, or None where no
        rule takes it
    """
    ret:list[ASTNode]|None = []
    name:str|None = _name_of(target)
    place:ASTOperand|None = None

    if ("f.z" in live):
        if (name == "a"):
            ret = [
                _instruction("tax"),
                _instruction("and", _immediate(mask)),
            ]
        elif ((name is not None) and (name in OFFSETS)):
            place = _direct(OFFSETS[name])
        elif (_kind_of(target) == "at_hl"):
            place = _indirect(PAIR_OFFSETS["hl"])
        else:
            ret = None

        if (place is not None):
            ret = [
                _instruction("tax"),
                _instruction("lda", place),
                _instruction("and", _immediate(mask)),
            ]

        if (ret is not None):
            ret += [
                _instruction("php"),
                _instruction("txa"),
                _instruction("plp"),
            ]

    return ret


def _changed(
    target:ASTNode,
    mnemonic:str,
    mask:int,
    live:frozenset[str],
) -> list[ASTNode]|None:
    """
    Translate res and set, which change a bit and no flag.

    Args:
        target: the SM83's operand
        mnemonic: and to clear the bit, ora to set it
        mask: what is anded or ored
        live: what may be read after it

    Returns:
        what it becomes, or None where no rule takes it
    """
    ret:list[ASTNode]|None = None
    name:str|None = _name_of(target)
    place:ASTOperand|None = None

    if (name == "a"):
        ret = _preserving(
            [_instruction(mnemonic, _immediate(mask))],
            live,
            True,
        )
    elif ((name is not None) and (name in OFFSETS)):
        place = _direct(OFFSETS[name])
    elif (_kind_of(target) == "at_hl"):
        place = _indirect(PAIR_OFFSETS["hl"])

    if (place is not None):
        # A is parked in Y while it holds the byte.
        ret = _preserving([
            _instruction("tay"),
            _instruction("lda", place),
            _instruction(mnemonic, _immediate(mask)),
            _instruction("sta", place),
            _instruction("tya"),
        ], live, True)

    return ret


def _stacked(
    run:Sequence[ASTInstruction],
    live:frozenset[str],
) -> list[ASTNode]|None:
    """
    Translate push and pop of bc, de and hl on the 65816's own stack: what
    is pushed is read only by the pop that matches it.

    Args:
        run: the instructions, of which the first is it
        live: what may be read after it

    Returns:
        what it becomes, or None where no rule takes it

    Raises:
        ValueError: for af, whose n and h are not kept
    """
    node:ASTInstruction = run[0]
    name:str|None = _name_of(node.operands[0])
    ret:list[ASTNode]|None = None

    if (name == "af"):
        raise ValueError(
            f"{node.mnemonic} af has the flags n and h, which are not kept"
        )

    if ((name is not None) and (name in PAIR_OFFSETS)):
        low:int = PAIR_OFFSETS[name]

        if (node.mnemonic == "push"):
            ret = [_instruction("pei", _indirect(low))]
        else:
            ret = [
                _instruction("plx"),
                _instruction("stx", _direct(low)),
                _instruction("plx"),
                _instruction("stx", _direct(low + 1)),
            ]

            if ("f.z" in live):
                ret = _around_pulls(ret)

    return ret


def _add_hl(
    run:Sequence[ASTInstruction],
    live:frozenset[str],
) -> list[ASTNode]|None:
    """
    Translate add hl with bc, de or hl: C is the carry out of the top, Z is
    what it was.

    Args:
        run: the instructions, of which the first is it
        live: what may be read after it

    Returns:
        what it becomes, or None where no rule takes it
    """
    node:ASTInstruction = run[0]
    source:str|None = _name_of(node.operands[1])
    ret:list[ASTNode]|None = None

    if ((source is not None) and (source in PAIR_OFFSETS)):
        low:int = PAIR_OFFSETS[source]
        high:int = PAIR_OFFSETS["hl"]
        ret = [
            _instruction("sta", _direct(SCRATCH_THREE)),
            _instruction("clc"),
            _instruction("lda", _direct(high)),
            _instruction("adc", _direct(low)),
            _instruction("sta", _direct(high)),
            _instruction("lda", _direct(high + 1)),
            _instruction("adc", _direct(low + 1)),
            _instruction("sta", _direct(high + 1)),
        ]

        if ("f.z" in live):
            ret = [_instruction("php"), *ret, *_with_old_z()]
        else:
            ret.append(_instruction("lda", _direct(SCRATCH_THREE)))

    return ret


def _with_old_z() -> list[ASTNode]:
    """
    Make the flags the carry just set and the Z that was pushed before.
    A comes back last, since loading it would spoil Z.

    Returns:
        the sequence, which pulls what add hl pushed
    """
    ret:list[ASTNode] = [
        _instruction("php"),
        _instruction("pla"),
        _instruction("and", _immediate(0x01)),
        _instruction("sta", _direct(SCRATCH)),
        _instruction("pla"),
        _instruction("and", _immediate(0xFE)),
        _instruction("ora", _direct(SCRATCH)),
        _instruction("pha"),
        _instruction("lda", _direct(SCRATCH_THREE)),
        _instruction("plp"),
    ]

    return ret


def _flags(
    run:Sequence[ASTInstruction],
    live:frozenset[str],
) -> list[ASTNode]|None:
    """
    Translate cpl, scf and ccf.

    Args:
        run: the instructions, of which the first is it
        live: what may be read after it

    Returns:
        what it becomes
    """
    mnemonic:str = run[0].mnemonic
    ret:list[ASTNode]

    if (mnemonic == "cpl"):
        ret = _preserving([_instruction("eor", _immediate(0xFF))], live, True)
    elif (mnemonic == "scf"):
        ret = [_instruction("sec")]
    else:
        ret = _flip(_label_of(run[0]))

    return ret


def _around_pulls(pulls:list[ASTNode]) -> list[ASTNode]:
    """
    Keep the flags across pulls from the stack, which spoil Z. They cannot
    be pushed first, as they would be what the pulls take, so they are
    held in a scratch byte, and A in another, and put back at the end.

    Args:
        pulls: the pulls

    Returns:
        the sequence
    """
    ret:list[ASTNode] = [
        _instruction("sta", _direct(SCRATCH_THREE)),
        _instruction("php"),
        _instruction("pla"),
        _instruction("sta", _direct(SCRATCH_TWO)),
        *pulls,
        _instruction("lda", _direct(SCRATCH_TWO)),
        _instruction("pha"),
        _instruction("lda", _direct(SCRATCH_THREE)),
        _instruction("plp"),
    ]

    return ret
