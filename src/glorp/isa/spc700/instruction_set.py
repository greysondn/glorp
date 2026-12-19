"""
The SPC700 as the middle of the program sees it (see glorp.contract).

How each operand is written:

| Manual | Written |
|---|---|
| a, x, y, sp, ya, psw, c | reg.a and so on |
| #i | imm8(i) |
| d, d+x, d+y | direct(d), direct_x(d), direct_y(d) |
| !a, !a+x, !a+y | absolute(a), absolute_x(a), absolute_y(a) |
| (x), (y), (x)+ | at_x(), at_y(), at_x_increment() |
| [d+x], [d]+y | direct_indexed_indirect(d), direct_indirect_y(d) |
| [!a+x] | indexed_indirect(a) |
| r | relative(r) |
| d.n | direct_bit(d, n) |
| m.b, /m.b | bit(m, b), not_bit(m, b) |
| n | vector(n), tcall's |
| u | upper_page(a), pcall's, with a the whole address in 0xFF00 up |

The SPC700 has no state that changes how it decodes. Which page the direct
page is (the P flag) is the program's to know: a name in page 0 is written
as it is, and one in page 1 as low(name), to say that P is set there.
"""

from collections.abc import (
    Collection,
    Mapping,
    Sequence,
)
from typing import (
    Any,
    NamedTuple,
    Optional,
)

from glorp import constants
from glorp.address import (
    Address,
    AddressRange,
)
from glorp.contract import (
    Effects,
    Lookup,
    Operated,
    Problem,
    Read,
    Refer,
    name_address,
)
from glorp.isa.spc700 import (
    cycles,
    effects,
)
from glorp.isa.spc700.table import (
    TABLE,
    Definition,
    Flow,
)
from glorp import branches
from glorp.isa.spc700 import raising
from glorp.raising import Raiser
from glorp.isa.base import (
    goto_instruction,
    label_targets,
)
from glorp.lexparse.ast import (
    ASTFunctionDef,
    ASTInstruction,
    ASTNode,
    ASTNumber,
    ASTOperand,
    ASTReference,
    ASTRegister,
    Part,
)
from glorp.portable.checker import Checked

NAME:str = "spc700"
"""
The isa of the SPC700's instructions.
"""

LONGEST:int = 3
"""
The longest instruction, in bytes.
"""

STOP:int = 0xFF
"""
What fills: stop, which halts the processor until it is reset.
"""

BYTE_BITS:int = 8
"""
How many bits a byte has.
"""

ASSUME:str = "assume"
"""
The mnemonic of a person's word for the state, which the SPC700 has none of.
"""

BUS_END:int = 0x10000
"""
One past the last address: the SPC700 sees 64 KB.
"""

TOP_PAGE:int = 0xFF00
"""
Where pcall's page starts.
"""

BIT_ADDRESS_END:int = 0x2000
"""
One past the last byte a bit instruction (m.b) reaches.
"""

REGISTERS:frozenset[str] = frozenset(("a", "x", "y", "sp", "ya", "psw", "c"))
"""
What the manual writes as a register, or the carry.
"""

KINDS:dict[str, str] = {
    "#i": "imm",
    "d": "direct",
    "d+x": "direct_x",
    "d+y": "direct_y",
    "!a": "absolute",
    "!a+x": "absolute_x",
    "!a+y": "absolute_y",
    "(x)": "at_x",
    "(y)": "at_y",
    "(x)+": "at_x_increment",
    "[d+x]": "direct_indexed_indirect",
    "[d]+y": "direct_indirect_y",
    "[!a+x]": "indexed_indirect",
    "r": "relative",
    "d.n": "direct_bit",
    "m.b": "bit",
    "/m.b": "not_bit",
    "n": "vector",
    "u": "upper_page",
}
"""
Each operand the manual writes that is not a register, by the kind written.
"""

PLACES:dict[str, tuple[int, ...]] = {
    "direct": (0,),
    "direct_x": (0,),
    "direct_y": (0,),
    "absolute": (0,),
    "absolute_x": (0,),
    "absolute_y": (0,),
    "direct_indexed_indirect": (0,),
    "direct_indirect_y": (0,),
    "indexed_indirect": (0,),
    "relative": (0,),
    "direct_bit": (0,),
    "bit": (0,),
    "not_bit": (0,),
    "upper_page": (0,),
}
"""
Each kind whose values name places, and which do. A bit's number and a
vector's are not places.
"""

