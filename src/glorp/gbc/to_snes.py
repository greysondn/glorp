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

Memory is reached by way of `glorp.gbc.access`, which says what each class
of address becomes and the routines a program supplies for the ones that
are not plain memory; the data bank register is 0x7E and a byte of memory
that A has to park is parked in Y, which those routines leave alone.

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

import functools
from collections.abc import (
    Mapping,
    Sequence,
)

from glorp.address import Address
from glorp.gbc import (
    access,
    dispatch,
    emit,
)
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

MEMORY_KINDS:frozenset[str] = frozenset((
    *POINTERS,
    "absolute",
    "high_page",
    "at_c",
))
"""
The operands that are memory, reached by way of `glorp.gbc.access`.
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
        ret = [emit.instruction("php"), *nodes, *emit.pull_flags()]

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
        emit.branch("bcc", f"{base}_set"),
        emit.instruction("clc"),
        emit.branch("bra", f"{base}_end"),
        ASTLabel(f"{base}_set"),
        emit.instruction("sec"),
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
            emit.instruction("inc", emit.direct(low)),
            emit.branch("bne", skip),
            emit.instruction("inc", emit.direct(low + 1)),
            ASTLabel(skip),
        ]
    else:
        ret = [
            emit.instruction("ldx", emit.direct(low)),
            emit.branch("bne", skip),
            emit.instruction("dec", emit.direct(low + 1)),
            ASTLabel(skip),
            emit.instruction("dec", emit.direct(low)),
        ]

    return ret


def _source_of(operand:ASTNode) -> ASTOperand|None:
    """
    Say how a byte that is read is reached on the 65816 by an instruction
    that takes a memory operand: a register's byte or an immediate.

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
        ret = emit.direct(OFFSETS[name])
    elif ((kind == "imm") and (_number_in(operand) is not None)):
        ret = emit.immediate(_number_in(operand) or 0)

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


def _flags_live(live:frozenset[str]) -> bool:
    """
    Say whether the flags a translation could spoil are read later.

    Args:
        live: what may be read after an instruction

    Returns:
        True when Z or C is
    """
    ret:bool = (("f.z" in live) or ("f.c" in live))

    return ret


def _read(operand:ASTNode, tag:str, keep:bool) -> list[ASTNode]|None:
    """
    Read a memory operand's byte into A.

    Args:
        operand: the SM83's operand, which is memory
        tag: the start of the names for the labels it needs
        keep: whether to keep the flags

    Returns:
        the sequence, which spoils X, or None where the address is not a
        number
    """
    kind:str|None = _kind_of(operand)
    number:int|None = _number_in(operand)
    ret:list[ASTNode]|None = None

    if ((kind is not None) and (kind in POINTERS)):
        pair:str = POINTERS[kind]
        ret = access.read_pointer(pair, PAIR_OFFSETS[pair], tag, keep)
    elif (kind == "at_c"):
        ret = access.read_c(tag, keep)
    elif ((kind in ("absolute", "high_page")) and (number is not None)):
        ret = access.read_exact(number, keep)

    return ret


def _write(operand:ASTNode, tag:str, keep:bool) -> list[ASTNode]|None:
    """
    Write A to a memory operand.

    Args:
        operand: the SM83's operand, which is memory
        tag: the start of the names for the labels it needs
        keep: whether to keep the flags

    Returns:
        the sequence, which spoils X, or None where the address is not a
        number
    """
    kind:str|None = _kind_of(operand)
    number:int|None = _number_in(operand)
    ret:list[ASTNode]|None = None

    if ((kind is not None) and (kind in POINTERS)):
        pair:str = POINTERS[kind]
        ret = access.write_pointer(pair, PAIR_OFFSETS[pair], tag, keep)
    elif (kind == "at_c"):
        ret = access.write_c(tag, keep)
    elif ((kind in ("absolute", "high_page")) and (number is not None)):
        ret = access.write_exact(number, keep)

    return ret


