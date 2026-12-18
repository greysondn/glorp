"""
Tests of the SM83 as code is read (M7c, step 9): every opcode decodes to
what the table says and is found again from what it decodes to, operands
are written as the reader's page says, flow is followed, and what each
instruction is said to read and write is checked against an independent
model of the processor (tests/glorp/sm83_model.py), on many states.
"""

import random
from typing import Any

import pytest

from ... import context
from .. import sm83_model as model

glorp = context.glorp
Address = glorp.address.Address
AddressRange = glorp.address.AddressRange
ast = glorp.lexparse.ast
sm83 = glorp.isa.sm83

START:int = 0x1000
"""
Where code is decoded.
"""

HERE:Any = Address("gb", None, START)
"""
Where code is decoded.
"""

REGISTER_NAMES:tuple[str, ...] = ("a", "b", "c", "d", "e", "h", "l")
"""
The byte registers.
"""


def opcode_bytes(operation:dict[str, Any], filled:int=0x5A) -> bytes:
    """
    Make the bytes of an instruction: its opcode, and operand bytes.

    Args:
        operation: the table's operation
        filled: what the operand bytes are

    Returns:
        the bytes, as long as the instruction
    """
    opcode:int = operation["opcode"]
    first:bytes = b""

    if (opcode > 0xFF):
        first = bytes((opcode >> 8, opcode & 0xFF))
    else:
        first = bytes((opcode,))

    ret:bytes = (first + bytes((filled, filled ^ 0x1F)))[:operation["length"]]

    return ret


def decoded(code:bytes, at:Any=HERE) -> Any:
    """
    Decode some bytes.

    Args:
        code: the bytes
        at: where they are

    Returns:
        the instruction
    """
    reader:Any = sm83.Reader()
    node, length = reader.decode(
        code,
        at,
        reader.initial_state(),
        lambda _: None,
    )

    assert length == len(code)

    return node


def written(code:str) -> str:
    """
    Decode bytes and say them as the text's operands.

    Args:
        code: the bytes, in hex

    Returns:
        the mnemonic and its operands
    """
    node:Any = decoded(bytes.fromhex(code))
    printed:Any = ast.ASTFunctionDef("tried", namespace="main", isa="sm83")
    tree:Any = ast.AST()

    printed.add_node(node)
    tree.add_node(printed)

    ret:str = glorp.lexparse.Printer().print_tree(tree)

    return ret


@pytest.mark.parametrize("operation", sm83.ISA.operations)
def test_every_opcode_decodes_to_itself(operation:dict[str, Any]) -> None:
    """
    An opcode decodes to an instruction of its length and mnemonic, and the
    instruction is that opcode again when it is looked up.

    Args:
        operation: the table's operation
    """
    reader:Any = sm83.Reader()
    state:Any = reader.initial_state()

    for filled in (0x00, 0x80, 0xFF, 0x5A):
        code:bytes = opcode_bytes(operation, filled)
        node, length = reader.decode(code, HERE, state, lambda _: None)

        assert length == operation["length"]
        assert reader.length(node, state) == length
        assert node.mnemonic == operation["mnemonic"]
        assert reader._defined(node)["opcode"] == operation["opcode"]

@pytest.mark.parametrize("operation", sm83.ISA.operations)
def test_every_opcode_prints_and_parses_back(
    operation:dict[str, Any],
) -> None:
    """
    An instruction is printed as text and parsed back to the same text, so
    that an opcode's operands are writable.

    Args:
        operation: the table's operation
    """
    reader:Any = sm83.Reader()
    state:Any = reader.initial_state()
    code:bytes = opcode_bytes(operation)
    node, _ = reader.decode(code, HERE, state, lambda _: None)
    function:Any = ast.ASTFunctionDef("tried", namespace="main", isa="sm83")
    tree:Any = ast.AST()

    function.add_node(node)
    tree.add_node(function)

    text:str = glorp.lexparse.Printer().print_tree(tree)
    again:Any = glorp.lexparse.Parser().parse(
        glorp.lexparse.Lexer().tokenize(text),
        namespace="main",
        main_isa="sm83",
    ).body[0].body[0]

    assert reader._defined(again)["opcode"] == operation["opcode"], text
    assert glorp.lexparse.Printer().print_tree(tree) == text