BYTES:dict[str, int] = {
    "#i": 1, "d": 1, "d+x": 1, "d+y": 1, "!a": 2, "!a+x": 2, "!a+y": 2,
    "[d+x]": 1, "[d]+y": 1, "[!a+x]": 2, "r": 1, "d.n": 1, "m.b": 2,
    "/m.b": 2, "u": 1,
}
"""
How many bytes each operand takes; the rest take none.
"""

DIRECT:frozenset[str] = frozenset((
    "d", "d+x", "d+y", "[d+x]", "[d]+y", "d.n",
))
"""
The operands that are an address in the direct page.
"""

WHOLE:frozenset[str] = frozenset(("!a", "!a+x", "!a+y", "[!a+x]"))
"""
The operands that are a whole address.
"""


OPERATIONS:dict[str, tuple[str, str|None]] = {
    "+": ("adc", "clrc"),
    "-": ("sbc", "setc"),
    "&": ("and", None),
    "|": ("or", None),
    "^": ("eor", None),
}
"""
The instruction that does each operation of the accumulator, and what is
done first to the carry that it reads: an add needs it clear and a subtract
needs it set, and the logic has none.
"""

SHIFTS:dict[str, str] = {"<<": "asl", ">>": "lsr"}
"""
The instruction that shifts the accumulator by one.
"""


class State(NamedTuple):
    """
    What is known as an instruction is reached: nothing that matters.
    """


UNKNOWN:State = State()
"""
The one state.
"""

Shape = tuple[str, tuple[str, ...], int|None]
"""
How an instruction is written: its mnemonic, each operand's kind or
register, and the number its opcode holds.
"""


