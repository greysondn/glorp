"""
The MIPS I instructions that are registered.

They are built on demand (docs/why/back-ends.md, "Why is an instruction added
only when it is needed?"): these are what compiled PlayStation code was found
to use. The codes are the MIPS IV Instruction Set manual's (revision 3.2, the
MIPS I entries), and psx-spx's for the GTE. To add one, add its row or its
definition here, and its known word to the tests.
"""

import functools

from glorp.isa.mips_i.asm.definition import (
    Definition,
    Field,
    Flow,
    HI,
    LINK,
    LO,
    Syntax,
    Trait,
)
from glorp.isa.mips_i.asm.operand import (
    BranchOperand,
    CodeOperand,
    CofunOperand,
    CoOperand,
    CoprocessorCode,
    FunctOperand,
    ImmOperand,
    OpCode,
    OpOperand,
    RdCodeOperand,
    RdOperand,
    RegimmCode,
    RsCodeOperand,
    RsOperand,
    RtCodeOperand,
    RtOperand,
    ShamtOperand,
    SignedImmOperand,
    SpecialCode,
    TargetOperand,
)
from glorp.isa.mips_i.context.register import (
    CONTROL_SET,
    DATA_SET,
    file_of,
)
from glorp.isa.mips_i.registry import Registry

SYSTEM_CONTROL:int = 0
"""
The coprocessor that is the system's control.
"""

GTE:int = 2
"""
The coprocessor that is the PlayStation's geometry engine.
"""

MEMORY:Syntax = ("offset", ("imm", "rs"))
"""
How a place in memory is written: offset(imm, rs).
"""

THREE_REGISTERS:list[tuple[SpecialCode, str]] = [
    (SpecialCode.ADD, "add, trapping on overflow"),
    (SpecialCode.ADDU, "add"),
    (SpecialCode.SUB, "subtract, trapping on overflow"),
    (SpecialCode.SUBU, "subtract"),
    (SpecialCode.AND, "bitwise and"),
    (SpecialCode.OR, "bitwise or"),
    (SpecialCode.XOR, "bitwise exclusive or"),
    (SpecialCode.NOR, "bitwise not or"),
    (SpecialCode.SLT, "set if less than, signed"),
    (SpecialCode.SLTU, "set if less than, unsigned"),
]
"""
Written rd, rs, rt.
"""

SHIFTS:list[tuple[SpecialCode, str]] = [
    (SpecialCode.SLL, "shift left"),
    (SpecialCode.SRL, "shift right, filling with zero"),
    (SpecialCode.SRA, "shift right, filling with the sign"),
]
"""
Written rd, rt, shamt.
"""

SHIFTS_BY_REGISTER:list[tuple[SpecialCode, str]] = [
    (SpecialCode.SLLV, "shift left by a register"),
    (SpecialCode.SRLV, "shift right by a register, filling with zero"),
    (SpecialCode.SRAV, "shift right by a register, filling with the sign"),
]
"""
Written rd, rt, rs.
"""

FROM_HI_LO:list[tuple[SpecialCode, str, str]] = [
    (SpecialCode.MFHI, HI, "move from HI"),
    (SpecialCode.MFLO, LO, "move from LO"),
]
"""
Written rd.
"""

TO_HI_LO:list[tuple[SpecialCode, str, str]] = [
    (SpecialCode.MTHI, HI, "move to HI"),
    (SpecialCode.MTLO, LO, "move to LO"),
]
"""
Written rs.
"""

MULTIPLY_DIVIDE:list[tuple[SpecialCode, str]] = [
    (SpecialCode.MULT, "multiply into HI and LO, signed"),
    (SpecialCode.MULTU, "multiply into HI and LO, unsigned"),
    (SpecialCode.DIV, "divide into LO, remainder in HI, signed"),
    (SpecialCode.DIVU, "divide into LO, remainder in HI, unsigned"),
]
"""
Written rs, rt.
"""

TRAPS:list[tuple[SpecialCode, str]] = [
    (SpecialCode.SYSCALL, "raise a system call exception"),
    (SpecialCode.BREAK, "raise a breakpoint exception"),
]
"""
Written code, all 20 bits of it.
"""

BRANCHES_ON_TWO:list[tuple[OpCode, str]] = [
    (OpCode.BEQ, "branch if equal"),
    (OpCode.BNE, "branch if not equal"),
]
"""
Written rs, rt, target.
"""

BRANCHES_ON_ONE:list[tuple[OpCode, str]] = [
    (OpCode.BLEZ, "branch if zero or less"),
    (OpCode.BGTZ, "branch if above zero"),
]
"""
Written rs, target.
"""