@pytest.mark.parametrize("opcode", sm83.ILLEGAL_OPCODES)
def test_an_undefined_opcode_is_refused(opcode:int) -> None:
    """
    The eleven opcodes the SM83 leaves undefined are no instruction.

    Args:
        opcode: which
    """
    reader:Any = sm83.Reader()

    with pytest.raises(LookupError, match="no SM83 opcode"):
        reader.decode(bytes((opcode, 0, 0)), HERE, (), lambda _: None)

def test_a_cut_off_instruction_is_refused() -> None:
    """
    An instruction that runs past the bytes there are is an error.
    """
    reader:Any = sm83.Reader()

    with pytest.raises(ValueError, match="cut off"):
        reader.decode(bytes((0xC3, 0x00)), HERE, (), lambda _: None)

    with pytest.raises(ValueError, match="cut off"):
        reader.decode(bytes((0xCB,)), HERE, (), lambda _: None)

    with pytest.raises(ValueError, match="nothing"):
        reader.decode(b"", HERE, (), lambda _: None)

@pytest.mark.parametrize(("code", "text"), [
    ("20fe", "asm.jr(if_nz(), relative(0x1000))"),
    ("18fe", "asm.jr(relative(0x1000))"),
    ("c43412", "asm.call(if_nz(), absolute(0x1234))"),
    ("cd3412", "asm.call(absolute(0x1234))"),
    ("c33412", "asm.jp(absolute(0x1234))"),
    ("da3412", "asm.jp(if_c(), absolute(0x1234))"),
    ("e9", "asm.jp(reg.hl)"),
    ("d8", "asm.ret(if_c())"),
    ("c9", "asm.ret()"),
    ("cf", "asm.rst(vector(1))"),
    ("e040", "asm.ldh(high_page(0xff40), reg.a)"),
    ("f044", "asm.ldh(reg.a, high_page(0xff44))"),
    ("ea3412", "asm.ld(absolute(0x1234), reg.a)"),
    ("fa3412", "asm.ld(reg.a, absolute(0x1234))"),
    ("08ff80", "asm.ld(absolute(0x80ff), reg.sp)"),
    ("3e05", "asm.ld(reg.a, imm8(5))"),
    ("213412", "asm.ld(reg.hl, imm16(0x1234))"),
    ("22", "asm.ld(at_hl_increment(), reg.a)"),
    ("3a", "asm.ld(reg.a, at_hl_decrement())"),
    ("e2", "asm.ld(at_c(), reg.a)"),
    ("46", "asm.ld(reg.b, at_hl())"),
    ("0a", "asm.ld(reg.a, at_bc())"),
    ("12", "asm.ld(at_de(), reg.a)"),
    ("e8fe", "asm.add(reg.sp, signed8(-2))"),
    ("f805", "asm.ld(reg.hl, sp_offset8(5))"),
    ("cb7e", "asm.bit(7, at_hl())"),
    ("cb11", "asm.rl(reg.c)"),
    ("4f", "asm.ld(reg.c, reg.a)"),
    ("c1", "asm.pop(reg.bc)"),
    ("f5", "asm.push(reg.af)"),
])
def test_operands_are_written_as_the_page_says(
    code:str,
    text:str,
) -> None:
    """
    Each operand form decodes to what the reader's page writes, a
    condition apart from the C register, a relative jump as the address it
    goes to.

    Args:
        code: the bytes, in hex
        text: the instruction as written
    """
    assert text in written(code)

def test_names_are_written_where_known() -> None:
    """
    An address that has a name is written as the name.
    """
    reader:Any = sm83.Reader()
    named:Any = ast.ASTLabelReference("vblank_handler")

    def refer(address:Any) -> Any:
        ret:Any = None

        if (address.offset == 0x0040):
            ret = named

        return ret

    node, _ = reader.decode(bytes((0xC3, 0x40, 0x00)), HERE, (), refer)

    assert node.operands[0].values[0] is named