class InstructionSet:
    """
    The SPC700 back end.
    """

    def __init__(self) -> None:
        """
        Make a back end, with every opcode.
        """
        self.name:str = NAME
        self.alignment:int = 1
        self.longest:int = LONGEST
        self.byte_order:str = "little"
        self.pointer_type:str = "UInt16"
        self.places:dict[str, tuple[int, ...]] = dict(PLACES)
        self._by_shape:dict[Shape, Definition] = {}

        for definition in TABLE:
            self._by_shape[_shape_of(definition)] = definition

    def lower(
        self,
        checked:Checked,
        entries:Optional[Mapping[Address, Mapping[str, Any]|None]]=None,
        entered:Optional[Mapping[str, Any]]=None,
    ) -> ASTFunctionDef:
        """
        Lower a portable body, which is not built for the SPC700.

        Args:
            checked: the body
            entries: what is known on entry to what it calls
            entered: how it is entered

        Raises:
            NotImplementedError: always
        """
        raise NotImplementedError(
            "The portable level is not lowered to the SPC700: write its " +
            "instructions"
        )

    def initial_state(
        self,
        facts:Optional[Mapping[str, Any]]=None,
    ) -> Any:
        """
        Give the state a function is entered in.

        Args:
            facts: what the data says of it, which has to be nothing

        Returns:
            the one state

        Raises:
            ValueError: when it says something
        """
        _check_no_facts(facts)
        ret:State = UNKNOWN

        return ret

    def joined_state(self, first:Any, second:Any) -> Any:
        """
        Keep what two ways in agree on.

        Args:
            first: one way's state
            second: the other's

        Returns:
            the one state
        """
        ret:State = UNKNOWN

        return ret

    def assumed(self, facts:Mapping[str, Any]) -> ASTInstruction:
        """
        Write down a person's word for the state, of which there is none.

        Args:
            facts: what an entry_state says, which has to be nothing

        Returns:
            an assume of no facts and no length
        """
        _check_no_facts(facts)
        ret:ASTInstruction = ASTInstruction(NAME, ASSUME, [])

        return ret

    def length(self, node:ASTInstruction, state:Any) -> int:
        """
        Say how long an instruction is.

        Args:
            node: the instruction
            state: the state, which does not matter

        Returns:
            its length in bytes
        """
        ret:int = 0

        if (node.mnemonic != ASSUME):
            ret = _length_of(self._defined(node))

        return ret

    def next_state(self, node:ASTInstruction, state:Any) -> Any:
        """
        Say what state an instruction leaves.

        Args:
            node: the instruction
            state: the state it is in

        Returns:
            the one state
        """
        ret:State = UNKNOWN

        return ret

    COMPARE_BORROWS:bool = False
    """
    Whether the carry after a compare says the register was the smaller (as
    on the Game Boy), and not the larger or equal.
    """

    LONG_BRANCHES:bool = True
    """
    Whether a branch out of reach is made of the opposite branch over a long
    jump. Where it is not, it has no such reach to run out of.
    """

    def goto(self, label:str, distance:int|None) -> ASTInstruction:
        """
        Give the instruction a goto is: the short relative jump where it
        reaches, and else jmp, which reaches anywhere.

        Args:
            label: the label
            distance: bytes from the end of the short jump to the label, or
                      None where that is not known

        Returns:
            the instruction
        """
        ret:ASTInstruction = goto_instruction(
            self.name,
            label,
            distance,
            "bra",
            "jmp",
            "absolute",
        )

        return ret

    def branch(self, condition:str, label:str) -> ASTInstruction:
        """
        Give the instruction a branch is: the relative branch that reads the
        condition's flag. It has the one form, so a label out of its reach
        is an error when the instruction is encoded.

        Args:
            condition: what it tests, as `flags.zero` or `not flags.carry`
            label: where it goes

        Returns:
            the instruction

        Raises:
            ValueError: when no branch reads that
        """
        ret:ASTInstruction = branches.relative_branch(
            self.name,
            condition,
            label,
        )

        return ret

    def branch_of(self, node:ASTInstruction) -> tuple[str, str]|None:
        """
        Read an instruction as a branch.

        Args:
            node: the instruction

        Returns:
            its condition and label, or None when it is no branch to a label
        """
        ret:tuple[str, str]|None = branches.relative_condition(node)

        return ret

    def compare(self, register:str, operand:ASTOperand) -> ASTInstruction:
        """
        Give the instruction that compares a register with an operand.

        Args:
            register: a, x or y
            operand: what it is compared with

        Returns:
            the instruction

        Raises:
            ValueError: when it is no register of this processor
        """
        if (register not in branches.COMPARES):
            raise ValueError(f"{self.name} compares a, x or y, not {register}")

        ret:ASTInstruction = ASTInstruction(
            self.name,
            "cmp",
            [ASTRegister(register), operand],
        )

        return ret

    def compared(
        self,
        node:ASTInstruction,
    ) -> tuple[str, ASTOperand]|None:
        """
        Read an instruction as a compare of a register with an operand.

        Args:
            node: the instruction

        Returns:
            the register and what it is compared with, or None
        """
        ret:tuple[str, ASTOperand]|None = None
        operands:list = node.operands

        if (
            (node.mnemonic == "cmp") and
            (len(operands) == 2) and
            (isinstance(operands[0], ASTRegister)) and
            (operands[0].name in branches.COMPARES) and
            (isinstance(operands[1], ASTOperand))
        ):
            ret = (operands[0].name, operands[1])

        return ret

    def operate(
        self,
        register:str,
        operator:str,
        operand:ASTNode,
        source:str|None=None,
    ) -> list[ASTInstruction]:
        """
        Give the instructions that work the accumulator with an operand: the
        carry set as an add or a subtract needs it, then the operation.

        Args:
            register: a
            operator: +, -, &, |, ^, << or >> (by one)
            operand: a number or an operand
            source: a, or None

        Returns:
            the instructions

        Raises:
            ValueError: when it is not a, or the operation is none of its
        """
        if ((register != "a") or (source not in (None, "a"))):
            raise ValueError(f"{self.name} works a with an operand")

        ret:list[ASTInstruction] = []

        if (operator in SHIFTS):
            if (not (isinstance(operand, ASTNumber) and operand.value == 1)):
                raise ValueError(f"{self.name} shifts a by one at a time")

            ret.append(ASTInstruction(
                self.name,
                SHIFTS[operator],
                [ASTRegister("a")],
            ))
        elif (operator in OPERATIONS):
            mnemonic, carry = OPERATIONS[operator]

            if (isinstance(operand, ASTNumber)):
                operand = ASTOperand("imm", [operand], BYTE_BITS)

            if (carry is not None):
                ret.append(ASTInstruction(self.name, carry, []))

            ret.append(ASTInstruction(
                self.name,
                mnemonic,
                [ASTRegister("a"), operand],
            ))
        else:
            raise ValueError(f"{self.name} has no {operator!r} of a")

        return ret

    def operated(self, nodes:Sequence[ASTNode]) -> Operated|None:
        """
        Read the start of some statements as an operation of the
        accumulator. An add is only one where the carry is cleared directly
        before it, and a subtract where it is set.

        Args:
            nodes: the statements, from where to read

        Returns:
            the operation, or None
        """
        ret:Operated|None = None

        for operator, (mnemonic, carry) in OPERATIONS.items():
            used:int = 1 if (carry is None) else 2
            held:Sequence[ASTNode] = nodes[:used]

            if (
                (ret is None) and
                (len(held) == used) and
                (all(isinstance(node, ASTInstruction) for node in held)) and
                (held[-1].mnemonic == mnemonic) and
                (len(held[-1].operands) == 2) and
                (branches.starts_with_a(held[-1].operands)) and
                ((carry is None) or (
                    (held[0].mnemonic == carry) and
                    (len(held[0].operands) == 0)
                ))
            ):
                written:ASTNode = held[-1].operands[1]

                if (
                    (isinstance(written, ASTOperand)) and
                    (written.kind == "imm") and
                    (len(written.values) == 1) and
                    (isinstance(written.values[0], ASTNumber))
                ):
                    written = written.values[0]

                ret = Operated("a", "a", operator, written, used)

        if ((ret is None) and (len(nodes) > 0)):
            for operator, mnemonic in SHIFTS.items():
                if (
                    (isinstance(nodes[0], ASTInstruction)) and
                    (nodes[0].mnemonic == mnemonic) and
                    (len(nodes[0].operands) == 1) and
                    (branches.starts_with_a(nodes[0].operands))
                ):
                    ret = Operated("a", "a", operator, ASTNumber(1), 1)

        return ret

    def raise_body(
        self,
        body:Sequence[ASTNode],
        widths:Mapping[str, int],
        places:Mapping[int, str]|None=None,
        arrays:Mapping[str, tuple[int, int]]|None=None,
        unsigned:frozenset[str]|None=None,
    ) -> list[ASTNode]|None:
        """
        Raise a whole decoded function to portable statements.

        Args:
            body: its statements
            widths: the bits of each variable, by its name in source
            places: not read: these processors' operands name a variable
            arrays: for each array, the bits of an element and how many
                    there are, by its name

            unsigned: the variables that are known to have no sign, which a
                      division of them needs
        Returns:
            the statements, or None where some of it is not a fragment that
            is defined, in which case none of it is raised
        """
        ret:list[ASTNode]|None = Raiser(
            raising.Vocabulary(widths, arrays), unsigned,
        ).raised(
            body,
        )

        return ret

    def following(self, node:ASTInstruction) -> tuple[bool, list[str]]:
        """
        Say where in its function the state goes on to from an instruction.

        Args:
            node: the instruction

        Returns:
            whether to the one after it, and which labels besides
        """
        flowing:Flow = Flow.NEXT
        labels:list[str] = []

        if (node.mnemonic != ASSUME):
            flowing = self._defined(node).flow

        if (flowing in (Flow.BRANCH, Flow.JUMP, Flow.CALL)):
            labels = label_targets(node)

        goes_on:bool = (flowing in (Flow.NEXT, Flow.BRANCH, Flow.CALL))
        ret:tuple[bool, list[str]] = (goes_on, labels)

        return ret

    def encode(
        self,
        node:ASTInstruction,
        address:Address,
        state:Any,
        lookup:Lookup,
    ) -> bytes:
        """
        Turn an instruction into bytes.

        Args:
            node: the instruction
            address: where it is
            state: the state, which does not matter
            lookup: answers where a reference is

        Returns:
            its bytes

        Raises:
            ValueError: when it is misshapen or a value does not fit
        """
        if (node.isa != self.name):
            raise ValueError(f"{node.mnemonic} is {node.isa}, not {self.name}")

        ret:bytes = b""

        if (node.mnemonic != ASSUME):
            definition:Definition = self._defined(node)
            length:int = _length_of(definition)
            fields:list[bytes] = []

            if (address.offset + length > BUS_END):
                raise ValueError(f"Code at {address} runs past 0xFFFF")

            for written, manual in zip(node.operands, definition.operands):
                if (manual in BYTES):
                    fields.append(_encoded(
                        written,
                        manual,
                        address.offset + length,
                        lookup,
                    ))

            # The manual's two operands of bytes are stored the other way.
            if ((len(fields) == 2) and (definition.operands[-1] != "r")):
                fields.reverse()

            ret = bytes((definition.opcode,)) + b"".join(fields)

        return ret

    def decode(
        self,
        code:bytes,
        address:Address,
        state:Any,
        refer:Refer,
    ) -> tuple[ASTInstruction, int]:
        """
        Turn the bytes at an address into an instruction.

        Args:
            code: bytes that begin with it
            address: where they are
            state: the state, which does not matter
            refer: answers what to write for an address it names

        Returns:
            the instruction and its length in bytes

        Raises:
            ValueError: when it runs past what there is
        """
        if (len(code) == 0):
            raise ValueError(f"There is nothing at {address}")

        definition:Definition = TABLE[code[0]]
        length:int = _length_of(definition)

        if (len(code) < length):
            raise ValueError(f"{definition.mnemonic} at {address} is cut off")

        fields:list[bytes] = []
        at:int = 1

        for manual in definition.operands:
            if (manual in BYTES):
                fields.append(code[at:at + BYTES[manual]])
                at += BYTES[manual]

        if ((len(fields) == 2) and (definition.operands[-1] != "r")):
            fields.reverse()

        operands:list[ASTNode] = []
        field:int = 0

        for manual in definition.operands:
            held:bytes = b""

            if (manual in BYTES):
                held = fields[field]
                field += 1

            operands.append(_decoded(
                definition,
                manual,
                held,
                address,
                refer,
            ))

        node:ASTInstruction = ASTInstruction(
            self.name,
            definition.mnemonic,
            operands,
        )
        ret:tuple[ASTInstruction, int] = (node, length)

        return ret

    def is_indirect_jump(self, node:ASTInstruction) -> bool:
        """
        Say whether an instruction jumps to what memory holds.

        Args:
            node: the instruction

        Returns:
            True for jmp [!a+x]
        """
        ret:bool = False

        if (node.mnemonic != ASSUME):
            ret = (self._defined(node).flow == Flow.INDIRECT)

        return ret

    def is_call(self, node:ASTInstruction) -> bool:
        """
        Say whether an instruction hands over and is expected back.

        Args:
            node: the instruction

        Returns:
            True for call, pcall, tcall and brk
        """
        ret:bool = False

        if (node.mnemonic != ASSUME):
            ret = (self._defined(node).flow == Flow.CALL)

        return ret

    def fill(self, length:int) -> bytes:
        """
        Give stops to fill a replaced extent with.

        Args:
            length: how many bytes

        Returns:
            that many
        """
        ret:bytes = bytes((STOP,)) * length

        return ret

    def effects(self, node:ASTInstruction, state:Any) -> Effects:
        """
        Say what an instruction reads and writes.

        Args:
            node: the instruction
            state: what reaches it, which changes nothing on the SPC700

        Returns:
            its effects; an assume has none
        """
        ret:Effects = Effects(frozenset(), frozenset(), False, False, 0)

        if (node.mnemonic != ASSUME):
            ret = effects.effects_of(self._defined(node))

        return ret

    def cycles(
        self,
        node:ASTInstruction,
        state:Any,
    ) -> tuple[int, int|None]:
        """
        Say how many cycles an instruction takes.

        Args:
            node: the instruction
            state: what reaches it, which changes nothing on the SPC700

        Returns:
            the fewest and the most, None for no bound; an assume takes none
        """
        ret:tuple[int, int|None] = (0, 0)

        if (node.mnemonic != ASSUME):
            ret = cycles.cycles_of(self._defined(node))

        return ret

    def mirrored(self, address:Address, bank:int) -> Address:
        """
        Refuse a bank to see a place through: the SPC700 has none.

        Args:
            address: the place
            bank: the bank

        Raises:
            ValueError: always
        """
        raise ValueError(
            f"{address} cannot be seen through bank {bank:#04x}: the " +
            "SPC700 has no banks"
        )

    def part_of(self, value:int, part:Part, width:int) -> int:
        """
        Take part of an address, as the SPC700's operands mean it, for data of
        that width.

        Args:
            value: the address
            part: which part
            width: how many bytes it fills

        Returns:
            the part

        Raises:
            ValueError: for a part the SPC700 has not
        """
        ret:int = _part_of(value, part, width)

        return ret

    def direct_targets(
        self,
        code:list[AddressRange],
        read:Read,
    ) -> list[tuple[Address, Address]]:
        """
        Find what could be a jump, call or branch that says its target.

        Every byte is tried, as where instructions start is not known.

        Args:
            code: the runs to look through
            read: gives their bytes

        Returns:
            each one's address, and where it goes
        """
        ret:list[tuple[Address, Address]] = []

        for run in code:
            held:bytes|None = read(run)

            if (held is not None):
                for place, opcode in enumerate(held):
                    definition:Definition = TABLE[opcode]
                    length:int = _length_of(definition)
                    target:int|None = None

                    if (place + length <= len(held)):
                        target = _target_of(
                            definition,
                            run.start.offset + place,
                            held[place:place + length],
                        )

                    if (target is not None):
                        here:Address = run.start.plus(place)
                        ret.append((here, Address(
                            here.space,
                            here.bank,
                            target,
                        )))

        return ret

    def leaves(self, node:ASTInstruction) -> bool:
        """
        Say whether an instruction may leave its function other than by
        going on or to a label of it, which what is read after it has to
        count: this processor has no such conditional exit.

        Args:
            node: the instruction

        Returns:
            False
        """
        ret:bool = False

        return ret

    def settled(
        self,
        source:Address,
        target:Address,
        state:Any,
    ) -> Address:
        """
        Say where a target that code names is, once what reaches the
        instruction is known: the target as it is, as nothing in this
        processor's state changes what an address means.

        Args:
            source: the instruction that names it
            target: what direct_targets found
            state: what reaches that instruction

        Returns:
            the target
        """
        ret:Address = target

        return ret

    def check(
        self,
        code:list[AddressRange],
        entered:Collection[Address],
        read:Read,
    ) -> list[Problem]:
        """
        Find broken rules that only bytes show, of which there are none.

        Args:
            code: the runs of instructions
            entered: places in them known to be jumped to
            read: gives their bytes

        Returns:
            nothing
        """
        ret:list[Problem] = []

        return ret

    def _defined(self, node:ASTInstruction) -> Definition:
        """
        Find what an instruction as written is.

        Args:
            node: the instruction

        Returns:
            its definition

        Raises:
            ValueError: when no opcode is written so
        """
        shape:Shape = _shape_written(node)

        if (shape not in self._by_shape):
            raise ValueError(
                f"The SPC700 has no {node.mnemonic} of " +
                f"{', '.join(shape[1]) or 'no operands'}" +
                _numbered_text(shape[2])
            )

        ret:Definition = self._by_shape[shape]

        return ret