BRANCHES_IN_REGIMM:list[tuple[RegimmCode, str]] = [
    (RegimmCode.BLTZ, "branch if below zero"),
    (RegimmCode.BGEZ, "branch if zero or more"),
]
"""
Written rs, target.
"""

SIGNED_IMMEDIATES:list[tuple[OpCode, str]] = [
    (OpCode.ADDI, "add a constant, trapping on overflow"),
    (OpCode.ADDIU, "add a constant"),
    (OpCode.SLTI, "set if less than a constant, signed"),
    (OpCode.SLTIU, "set if less than a constant, unsigned"),
]
"""
Written rt, rs, imm. The constant is sign extended, even for sltiu.
"""

UNSIGNED_IMMEDIATES:list[tuple[OpCode, str]] = [
    (OpCode.ANDI, "bitwise and with a constant"),
    (OpCode.ORI, "bitwise or with a constant"),
    (OpCode.XORI, "bitwise exclusive or with a constant"),
]
"""
Written rt, rs, imm. The constant is zero extended.
"""

LOADS:list[tuple[OpCode, str]] = [
    (OpCode.LB, "load a byte, signed"),
    (OpCode.LBU, "load a byte, unsigned"),
    (OpCode.LH, "load a halfword, signed"),
    (OpCode.LHU, "load a halfword, unsigned"),
    (OpCode.LW, "load a word"),
]
"""
Written rt, offset(imm, rs). The result is an instruction late.
"""

MERGING_LOADS:list[tuple[OpCode, str]] = [
    (OpCode.LWL, "load the high part of an unaligned word"),
    (OpCode.LWR, "load the low part of an unaligned word"),
]
"""
Written as the loads are. They merge into what rt holds.
"""

STORES:list[tuple[OpCode, str]] = [
    (OpCode.SB, "store a byte"),
    (OpCode.SH, "store a halfword"),
    (OpCode.SW, "store a word"),
    (OpCode.SWL, "store the high part of an unaligned word"),
    (OpCode.SWR, "store the low part of an unaligned word"),
]
"""
Written rt, offset(imm, rs).
"""

SYSTEM_MOVES:list[tuple[CoprocessorCode, str]] = [
    (CoprocessorCode.MF, "move from system control"),
    (CoprocessorCode.MT, "move to system control"),
]
"""
Written rt, then the system control register.
"""

GTE_MOVES:list[tuple[CoprocessorCode, str, str]] = [
    (CoprocessorCode.MF, DATA_SET, "move from a GTE data register"),
    (CoprocessorCode.CF, CONTROL_SET, "move from a GTE control register"),
    (CoprocessorCode.MT, DATA_SET, "move to a GTE data register"),
    (CoprocessorCode.CT, CONTROL_SET, "move to a GTE control register"),
]
"""
Written rt, then the engine's register.
"""

def make_registry() -> Registry:
    """
    Make a registry of all that is registered.

    Returns:
        the registry, which is the caller's to add to
    """
    ret:Registry = Registry()

    # Nothing registers itself, so each group is added by name.
    _add_arithmetic(ret)
    _add_hi_lo(ret)
    _add_traps(ret)
    _add_jumps(ret)
    _add_branches(ret)
    _add_immediates(ret)
    _add_memory(ret)
    _add_system_control(ret)
    _add_gte(ret)

    return ret

def _special(
    code:SpecialCode,
    rs:Field=RsCodeOperand,
    rt:Field=RtCodeOperand,
    rd:Field=RdCodeOperand,
    shamt:Field=ShamtOperand,
) -> tuple[Field, ...]:
    """
    List the fields of a word in the SPECIAL group.

    Args:
        code: its function code
        rs: the rs field, which is ignored unless given
        rt: the rt field, which is ignored unless given
        rd: the rd field, which is ignored unless given
        shamt: the shamt field

    Returns:
        the fields, from the top
    """
    ret:tuple[Field, ...] = (
        OpOperand(OpCode.SPECIAL),
        rs,
        rt,
        rd,
        shamt,
        FunctOperand(code),
    )

    return ret