def test_an_entry_state_says_only_the_rom_bank() -> None:
    """
    The one fact an entry_state may say of the SM83 is which ROM bank is
    switched in, and an assume writes it down and is read back.
    """
    reader:Any = sm83.Reader()

    assert reader.initial_state() == reader.initial_state({})
    assert reader.initial_state({"rom_bank": 3}).rom_bank == 3

    with pytest.raises(ValueError, match="rom_bank and nothing else"):
        reader.initial_state({"bank": 1})

    with pytest.raises(ValueError, match="rom_bank and nothing else"):
        reader.assumed({"flags": 1})

    node:Any = reader.assumed({"rom_bank": 5})

    assert reader.length(node, ()) == 0
    assert reader.next_state(node, reader.initial_state()).rom_bank == 5

@pytest.mark.parametrize(("code", "goes_on", "labels"), [
    ("00", True, []),
    ("c9", False, []),
    ("d9", False, []),
    ("c8", True, []),
    ("c33412", False, []),
    ("ca3412", True, []),
    ("18fe", False, []),
    ("28fe", True, []),
    ("e9", False, []),
    ("cd3412", True, []),
    ("c7", True, []),
])
def test_flow_is_followed(
    code:str,
    goes_on:bool,
    labels:list[str],
) -> None:
    """
    An instruction goes on to the next unless it jumps or returns for
    certain.

    Args:
        code: the bytes, in hex
        goes_on: whether it goes on to the one after
        labels: the labels it goes to besides
    """
    reader:Any = sm83.Reader()

    assert reader.following(decoded(bytes.fromhex(code))) == (goes_on, labels)

def test_a_label_is_a_place_flow_goes() -> None:
    """
    A jump to a label, written so in a tree, says so.
    """
    reader:Any = sm83.Reader()
    node:Any = ast.ASTInstruction("sm83", "jp", [
        ast.ASTOperand("if_z", []),
        ast.ASTOperand("absolute", [ast.ASTLabelReference("again")]),
    ])

    assert reader.following(node) == (True, ["again"])

@pytest.mark.parametrize(("code", "call", "indirect"), [
    ("cd3412", True, False),
    ("c43412", True, False),
    ("df", True, False),
    ("c33412", False, False),
    ("c9", False, False),
    ("e9", False, True),
    ("00", False, False),
])
def test_calls_and_indirect_jumps_are_told(
    code:str,
    call:bool,
    indirect:bool,
) -> None:
    """
    A call and an rst hand over and come back; only jp hl goes where a
    register says.

    Args:
        code: the bytes, in hex
        call: whether it is a call
        indirect: whether it is an indirect jump
    """
    reader:Any = sm83.Reader()
    node:Any = decoded(bytes.fromhex(code))

    assert reader.is_call(node) == call
    assert reader.is_indirect_jump(node) == indirect

def test_jumps_say_their_targets() -> None:
    """
    Jumps, calls, branches and rst that say where they go are found, and
    jp hl is not.
    """
    reader:Any = sm83.Reader()
    code:bytes = bytes.fromhex("18fe" "c30040" "cd3412" "20fc" "e9" "d7")
    found:list[Any] = reader.direct_targets(
        [AddressRange(HERE, START + len(code))],
        lambda _: code,
    )
    targets:dict[int, int] = {}

    for at, target in found:
        if (at.offset - START in (0, 2, 5, 8, 11)):
            targets[at.offset - START] = target.offset

    assert targets == {0: START, 2: 0x4000, 5: 0x1234, 8: START + 6, 11: 0x10}

def test_a_target_keeps_the_bank_of_its_instruction() -> None:
    """
    A jump found in a bank's bytes goes to that bank's address, as the
    reader does not say what is switched in.
    """
    reader:Any = sm83.Reader()
    banked:Any = Address("gb", "game", START)
    code:bytes = bytes.fromhex("c30040")
    found:list[Any] = reader.direct_targets(
        [AddressRange(banked, START + 3)],
        lambda _: code,
    )

    assert found[0][1] == Address("gb", "game", 0x4000)