def _check_no_facts(facts:Optional[Mapping[str, Any]]) -> None:
    """
    Refuse facts about a state the SPC700 does not have.

    Args:
        facts: what was said, or None

    Raises:
        ValueError: when something was
    """
    if ((facts is not None) and (len(facts) > 0)):
        raise ValueError(
            "The SPC700 decodes the same whatever its flags are, so an " +
            f"entry_state says nothing of it, not {dict(facts)}"
        )


def _shape_of(definition:Definition) -> Shape:
    """
    Say how an opcode is written.

    Args:
        definition: the opcode

    Returns:
        its shape
    """
    kinds:list[str] = []

    for manual in definition.operands:
        if (manual in REGISTERS):
            kinds.append(f"reg.{manual}")
        else:
            kinds.append(KINDS[manual])

    ret:Shape = (definition.mnemonic, tuple(kinds), definition.number)

    return ret


def _shape_written(node:ASTInstruction) -> Shape:
    """
    Read how an instruction is written.

    Args:
        node: the instruction

    Returns:
        its shape

    Raises:
        ValueError: when an operand does not say its kind, or says a width
                    it cannot have
    """
    kinds:list[str] = []
    number:int|None = None

    for written in node.operands:
        match written:
            case ASTRegister():
                kinds.append(f"reg.{written.name}")
            case ASTOperand():
                _check_width(node, written)
                kinds.append(written.kind)

                # A bit's number and a vector are the opcode's.
                if (written.kind in ("direct_bit", "vector")):
                    number = _number_in(written)
            case _:
                raise ValueError(
                    f"{node.mnemonic}'s operand has to say its mode, as in " +
                    "direct(...) or imm8(...)"
                )

    ret:Shape = (node.mnemonic, tuple(kinds), number)

    return ret