def _load(
    run:Sequence[ASTInstruction],
    live:frozenset[str],
) -> list[ASTNode]|None:
    """
    Translate a load of a byte, from or to a register, an immediate or
    memory.

    Args:
        run: the instructions, of which the first is the load
        live: what may be read after it

    Returns:
        what it becomes, or None where no rule takes it
    """
    target, source = run[0].operands
    ret:list[ASTNode]|None = None
    base:str = _label_of(run[0])

    if (_kind_of(target) in MEMORY_KINDS):
        ret = _store_byte(target, source, live, base)
    elif (_kind_of(source) in MEMORY_KINDS):
        ret = _fetch_byte(target, source, live, base)
    elif (_name_of(target) == "a"):
        ret = _load_a(source, _source_of(source), live)
    elif (_name_of(target) in OFFSETS):
        ret = _load_register(
            OFFSETS[_name_of(target) or ""],
            source,
            _source_of(source),
            live,
        )

    return ret


def _load_a(
    source:ASTNode,
    held:ASTOperand|None,
    live:frozenset[str],
) -> list[ASTNode]|None:
    """
    Translate a load into a from a register or an immediate.

    Args:
        source: the SM83's source operand
        held: how the 65816 reaches it, or None
        live: what may be read after it

    Returns:
        what it becomes, or None where no rule takes it
    """
    ret:list[ASTNode]|None = None

    if (_name_of(source) == "a"):
        ret = []
    elif (held is not None):
        ret = _preserving([emit.instruction("lda", held)], live, True)

    return ret


def _load_register(
    offset:int,
    source:ASTNode,
    held:ASTOperand|None,
    live:frozenset[str],
) -> list[ASTNode]|None:
    """
    Translate a load into one of b, c, d, e, h or l from a register or an
    immediate.

    Args:
        offset: where the register is in the direct page
        source: the SM83's source operand
        held: how the 65816 reaches it, or None
        live: what may be read after it

    Returns:
        what it becomes, or None where no rule takes it
    """
    ret:list[ASTNode]|None = None

    if (_name_of(source) == "a"):
        ret = [emit.instruction("sta", emit.direct(offset))]
    elif ((_kind_of(source) == "imm") and (_number_in(source) == 0)):
        ret = [emit.instruction("stz", emit.direct(offset))]
    elif (held is not None):
        ret = _preserving([
            emit.instruction("ldx", held),
            emit.instruction("stx", emit.direct(offset)),
        ], live, True)

    return ret


def _fetch_byte(
    target:ASTNode,
    source:ASTNode,
    live:frozenset[str],
    base:str,
) -> list[ASTNode]|None:
    """
    Translate a load of a byte from memory into a or another register.

    Args:
        target: the SM83's target, which is a register
        source: its memory operand
        live: what may be read after it
        base: the start of the names for the labels it needs

    Returns:
        what it becomes, or None where no rule takes it
    """
    name:str|None = _name_of(target)
    read:list[ASTNode]|None = _read(source, base, False)
    ret:list[ASTNode]|None = None

    if (read is not None):
        nodes:list[ASTNode] = []

        if (name == "a"):
            nodes = [*read]
        elif ((name is not None) and (name in OFFSETS)):
            # A is parked in Y, which the routines leave alone.
            nodes = [
                emit.instruction("tay"),
                *read,
                emit.instruction("sta", emit.direct(OFFSETS[name])),
                emit.instruction("tya"),
            ]

        if (len(nodes) > 0):
            ret = access.kept(
                [*nodes, *_after_pointer(source, base)],
                _flags_live(live),
            )

    return ret