@pytest.mark.parametrize(("code", "cycles"), [
    ("00", (4, 4)),
    ("20fe", (8, 12)),
    ("c0", (8, 20)),
    ("c9", (16, 16)),
    ("c4" "3412", (12, 24)),
    ("cd3412", (24, 24)),
    ("34", (12, 12)),
    ("cb46", (12, 12)),
    ("cb06", (16, 16)),
    ("c5", (16, 16)),
    ("08ff80", (20, 20)),
])
def test_cycles_are_the_manuals(code:str, cycles:tuple[int, int]) -> None:
    """
    The fewest and most ticks, as the Game Boy's manuals count: the most is
    where a conditional instruction acts.

    Args:
        code: the bytes, in hex
        cycles: the fewest and the most
    """
    reader:Any = sm83.Reader()

    assert reader.cycles(decoded(bytes.fromhex(code)), ()) == cycles

def test_an_assume_touches_nothing() -> None:
    """
    A person's word for the state is of no length and no effect.
    """
    reader:Any = sm83.Reader()
    node:Any = reader.assumed({})
    found:Any = reader.effects(node, ())

    assert reader.length(node, ()) == 0
    assert reader.cycles(node, ()) == (0, 0)
    assert found.reads == frozenset()
    assert found.writes == frozenset()
    assert reader.following(node) == (True, [])

@pytest.mark.parametrize(("code", "reads", "writes", "memory", "stack"), [
    ("80", "a b", "a f.z f.n f.h f.c", "", 0),
    ("88", "a b f.c", "a f.z f.n f.h f.c", "", 0),
    ("b8", "a b", "f.z f.n f.h f.c", "", 0),
    ("86", "a h l", "a f.z f.n f.h f.c", "r", 0),
    ("04", "b", "b f.z f.n f.h", "", 0),
    ("34", "h l", "f.z f.n f.h", "rw", 0),
    ("03", "b c", "b c", "", 0),
    ("09", "h l b c", "h l f.n f.h f.c", "", 0),
    ("e8" "01", "sp", "sp f.z f.n f.h f.c", "", 0),
    ("f8" "01", "sp", "h l f.z f.n f.h f.c", "", 0),
    ("22", "a h l", "h l", "w", 0),
    ("2a", "h l", "a h l", "r", 0),
    ("e2", "a c", "", "w", 0),
    ("e0" "40", "a", "", "w", 0),
    ("0f", "a", "a f.z f.n f.h f.c", "", 0),
    ("1f", "a f.c", "a f.z f.n f.h f.c", "", 0),
    ("cb11", "c f.c", "c f.z f.n f.h f.c", "", 0),
    ("cb7e", "h l", "f.z f.n f.h", "r", 0),
    ("cbc6", "h l", "", "rw", 0),
    ("27", "a f.n f.h f.c", "a f.z f.h f.c", "", 0),
    ("2f", "a", "a f.n f.h", "", 0),
    ("3f", "f.c", "f.n f.h f.c", "", 0),
    ("f5", "a f.z f.n f.h f.c", "", "", 2),
    ("c1", "", "b c", "", -2),
    ("f1", "", "a f.z f.n f.h f.c", "", -2),
    ("cd3412", "", "", "", 2),
    ("c4" "3412", "f.z", "", "", None),
    ("c9", "", "", "", -2),
    ("d9", "", "ime", "", -2),
    ("c8", "f.z", "", "", None),
    ("30fe", "f.c", "", "", 0),
    ("e9", "h l", "", "", 0),
    ("f3", "", "ime", "", 0),
    ("08ff80", "sp", "", "w", 0),
    ("f9", "h l", "sp", "", 0),
    ("00", "", "", "", 0),
])
def test_known_effects(
    code:str,
    reads:str,
    writes:str,
    memory:str,
    stack:int|None,
) -> None:
    """
    Some effects, written out by hand from the manuals.

    Args:
        code: the bytes, in hex
        reads: what it reads
        writes: what it writes
        memory: r if it reads memory, w if it writes it
        stack: bytes pushed, pulls negative, or None for a conditional
    """
    reader:Any = sm83.Reader()
    found:Any = reader.effects(decoded(bytes.fromhex(code)), ())

    assert found.reads == frozenset(reads.split())
    assert found.writes == frozenset(writes.split())
    assert found.reads_memory == ("r" in memory)
    assert found.writes_memory == ("w" in memory)
    assert found.stack == stack