def _check_width(node:ASTInstruction, written:ASTOperand) -> None:
    """
    Refuse a width an operand cannot have: an immediate is 8 bits, said.

    Args:
        node: the instruction
        written: the operand

    Raises:
        ValueError: when it has one it cannot
    """
    if ((written.kind == "imm") and (written.width != 8)):
        raise ValueError(f"{node.mnemonic} takes imm8, written with the width")

    if ((written.kind != "imm") and (written.width is not None)):
        raise ValueError(f"{written.kind} takes no width on its end")


def _number_in(written:ASTOperand) -> int:
    """
    Read the number an opcode holds from its operand.

    Args:
        written: direct_bit(d, n) or vector(n)

    Returns:
        n

    Raises:
        ValueError: when it is not written as a number in range
    """
    values:list[ASTNode] = written.values
    highest:int = 15
    count:int = 1

    if (written.kind == "direct_bit"):
        highest = 7
        count = 2

    held:ASTNode|None = None

    if (len(values) == count):
        held = values[-1]

    if (
        (not isinstance(held, ASTNumber)) or
        (held.value < 0) or
        (held.value > highest)
    ):
        raise ValueError(
            f"{written.kind} takes its number, 0 to {highest}, written out"
        )

    ret:int = held.value

    return ret


def _numbered_text(number:int|None) -> str:
    """
    Write the number an opcode holds, for a message.

    Args:
        number: it, or None

    Returns:
        the text, empty for none
    """
    ret:str = ""

    if (number is not None):
        ret = f" numbered {number}"

    return ret