def _store_byte(
    target:ASTNode,
    source:ASTNode,
    live:frozenset[str],
    base:str,
) -> list[ASTNode]|None:
    """
    Translate a store of a byte to memory.

    Args:
        target: the SM83's memory operand
        source: what it stores: a, a register or an immediate
        live: what may be read after it
        base: the start of the names for the labels it needs

    Returns:
        what it becomes, or None where no rule takes it
    """
    ret:list[ASTNode]|None = None
    held:ASTOperand|None = _source_of(source)
    write:list[ASTNode]|None = _write(target, base, False)
    nodes:list[ASTNode]|None = None

    if (write is not None):
        if (_name_of(source) == "a"):
            nodes = write
        elif (held is not None):
            # A is parked in Y, which the routines leave alone.
            nodes = [
                emit.instruction("tay"),
                emit.instruction("lda", held),
                *write,
                emit.instruction("tya"),
            ]

    if (nodes is not None):
        nodes += _after_pointer(target, base)
        ret = nodes

        if (len(nodes) > 1):
            ret = access.kept(nodes, _flags_live(live))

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
                nodes.append(emit.instruction("stz", emit.direct(offset)))
            else:
                nodes.append(emit.instruction("ldx", emit.immediate(value)))
                nodes.append(emit.instruction("stx", emit.direct(offset)))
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
        ret = [emit.instruction(mnemonic, ASTRegister("a"))]
    elif ((name is not None) and (name in OFFSETS)):
        ret = [emit.instruction(mnemonic, emit.direct(OFFSETS[name]))]
    elif ((name is not None) and (name in PAIR_OFFSETS)):
        ret = _preserving(_stepped(name, step, _label_of(run[0])), live, True)
    elif (kind == "at_hl"):
        ret = _on_byte(
            operand,
            [emit.instruction(mnemonic, ASTRegister("a"))],
            live,
            _label_of(run[0]),
            False,
        )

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
        nodes.append(emit.instruction("sta", emit.direct(SCRATCH)))
        held = emit.direct(SCRATCH)
    elif (_kind_of(source) in MEMORY_KINDS):
        # The byte is fetched while A waits in a scratch byte, keeping the
        # carry that adc and sbc take in.
        fetched:list[ASTNode]|None = _read(
            source,
            f"{base}_src",
            node.mnemonic in ("adc", "sbc"),
        )

        if (fetched is not None):
            nodes += [
                emit.instruction("sta", emit.direct(SCRATCH)),
                *fetched,
                emit.instruction("sta", emit.direct(SCRATCH_TWO)),
                emit.instruction("lda", emit.direct(SCRATCH)),
            ]
            held = emit.direct(SCRATCH_TWO)

    if (held is not None):
        mnemonic:str = node.mnemonic
        is_borrow:bool = (mnemonic in BORROWS)

        if (mnemonic == "add"):
            nodes.append(emit.instruction("clc"))
        elif (mnemonic == "sub"):
            nodes.append(emit.instruction("sec"))
        elif (mnemonic == "sbc"):
            nodes += _flip(f"{base}_in")

        nodes.append(emit.instruction(ARITHMETIC[mnemonic], held))

        if (mnemonic in LOGIC):
            nodes.append(emit.instruction("clc"))
        elif ((is_borrow) and (not keeps_borrow) and ("f.c" in live)):
            nodes += _flip(f"{base}_out")

        ret = nodes

    return ret


def _native(
    place:ASTNode|None,
    natives:Mapping[str, str]|None,
) -> ASTNode|None:
    """
    Choose the native routine a jump or call to a function is bound to.

    Args:
        place: the name the jump goes to
        natives: each source function that has a native routine, by name,
                 and the routine's name

    Returns:
        the routine's name where it is bound, else the place as it was

    Raises:
        ValueError: when the jump goes into the middle of a bound function,
                    which the routine cannot be entered at
    """
    ret:ASTNode|None = place

    if (
        (natives is not None) and
        (type(place) is ASTReference) and
        (place.name in natives)
    ):
        if (place.addend != 0):
            raise ValueError(
                f"{place.name} is bound to a native routine, so it cannot " +
                f"be jumped into {place.addend} bytes in"
            )

        ret = ASTReference(natives[place.name])

    return ret