def _add_arithmetic(registry:Registry) -> None:
    """
    Add what works on registers and leaves the result in one.

    Args:
        registry: where to add them
    """
    for code, doc in THREE_REGISTERS:
        registry.add(Definition(
            code.name.lower(),
            doc,
            _special(code, rs=RsOperand, rt=RtOperand, rd=RdOperand),
            syntax=("rd", "rs", "rt"),
            reads=("rs", "rt"),
            writes=("rd",),
        ))

    for code, doc in SHIFTS:
        registry.add(Definition(
            code.name.lower(),
            doc,
            _special(code, rt=RtOperand, rd=RdOperand),
            syntax=("rd", "rt", "shamt"),
            reads=("rt",),
            writes=("rd",),
        ))

    for code, doc in SHIFTS_BY_REGISTER:
        registry.add(Definition(
            code.name.lower(),
            doc,
            _special(code, rs=RsOperand, rt=RtOperand, rd=RdOperand),
            syntax=("rd", "rt", "rs"),
            reads=("rs", "rt"),
            writes=("rd",),
        ))

def _add_hi_lo(registry:Registry) -> None:
    """
    Add what works on HI and LO.

    Args:
        registry: where to add them
    """
    for code, half, doc in FROM_HI_LO:
        registry.add(Definition(
            code.name.lower(),
            doc,
            _special(code, rd=RdOperand),
            syntax=("rd",),
            reads=(half,),
            writes=("rd",),
        ))

    for code, half, doc in TO_HI_LO:
        registry.add(Definition(
            code.name.lower(),
            doc,
            _special(code, rs=RsOperand),
            syntax=("rs",),
            reads=("rs",),
            writes=(half,),
        ))

    for code, doc in MULTIPLY_DIVIDE:
        registry.add(Definition(
            code.name.lower(),
            doc,
            _special(code, rs=RsOperand, rt=RtOperand),
            syntax=("rs", "rt"),
            reads=("rs", "rt"),
            writes=(HI, LO),
            traits=Trait.MULTIPLIES,
        ))

def _add_traps(registry:Registry) -> None:
    """
    Add what raises an exception.

    Args:
        registry: where to add them
    """
    # The code is one field here, where others have four.
    for code, doc in TRAPS:
        registry.add(Definition(
            code.name.lower(),
            doc,
            (OpOperand(OpCode.SPECIAL), CodeOperand, FunctOperand(code)),
            syntax=("code",),
        ))

def _add_jumps(registry:Registry) -> None:
    """
    Add the jumps and calls.

    Args:
        registry: where to add them
    """
    registry.add(Definition(
        "j",
        "jump",
        (OpOperand(OpCode.J), TargetOperand),
        syntax=("target",),
        flow=Flow.JUMP,
    ))
    registry.add(Definition(
        "jal",
        "call",
        (OpOperand(OpCode.JAL), TargetOperand),
        syntax=("target",),
        writes=(LINK,),
        flow=Flow.CALL,
    ))

    # These two go where a register says.
    registry.add(Definition(
        "jr",
        "jump to the address in a register",
        _special(SpecialCode.JR, rs=RsOperand),
        syntax=("rs",),
        reads=("rs",),
        flow=Flow.JUMP,
    ))
    registry.add(Definition(
        "jalr",
        "call the address in a register, linking into rd",
        _special(SpecialCode.JALR, rs=RsOperand, rd=RdOperand),
        syntax=("rd", "rs"),
        reads=("rs",),
        writes=("rd",),
        flow=Flow.CALL,
    ))

def _add_branches(registry:Registry) -> None:
    """
    Add the branches.

    Args:
        registry: where to add them
    """
    for code, doc in BRANCHES_ON_TWO:
        registry.add(Definition(
            code.name.lower(),
            doc,
            (OpOperand(code), RsOperand, RtOperand, BranchOperand),
            syntax=("rs", "rt", "imm"),
            reads=("rs", "rt"),
            flow=Flow.BRANCH,
        ))

    for code, doc in BRANCHES_ON_ONE:
        registry.add(Definition(
            code.name.lower(),
            doc,
            (OpOperand(code), RsOperand, RtCodeOperand, BranchOperand),
            syntax=("rs", "imm"),
            reads=("rs",),
            flow=Flow.BRANCH,
        ))

    # In REGIMM the rt field says which branch it is.
    for code, doc in BRANCHES_IN_REGIMM:
        registry.add(Definition(
            code.name.lower(),
            doc,
            (
                OpOperand(OpCode.REGIMM),
                RsOperand,
                RtCodeOperand(code),
                BranchOperand,
            ),
            syntax=("rs", "imm"),
            reads=("rs",),
            flow=Flow.BRANCH,
        ))