def _length_of(definition:Definition) -> int:
    """
    Say how long an opcode's instruction is.

    Args:
        definition: the opcode

    Returns:
        its length in bytes
    """
    ret:int = 1

    for manual in definition.operands:
        ret += BYTES.get(manual, 0)

    return ret


def _encoded(
    written:ASTNode,
    manual:str,
    after:int,
    lookup:Lookup,
) -> bytes:
    """
    Turn one operand into its bytes.

    Args:
        written: the operand
        manual: how the manual writes it
        after: the address after the instruction
        lookup: answers where a reference is

    Returns:
        its bytes

    Raises:
        ValueError: when it does not fit or is misshapen
    """
    values:list[ASTNode] = []

    if (isinstance(written, ASTOperand)):
        values = written.values

    wanted:int = 1

    if (manual in ("m.b", "/m.b")):
        wanted = 2

    if (len(values) < wanted):
        raise ValueError(f"{KINDS[manual]} takes {wanted} values")

    ret:bytes = b""

    if (manual == "r"):
        ret = _distance(values[0], after, lookup)
    elif (manual in ("m.b", "/m.b")):
        place:int = _value(values[0], 0, BIT_ADDRESS_END - 1, 2, lookup)
        bit:int = _value(values[1], 0, 7, 1, lookup)
        ret = (place | (bit << 13)).to_bytes(2, "little")
    elif (manual == "u"):
        whole:int = _value(values[0], TOP_PAGE, BUS_END - 1, 2, lookup)
        ret = bytes((whole & 0xFF,))
    elif (manual == "#i"):
        ret = bytes((_value(values[0], -0x80, 0xFF, 1, lookup) & 0xFF,))
    elif (manual in DIRECT):
        ret = bytes((_value(values[0], 0, 0xFF, 1, lookup),))
    else:
        ret = _value(values[0], 0, 0xFFFF, 2, lookup).to_bytes(2, "little")

    return ret