def state_of(random_:random.Random) -> Any:
    """
    Make a state at random.

    Args:
        random_: where chance comes from

    Returns:
        the state
    """
    registers:dict[str, int] = {
        name: random_.randrange(256) for name in REGISTER_NAMES
    }
    registers["sp"] = random_.randrange(0x100, 0xFF00)
    flags:dict[str, int] = {name: random_.randrange(2) for name in model.FLAGS}
    ret:Any = model.State(registers, flags, random_.randrange(256))

    return ret

def outcome(result:Any) -> dict[str, Any]:
    """
    Name what a run left that a test compares.

    Args:
        result: the run

    Returns:
        each register and flag, what memory holds where it was written, and
        whether a jump was taken
    """
    ret:dict[str, Any] = {}

    for name, value in result.state.registers.items():
        ret[name] = value

    for name, value in result.state.flags.items():
        ret[f"f.{name}"] = value

    ret["ime"] = result.state.ime
    ret["memory"] = {
        address: result.state.memory[address] for address in result.written
    }
    ret["taken"] = result.taken

    return ret

def perturbed(state:Any, name:str) -> Any:
    """
    Change one register or flag of a state.

    Args:
        state: the state
        name: what to change

    Returns:
        a copy with it changed
    """
    ret:Any = state.copy()

    if (name.startswith("f.")):
        ret.flags[name[2:]] = 1 - ret.flags[name[2:]]
    elif (name == "sp"):
        ret.registers[name] ^= 0x1234
    else:
        ret.registers[name] ^= 0x5A

    return ret

@pytest.mark.parametrize("operation", sm83.ISA.operations)
def test_effects_hold_on_a_model_of_the_processor(
    operation:dict[str, Any],
) -> None:
    """
    For many states: whatever an instruction changes is in what it is said
    to write; whatever changes what it does is in what it is said to read;
    memory and the stack are as said.

    Args:
        operation: the table's operation
    """
    reader:Any = sm83.Reader()
    chance:random.Random = random.Random(operation["opcode"])
    names:list[str] = [*REGISTER_NAMES, "sp", "f.z", "f.n", "f.h", "f.c"]

    for _ in range(40):
        before:Any = state_of(chance)
        code:bytes = opcode_bytes(operation, chance.randrange(256))
        first:Any = model.run(before, code)
        found:Any = reader.effects(decoded(code), ())
        base:dict[str, Any] = outcome(first)

        for name in names:
            original:int = before.registers.get(name, 0)

            if (name.startswith("f.")):
                original = before.flags[name[2:]]

            on_the_stack:bool = ((name == "sp") and (first.sp_change != 0))

            if (base[name] != original):
                assert (name in found.writes) or on_the_stack, (
                    name, code.hex(),
                )

            # A push, pop, call or return reads sp through its stack count.
            if (not on_the_stack):
                other:dict[str, Any] = outcome(model.run(
                    perturbed(before, name),
                    code,
                ))

                for result_name, value in other.items():
                    keeps_it:bool = (
                        (result_name == name) and (name not in found.writes)
                    )

                    if ((not keeps_it) and (value != base[result_name])):
                        assert name in found.reads, (
                            name, result_name, code.hex(),
                        )

        if (base["ime"] != before.ime):
            assert "ime" in found.writes, code.hex()

        assert bool(first.written_any) == found.writes_memory, code.hex()
        assert bool(first.read) == found.reads_memory, code.hex()

        if (found.stack is not None):
            assert found.stack == -first.sp_change, code.hex()
        else:
            assert first.sp_change in (0, 2, -2), code.hex()