def _add_immediates(registry:Registry) -> None:
    """
    Add what works on a constant.

    Args:
        registry: where to add them
    """
    for code, doc in SIGNED_IMMEDIATES:
        registry.add(Definition(
            code.name.lower(),
            doc,
            (OpOperand(code), RsOperand, RtOperand, SignedImmOperand),
            syntax=("rt", "rs", "imm"),
            reads=("rs",),
            writes=("rt",),
        ))

    for code, doc in UNSIGNED_IMMEDIATES:
        registry.add(Definition(
            code.name.lower(),
            doc,
            (OpOperand(code), RsOperand, RtOperand, ImmOperand),
            syntax=("rt", "rs", "imm"),
            reads=("rs",),
            writes=("rt",),
        ))

    registry.add(Definition(
        "lui",
        "put a constant in the high half",
        (OpOperand(OpCode.LUI), RsCodeOperand, RtOperand, ImmOperand),
        syntax=("rt", "imm"),
        writes=("rt",),
    ))

def _add_memory(registry:Registry) -> None:
    """
    Add the loads and stores.

    Args:
        registry: where to add them
    """
    for code, doc in LOADS:
        registry.add(Definition(
            code.name.lower(),
            doc,
            (OpOperand(code), RsOperand, RtOperand, SignedImmOperand),
            syntax=("rt", MEMORY),
            reads=("rs",),
            writes=("rt",),
            traits=Trait.DELAYED,
        ))

    for code, doc in MERGING_LOADS:
        registry.add(Definition(
            code.name.lower(),
            doc,
            (OpOperand(code), RsOperand, RtOperand, SignedImmOperand),
            syntax=("rt", MEMORY),
            reads=("rs", "rt"),
            writes=("rt",),
            traits=(Trait.DELAYED | Trait.MERGES),
        ))

    for code, doc in STORES:
        registry.add(Definition(
            code.name.lower(),
            doc,
            (OpOperand(code), RsOperand, RtOperand, SignedImmOperand),
            syntax=("rt", MEMORY),
            reads=("rs", "rt"),
        ))

def _move(
    coprocessor:int,
    code:CoprocessorCode,
    set_:str,
    doc:str,
) -> Definition:
    """
    Define a move between a general register and a coprocessor's.

    Args:
        coprocessor: the coprocessor's number
        code: which move
        set_: which of the coprocessor's sets
        doc: what it does

    Returns:
        the definition
    """
    reads:tuple[str, ...] = ("rt",)
    writes:tuple[str, ...] = ("rd",)
    traits:Trait = Trait.NONE

    # A move out of a coprocessor is as late as a load.
    if (code in (CoprocessorCode.MF, CoprocessorCode.CF)):
        reads = ("rd",)
        writes = ("rt",)
        traits = Trait.DELAYED

    # The rd field chooses from that coprocessor's set.
    fields:tuple[Field, ...] = (
        OpOperand(OpCode[f"COP{coprocessor}"]),
        RsCodeOperand(code),
        RtOperand,
        functools.partial(RdOperand, file=file_of(coprocessor, set_)),
        ShamtOperand,
        FunctOperand,
    )

    ret:Definition = Definition(
        f"{code.name.lower()}c{coprocessor}",
        doc,
        fields,
        syntax=("rt", "rd"),
        reads=reads,
        writes=writes,
        traits=traits,
    )

    return ret

def _add_system_control(registry:Registry) -> None:
    """
    Add what reaches coprocessor 0.

    Args:
        registry: where to add them
    """
    for code, doc in SYSTEM_MOVES:
        registry.add(_move(SYSTEM_CONTROL, code, DATA_SET, doc))

def _add_gte(registry:Registry) -> None:
    """
    Add what reaches the geometry engine.

    Args:
        registry: where to add them
    """
    for code, set_, doc in GTE_MOVES:
        registry.add(_move(GTE, code, set_, doc))

    registry.add(Definition(
        f"cop{GTE}",
        "a geometry engine command, all 25 bits of it",
        (OpOperand(OpCode.COP2), CoOperand(1), CofunOperand),
        syntax=("cofun",),
        traits=Trait.COMMAND,
    ))

    # In these two the rt field is one of the engine's data registers.
    data_register:Field = functools.partial(
        RtOperand,
        file=file_of(GTE, DATA_SET),
    )

    registry.add(Definition(
        "lwc2",
        "load a word into a GTE data register",
        (OpOperand(OpCode.LWC2), RsOperand, data_register, SignedImmOperand),
        syntax=("rt", MEMORY),
        reads=("rs",),
        writes=("rt",),
    ))
    registry.add(Definition(
        "swc2",
        "store a GTE data register",
        (OpOperand(OpCode.SWC2), RsOperand, data_register, SignedImmOperand),
        syntax=("rt", MEMORY),
        reads=("rs", "rt"),
    ))