def _value(
    node:ASTNode,
    lowest:int,
    highest:int,
    width:int,
    lookup:Lookup,
) -> int:
    """
    Work out a value and refuse one out of range.

    Args:
        node: a number or a name
        lowest: the least it may be
        highest: the most it may be
        width: how many bytes it fills, which says what low is
        lookup: answers where a reference is

    Returns:
        the value

    Raises:
        ValueError: when it is out of range or misshapen
    """
    ret:int = 0

    match node:
        case ASTNumber():
            constants.check_field(node, width * BYTE_BITS)
            ret = node.value
        case ASTReference():
            ret = _part_of(lookup(node).offset, node.part, width)
        case _:
            raise ValueError("An operand holds a number or a name")

    if ((ret < lowest) or (ret > highest)):
        raise ValueError(
            f"{ret:#x} is not in {lowest:#x} to {highest:#x}, where it goes"
        )

    return ret


def _part_of(value:int, part:Part, width:int) -> int:
    """
    Take the part of an address that is asked.

    Args:
        value: the address
        part: which part
        width: how many bytes it fills

    Returns:
        the part: low is as much as fits, high the second byte

    Raises:
        ValueError: for a part the SPC700 has not
    """
    ret:int = value

    match part:
        case Part.ALL:
            ret = value
        case Part.LOW:
            ret = value & ((1 << (width * BYTE_BITS)) - 1)
        case Part.HIGH:
            ret = (value >> 8) & 0xFF
        case _:
            raise ValueError(f"The SPC700 has no {part.value} part")

    return ret