@pytest.mark.parametrize(("here", "number", "rom_bank", "named"), [
    # Below 0x4000 is always the fixed bank.
    ("game:3", 0x0150, None, "game:0"),
    ("game:0", 0x3FFF, 7, "game:0"),
    # In a switched bank, 0x4000 on stays in it.
    ("game:3", 0x4000, None, "game:3"),
    ("game:3", 0x7FFF, 9, "game:3"),
    # From the fixed bank it is the one the state says, or none.
    ("game:0", 0x4000, 2, "game:2"),
    ("game:0", 0x4000, None, None),
    # Nothing above 0x8000 is banked.
    ("game:3", 0x8000, 2, None),
    ("game:0", 0xFF40, None, None),
    # An address with no bank has none.
    (None, 0x4000, 2, None),
])
def test_a_banked_reader_says_which_bank_an_address_is_in(
    here:str|None,
    number:int,
    rom_bank:int|None,
    named:str|None,
) -> None:
    """
    The fixed bank is bank 0, the switched area is the bank the code is in
    or the one the state says from the fixed bank, and the rest is none.

    Args:
        here: the bank of the instruction
        number: the address it names
        rom_bank: what the state says is switched in
        named: the bank the address is in
    """
    reader:Any = sm83.Reader(banked=True)
    state:Any = reader.initial_state()

    if (rom_bank is not None):
        state = reader.initial_state({"rom_bank": rom_bank})

    assert reader.bank_for(here, number, state) == named

def test_a_banked_reader_names_each_operand_in_its_bank() -> None:
    """
    refer is asked about an operand's address in the bank it is in, not in
    the instruction's, so a name in the fixed bank is found from a switched
    one.
    """
    reader:Any = sm83.Reader(banked=True)
    asked:list[Any] = []

    def refer(address:Any) -> Any:
        asked.append(address)

        return None

    state:Any = reader.initial_state()

    reader.decode(
        bytes.fromhex("cd0003"),
        Address("gb", "game:3", 0x4000),
        state,
        refer,
    )
    reader.decode(
        bytes.fromhex("fa40c1"),
        Address("gb", "game:3", 0x4003),
        state,
        refer,
    )
    reader.decode(
        bytes.fromhex("c30050"),
        Address("gb", "game:3", 0x4006),
        state,
        refer,
    )

    assert asked == [
        Address("gb", "game:0", 0x0300),
        Address("gb", None, 0xC140),
        Address("gb", "game:3", 0x5000),
    ]

def test_a_target_from_the_fixed_bank_is_settled_by_the_state() -> None:
    """
    direct_targets leaves a jump from the fixed bank into the switched area
    with no bank; settled gives it the state's, and leaves other targets as
    they are.
    """
    reader:Any = sm83.Reader(banked=True)
    code:bytes = bytes.fromhex("cd0040" "cd0003")
    start:Any = Address("gb", "game:0", 0x0150)
    found:list[Any] = reader.direct_targets(
        [AddressRange(start, 0x0150 + len(code))],
        lambda _: code,
    )
    wanted:dict[int, Any] = {at.offset: target for at, target in found}
    state:Any = reader.initial_state({"rom_bank": 5})
    unsaid:Any = reader.initial_state()

    assert wanted[0x0150] == Address("gb", None, 0x4000)
    assert wanted[0x0153] == Address("gb", "game:0", 0x0300)
    assert reader.settled(start, wanted[0x0150], state) == Address(
        "gb", "game:5", 0x4000,
    )
    assert reader.settled(start, wanted[0x0150], unsaid) == wanted[0x0150]
    assert reader.settled(start, wanted[0x0153], state) == wanted[0x0153]

def test_a_bank_has_the_image_and_its_number() -> None:
    """
    A bank's name is its image's and its number's, and comes apart again.
    """
    assert sm83.reader.bank_name("game", 12) == "game:12"
    assert sm83.reader.split_bank("game:12") == ("game", 12)
    assert sm83.reader.split_bank("game") == ("game", None)
    assert sm83.reader.split_bank("a:b") == ("a:b", None)
    assert sm83.reader.split_bank(None) == (None, None)