def _jump(
    run:Sequence[ASTInstruction],
    borrow:bool=False,
    natives:Mapping[str, str]|None=None,
) -> list[ASTNode]|None:
    """
    Translate a jump, call or return, conditional or not.

    Args:
        run: the instructions, of which the first is it
        borrow: whether the carry is the other way up, as after a
                subtraction or compare that the jump is the only reader of
        natives: the source functions that have a native routine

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
            place = _native(_target_of(operand), natives)

    if (node.mnemonic in JUMPS):
        goes = JUMPS[node.mnemonic]

    if (
        (node.mnemonic in ("ret", "reti")) or
        ((node.mnemonic in JUMPS) and (place is not None))
    ):
        operands:list[ASTNode] = []

        if (place is not None):
            operands = [ASTOperand("absolute", [place])]

        made:list[ASTNode] = [emit.instruction(goes, *operands)]

        if (goes == "jsr"):
            # What is called returns with bytes for registers.
            made.append(emit.eight_bit())

        ret = _conditionally(
            made,
            condition,
            borrow,
            _label_of(node),
        )

    return ret


def _conditionally(
    taken:list[ASTNode],
    condition:str|None,
    borrow:bool,
    base:str,
) -> list[ASTNode]:
    """
    Make an instruction happen only where a condition holds.

    Args:
        taken: the instructions
        condition: nz, z, nc or c, or None for always
        borrow: whether the carry is the other way up
        base: the start of the name for the label it needs

    Returns:
        the opposite branch over it, or it alone
    """
    ret:list[ASTNode] = [*taken]

    if (condition is not None):
        over:str = BRANCH_OVER[condition]

        if ((borrow) and (condition in BRANCH_OVER_BORROW)):
            over = BRANCH_OVER_BORROW[condition]

        ret = [
            emit.branch(over, f"{base}_over"),
            *taken,
            ASTLabel(f"{base}_over"),
        ]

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
    natives:Mapping[str, str]|None=None,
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
        second:list[ASTNode]|None = _jump(run[1:], True, natives)

        if ((first is not None) and (second is not None)):
            ret = (2, first + second)

    return ret


def each_instruction(
    run:Sequence[ASTInstruction],
    facts:Sequence[Facts],
    natives:Mapping[str, str]|None=None,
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
        made = _translated(run, live, natives)

    ret:tuple[int, list[ASTNode]]|None = None

    if (made is not None):
        ret = (1, made)

    return ret


def _translated(
    run:Sequence[ASTInstruction],
    live:frozenset[str],
    natives:Mapping[str, str]|None=None,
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
        ret = [emit.instruction("nop")]
    elif (mnemonic in ("ld", "ldh")):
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
    elif ((mnemonic == "jp") and (_name_of(run[0].operands[0]) == "hl")):
        ret = [emit.instruction(
            "jmp",
            ASTOperand("absolute", [ASTReference(dispatch.JUMP_NAME)]),
        )]
    elif (mnemonic == "rst"):
        ret = _restart(run[0])
    elif (mnemonic in ("jr", "jp", "call", "ret", "reti")):
        ret = _jump(run, False, natives)

    return ret


def rules(natives:Mapping[str, str]|None=None) -> list[Rule]:
    """
    Give the rules, in the order they are tried.

    Args:
        natives: the source functions that are not translated but have a
                 routine of the target's, by name, and the routine's name.
                 A jump or call to one goes to the routine, which is made
                 as translated code is: a in A, the other registers in the
                 direct page where OFFSETS says, Z and C native, bytes for
                 registers on return

    Returns:
        the compare and its jump first, then each instruction alone
    """
    ret:list[Rule] = [
        functools.partial(fused_compare, natives=natives),
        functools.partial(each_instruction, natives=natives),
    ]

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
    held:ASTOperand = emit.direct(SCRATCH)
    ret:list[ASTNode] = []

    if (mnemonic == "sla"):
        ret = [emit.instruction("asl", a)]
    elif (mnemonic == "srl"):
        ret = [emit.instruction("lsr", a)]
    elif (mnemonic == "rl"):
        ret = [emit.instruction("rol", a)]
    elif (mnemonic == "rr"):
        ret = [emit.instruction("ror", a)]
    elif (mnemonic == "rlc"):
        # The shift puts the top bit in C; the rotate takes it back in.
        ret = [
            emit.instruction("sta", held),
            emit.instruction("asl", a),
            emit.instruction("lda", held),
            emit.instruction("rol", a),
        ]
    elif (mnemonic == "rrc"):
        ret = [
            emit.instruction("sta", held),
            emit.instruction("lsr", a),
            emit.instruction("lda", held),
            emit.instruction("ror", a),
        ]
    elif (mnemonic == "sra"):
        # Comparing with 0x80 puts the top bit in C, which the rotate
        # takes in at the top.
        ret = [
            emit.instruction("cmp", emit.immediate(0x80)),
            emit.instruction("ror", a),
        ]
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
    ret:list[ASTNode] = [emit.instruction("sta", emit.direct(SCRATCH))]
    ret += [emit.instruction("lsr", a)] * 4
    ret += [
        emit.instruction("sta", emit.direct(SCRATCH_TWO)),
        emit.instruction("lda", emit.direct(SCRATCH)),
    ]
    ret += [emit.instruction("asl", a)] * 4
    ret += [
        emit.instruction("ora", emit.direct(SCRATCH_TWO)),
        emit.instruction("clc"),
    ]

    return ret


def _on_byte(
    target:ASTNode,
    operations:list[ASTNode],
    live:frozenset[str],
    base:str,
    carry_in:bool,
) -> list[ASTNode]|None:
    """
    Do something to A, or to a register or the byte hl points to by way of
    A, which waits in X for a register and in Y for memory.

    Args:
        target: the SM83's operand: a, a register or (hl)
        operations: what is done to A, which sets the flags it sets
        live: what may be read after it
        base: the start of the names for the labels it needs
        carry_in: whether the operations take in the carry; where the
                  carry is read later it is kept as well, since an
                  operation may leave it as it was

    Returns:
        what it becomes, or None where no rule takes it
    """
    ret:list[ASTNode]|None = None
    name:str|None = _name_of(target)
    place:ASTOperand|None = None
    flags:bool = _flags_live(live)

    if (name == "a"):
        ret = list(operations)
    elif ((name is not None) and (name in OFFSETS)):
        place = emit.direct(OFFSETS[name])
    elif (_kind_of(target) == "at_hl"):
        # The routines leave Y alone, and the flags the operations set are
        # kept across the write.
        ret = [
            emit.instruction("tay"),
            *(_read(target, f"{base}_rd", carry_in or ("f.c" in live)) or []),
            *operations,
            *(_write(target, f"{base}_wr", flags) or []),
        ]
        ret += _restored_a("tya", live)

    if (place is not None):
        ret = [
            emit.instruction("tax"),
            emit.instruction("lda", place),
            *operations,
            emit.instruction("sta", place),
            *_restored_a("txa", live),
        ]

    return ret


def _restored_a(transfer:str, live:frozenset[str]) -> list[ASTNode]:
    """
    Put A back from where it waited, which spoils Z, so that Z is kept
    where it is read.

    Args:
        transfer: txa or tya
        live: what may be read after it

    Returns:
        the sequence
    """
    ret:list[ASTNode] = [emit.instruction(transfer)]

    if ("f.z" in live):
        ret = [emit.instruction("php"), *ret, *emit.pull_flags()]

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
        _label_of(node),
        node.mnemonic in ("rl", "rr"),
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
        ret.append(emit.instruction("ldx", emit.immediate(1)))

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
            ret = _tested(target, mask, live, _label_of(node))
        elif (node.mnemonic == "res"):
            ret = _changed(target, "and", 0xFF ^ mask, live, _label_of(node))
        else:
            ret = _changed(target, "ora", mask, live, _label_of(node))

    return ret


def _tested(
    target:ASTNode,
    mask:int,
    live:frozenset[str],
    base:str,
) -> list[ASTNode]|None:
    """
    Translate bit: Z is set where the bit is clear, and nothing else
    changes.

    Args:
        target: the SM83's operand
        mask: the bit
        live: what may be read after it
        base: the start of the names for the labels it needs

    Returns:
        what it becomes, nothing where Z is not read, or None where no
        rule takes it
    """
    ret:list[ASTNode]|None = []
    name:str|None = _name_of(target)
    held:list[ASTNode]|None = None
    parked:str = "tax"
    back:str = "txa"

    if ("f.z" in live):
        if (name == "a"):
            held = []
        elif ((name is not None) and (name in OFFSETS)):
            held = [emit.instruction("lda", emit.direct(OFFSETS[name]))]
        elif (_kind_of(target) == "at_hl"):
            # The routines leave Y alone.
            parked = "tay"
            back = "tya"
            held = _read(target, f"{base}_rd", "f.c" in live)

        ret = None

        if (held is not None):
            ret = [
                emit.instruction(parked),
                *held,
                emit.instruction("and", emit.immediate(mask)),
                emit.instruction("php"),
                emit.instruction(back),
                *emit.pull_flags(),
            ]

    return ret


def _changed(
    target:ASTNode,
    mnemonic:str,
    mask:int,
    live:frozenset[str],
    base:str,
) -> list[ASTNode]|None:
    """
    Translate res and set, which change a bit and no flag.

    Args:
        target: the SM83's operand
        mnemonic: and to clear the bit, ora to set it
        mask: what is anded or ored
        live: what may be read after it
        base: the start of the names for the labels it needs

    Returns:
        what it becomes, or None where no rule takes it
    """
    ret:list[ASTNode]|None = None
    name:str|None = _name_of(target)
    change:ASTInstruction = emit.instruction(mnemonic, emit.immediate(mask))
    nodes:list[ASTNode]|None = None

    if (name == "a"):
        nodes = [change]
    elif ((name is not None) and (name in OFFSETS)):
        place:ASTOperand = emit.direct(OFFSETS[name])
        nodes = [
            emit.instruction("tay"),
            emit.instruction("lda", place),
            change,
            emit.instruction("sta", place),
            emit.instruction("tya"),
        ]
    elif (_kind_of(target) == "at_hl"):
        # A is parked in Y, which the routines leave alone.
        read:list[ASTNode]|None = _read(target, f"{base}_rd", False)
        write:list[ASTNode]|None = _write(target, f"{base}_wr", False)

        if ((read is not None) and (write is not None)):
            nodes = [
                emit.instruction("tay"),
                *read,
                change,
                *write,
                emit.instruction("tya"),
            ]

    if (nodes is not None):
        ret = access.kept(nodes, _flags_live(live))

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
            ret = [emit.instruction("pei", emit.indirect(low))]
        else:
            ret = [
                emit.instruction("plx"),
                emit.instruction("stx", emit.direct(low)),
                emit.instruction("plx"),
                emit.instruction("stx", emit.direct(low + 1)),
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
            emit.instruction("sta", emit.direct(SCRATCH_THREE)),
            emit.instruction("clc"),
            emit.instruction("lda", emit.direct(high)),
            emit.instruction("adc", emit.direct(low)),
            emit.instruction("sta", emit.direct(high)),
            emit.instruction("lda", emit.direct(high + 1)),
            emit.instruction("adc", emit.direct(low + 1)),
            emit.instruction("sta", emit.direct(high + 1)),
        ]

        if ("f.z" in live):
            ret = [emit.instruction("php"), *ret, *_with_old_z()]
        else:
            ret.append(emit.instruction("lda", emit.direct(SCRATCH_THREE)))

    return ret


def _with_old_z() -> list[ASTNode]:
    """
    Make the flags the carry just set and the Z that was pushed before.
    A comes back last, since loading it would spoil Z.

    Returns:
        the sequence, which pulls what add hl pushed
    """
    ret:list[ASTNode] = [
        emit.instruction("php"),
        emit.instruction("pla"),
        emit.instruction("and", emit.immediate(0x01)),
        emit.instruction("sta", emit.direct(SCRATCH)),
        emit.instruction("pla"),
        emit.instruction("and", emit.immediate(0xFE)),
        emit.instruction("ora", emit.direct(SCRATCH)),
        emit.instruction("pha"),
        emit.instruction("lda", emit.direct(SCRATCH_THREE)),
        *emit.pull_flags(),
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
        ret = _preserving(
            [emit.instruction("eor", emit.immediate(0xFF))],
            live,
            True,
        )
    elif (mnemonic == "scf"):
        ret = [emit.instruction("sec")]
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
        emit.instruction("sta", emit.direct(SCRATCH_THREE)),
        emit.instruction("php"),
        emit.instruction("pla"),
        emit.instruction("sta", emit.direct(SCRATCH_TWO)),
        *pulls,
        emit.instruction("lda", emit.direct(SCRATCH_TWO)),
        emit.instruction("pha"),
        emit.instruction("lda", emit.direct(SCRATCH_THREE)),
        *emit.pull_flags(),
    ]

    return ret


def _restart(node:ASTInstruction) -> list[ASTNode]|None:
    """
    Translate rst: a call to the routine named for where it goes.

    Args:
        node: the instruction

    Returns:
        what it becomes, or None where its vector is not a number
    """
    held:ASTNode = node.operands[0]
    ret:list[ASTNode]|None = None

    if (
        (isinstance(held, ASTOperand)) and
        (len(held.values) > 0) and
        (isinstance(held.values[0], ASTNumber))
    ):
        ret = emit.call(dispatch.rst_name(held.values[0].value * 8))

    return ret