def _distance(node:ASTNode, after:int, lookup:Lookup) -> bytes:
    """
    Work out a branch's byte.

    Args:
        node: where it goes
        after: the address after the branch
        lookup: answers where a reference is

    Returns:
        the byte

    Raises:
        ValueError: when it is too far
    """
    target:int = _value(node, 0, BUS_END - 1, 2, lookup)
    distance:int = (target - after) & 0xFFFF

    if (distance >= 0x8000):
        distance -= 0x10000

    if ((distance < -0x80) or (distance > 0x7F)):
        raise ValueError(
            f"{target:#x} is {distance} bytes away, which a branch does not " +
            "reach: use jmp"
        )

    ret:bytes = bytes((distance & 0xFF,))

    return ret


def _decoded(
    definition:Definition,
    manual:str,
    held:bytes,
    address:Address,
    refer:Refer,
) -> ASTNode:
    """
    Turn one operand's bytes into the operand as written.

    Args:
        definition: the opcode
        manual: how the manual writes the operand
        held: its bytes
        address: where the instruction is
        refer: answers what to write for an address

    Returns:
        the operand
    """
    number:int = int.from_bytes(held, "little")
    ret:ASTNode = ASTNumber(number)
    after:int = address.offset + _length_of(definition)

    if (manual in REGISTERS):
        ret = ASTRegister(manual)
    elif (manual == "r"):
        target:int = (after + int.from_bytes(held, "little", signed=True))
        target &= 0xFFFF
        ret = ASTOperand("relative", [_named(target, address, refer)])
    elif (manual in ("m.b", "/m.b")):
        ret = ASTOperand(KINDS[manual], [
            ASTNumber(number & (BIT_ADDRESS_END - 1)),
            ASTNumber(number >> 13),
        ])
    elif (manual == "d.n"):
        ret = ASTOperand("direct_bit", [
            ASTNumber(number),
            ASTNumber(definition.number),
        ])
    elif (manual == "n"):
        ret = ASTOperand("vector", [ASTNumber(definition.number)])
    elif (manual == "u"):
        ret = ASTOperand("upper_page", [
            _named(TOP_PAGE | number, address, refer),
        ])
    elif (manual == "#i"):
        ret = ASTOperand("imm", [ASTNumber(number)], 8)
    elif (manual in WHOLE):
        ret = ASTOperand(KINDS[manual], [_named(number, address, refer)])
    elif (manual in DIRECT):
        ret = ASTOperand(KINDS[manual], [ASTNumber(number)])
    else:
        ret = ASTOperand(KINDS[manual], [])

    return ret


def _named(number:int, address:Address, refer:Refer) -> ASTNode:
    """
    Write an address as a name where one is known for it.

    Args:
        number: the address
        address: where the instruction is, whose space and bank it is in
        refer: answers what to write for an address

    Returns:
        the name, or the number
    """
    ret:ASTNode = name_address(number, address, address.bank, refer)

    return ret


def _target_of(definition:Definition, here:int, code:bytes) -> int|None:
    """
    Find where a jump, call or branch says it goes.

    Args:
        definition: the opcode
        here: where it is
        code: its bytes

    Returns:
        the target, or None for one that does not say
    """
    ret:int|None = None
    flows:bool = (definition.flow in (Flow.BRANCH, Flow.JUMP, Flow.CALL))

    if ((flows) and (definition.operands[-1:] == ("r",))):
        after:int = here + len(code)
        ret = (after + int.from_bytes(code[-1:], "little", signed=True))
        ret &= 0xFFFF
    elif ((flows) and (definition.operands == ("!a",))):
        ret = int.from_bytes(code[1:3], "little")
    elif ((flows) and (definition.operands == ("u",))):
        ret = TOP_PAGE | code[1]

    return ret
