"""
The SM83 as code is read: decoded, followed, and its effects and cycles
told, for translation from it (M7c). It is not written to, so it is a
Reader and not an InstructionSet.

How each operand is written:

| Manual | Written |
|---|---|
| a, b, c, d, e, h, l, bc, de, hl, sp, af | reg.a and so on |
| d8, d16 | imm8(n), imm16(n) |
| (hl), (bc), (de), (c) | at_hl(), at_bc(), at_de(), at_c() |
| (hl+), (hl-) | at_hl_increment(), at_hl_decrement() |
| a16, as the target of jp or call | absolute(a) |
| (a16) | absolute(a), which a load makes memory |
| (a8) | high_page(a), with a the whole address, 0xFF00 and up |
| r8 | relative(a), with a the address it goes to |
| e8, in add sp | signed8(n), with n from -128 to 127 |
| sp+e8, in ld hl | sp_offset8(n) |
| nz, z, nc, c, in jr, jp, call and ret | if_nz(), if_z(), if_nc(), if_c() |
| rst's target | vector(n), with n from 0 to 7: the target is 8 times n |
| a bit's number, in bit, res and set | the number |

The condition is a word of its own because c is also a register.

The SM83's state holds which ROM bank is switched in at 0x4000 while code
runs in the fixed bank, as `rom_bank` (an entry_state says it, `assume`
writes it, and once the platform has said the cartridge's board, a store to
the board's bank register changes it: see `tracking`), and the registers
whose byte is known, which only serve to read that store. It changes what an address means, not how
bytes decode. With `banked` set, as the Game Boy's platform does, an address
in a ROM bank has the bank named "image:number" (see `bank_name`), the fixed
0x0000 to 0x3FFF is always bank 0, 0x4000 to 0x7FFF is the bank the code is
in or, from the fixed bank, the one the state says, and everything from
0x8000 up has no bank. A target that the state does not settle has none
either, and no bytes are found there.
"""

from collections.abc import (
    Callable,
    Collection,
    Mapping,
    Sequence,
)
from typing import (
    Any,
    Optional,
)

from glorp import branches
from glorp.isa.sm83 import raising
from glorp.raising import Raiser
from glorp.address import (
    BANK_SEPARATOR,
    Address,
    AddressRange,
)
from glorp.contract import (
    Effects,
    Operated,
    Problem,
    Read,
    Refer,
    name_address,
)
from glorp.isa.base import (
    Operation,
    goto_instruction,
    label_targets,
)
from glorp.isa.sm83 import (
    effects,
    table,
    tracking,
)
from glorp.isa.sm83.tracking import (
    NO_BOARD,
    UNKNOWN,
    Board,
    State,
)
from glorp.lexparse.ast import (
    ASTInstruction,
    ASTLabelReference,
    ASTNode,
    ASTNumber,
    ASTOperand,
    ASTRegister,
)

NAME:str = "sm83"
"""
The isa of the SM83's instructions.
"""

LONGEST:int = 3
"""
The longest instruction, in bytes: a CB opcode is two.
"""

ASSUME:str = "assume"
"""
The mnemonic of a person's word for the state, which the SM83 has none of.
"""

BUS_END:int = 0x10000
"""
One past the last address: the SM83 sees 64 KB.
"""

FIXED_END:int = 0x4000
"""
Where the fixed bank 0 ends and the switched bank starts.
"""

SWITCHED_END:int = 0x8000
"""
Where the switched bank ends, and the rest of the bus (video RAM, work RAM,
the registers) starts.
"""

ROM_BANK:str = "rom_bank"
"""
What an entry_state and an assume call the bank at 0x4000.
"""

HIGH_PAGE:int = 0xFF00
"""
Where the high page starts, which ldh and the C register reach.
"""

REGISTERS:frozenset[str] = frozenset((
    "a", "b", "c", "d", "e", "h", "l", "bc", "de", "hl", "sp", "af",
))
"""
What the manual writes as a register.
"""

CONDITIONS:frozenset[str] = frozenset(table.CONDITIONS)
"""
The four conditions.
"""

CONDITIONAL:frozenset[str] = frozenset(("jr", "jp", "call", "ret"))
"""
The mnemonics whose first operand may be a condition.
"""

MEMORY_KINDS:dict[str, str] = {
    "(hl)": "at_hl",
    "(bc)": "at_bc",
    "(de)": "at_de",
    "(c)": "at_c",
    "(hl+)": "at_hl_increment",
    "(hl-)": "at_hl_decrement",
}
"""
Each operand that is memory at a register's address, by the kind written.
"""

KIND_TEXTS:dict[str, str] = {}
"""
The manual's text for each of those kinds.
"""

for _manual, _kind in MEMORY_KINDS.items():
    KIND_TEXTS[_kind] = _manual

JUMPS:frozenset[int] = frozenset(
    (0x18, 0x20, 0x28, 0x30, 0x38, 0xC3, 0xC2, 0xCA, 0xD2, 0xDA)
)
"""
The opcodes of jr and jp to an address, conditional or not.
"""

CALLS:frozenset[int] = frozenset((0xCD, 0xC4, 0xCC, 0xD4, 0xDC))
"""
The opcodes of call to an address, conditional or not.
"""

RELATIVE_OPCODES:frozenset[int] = frozenset((0x18, 0x20, 0x28, 0x30, 0x38))
"""
The opcodes of jr.
"""

RST_FIRST:int = 0xC7
"""
The opcode of rst 00h; the others are 8 apart.
"""

Banking = Callable[[str|None, int, Any], str|None]
"""
Says which bank an address is in, from the bank of the instruction that names
it, the address and the state.
"""

OPERATIONS:dict[int, Operation] = {
    operation["opcode"]: operation for operation in table.ISA.operations
}
"""
The SM83's opcodes, each by its number.
"""


def _split(operation:Operation) -> list[str]:
    """
    Take an operation's operands as the manual writes them, one by one.

    Args:
        operation: the operation

    Returns:
        the operands, none for an operation without
    """
    text:str = operation["operands"]
    ret:list[str] = []

    if (text != ""):
        ret = text.split(",")

    return ret


def _is_condition(operation:Operation, place:int, manual:str) -> bool:
    """
    Say whether an operand is a condition, as against the C register.

    Args:
        operation: the operation
        place: which operand it is
        manual: how the manual writes it

    Returns:
        True when it is a condition
    """
    ret:bool = (
        (place == 0) and
        (operation["mnemonic"] in CONDITIONAL) and
        (manual in CONDITIONS)
    )

    return ret


def _shape_of(operation:Operation) -> tuple[str, tuple[str, ...]]:
    """
    Say how an operation is looked up: its mnemonic and its operands, each
    told apart so that a condition is not a register.

    Args:
        operation: the operation

    Returns:
        the shape
    """
    parts:list[str] = []

    for place, manual in enumerate(_split(operation)):
        if (_is_condition(operation, place, manual)):
            parts.append(f"if_{manual}")
        else:
            parts.append(manual)

    ret:tuple[str, tuple[str, ...]] = (operation["mnemonic"], tuple(parts))

    return ret


BY_SHAPE:dict[tuple[str, tuple[str, ...]], Operation] = {
    _shape_of(operation): operation for operation in table.ISA.operations
}
"""
Each operation by its mnemonic and operands, as they are written here.
"""


def bank_name(image:str, number:int) -> str:
    """
    Name a ROM bank of an image, as an address's bank.

    Args:
        image: the image's name
        number: the ROM bank's number

    Returns:
        the name
    """
    ret:str = f"{image}{BANK_SEPARATOR}{number}"

    return ret


def split_bank(bank:str|None) -> tuple[str|None, int|None]:
    """
    Take a bank's name apart.

    Args:
        bank: an image's name, a ROM bank's name, or None

    Returns:
        the image's name, and the ROM bank's number if it names one
    """
    image:str|None = bank
    number:int|None = None

    if ((bank is not None) and (BANK_SEPARATOR in bank)):
        image, _, text = bank.rpartition(BANK_SEPARATOR)

        if (text.isdigit()):
            number = int(text)
        else:
            image = bank

    ret:tuple[str|None, int|None] = (image, number)

    return ret


OPERATORS:dict[str, str] = {
    "+": "add",
    "-": "sub",
    "&": "and",
    "|": "or",
    "^": "xor",
}
"""
The instruction that does each operation of the accumulator.
"""

SHIFTS:dict[str, str] = {"<<": "sla", ">>": "srl"}
"""
The instruction that shifts the accumulator by one.
"""

BYTE_BITS:int = 8
"""
Bits in a byte.
"""


class Reader:
    """
    Reads SM83 code.
    """

    def __init__(self, banked:bool=False) -> None:
        """
        Make one, with every opcode.

        Args:
            banked: whether addresses in ROM name their bank, as the Game
                    Boy's platform has them
        """
        self.name:str = NAME
        self.byte_order:str = "little"
        self.alignment:int = 1
        self.longest:int = LONGEST
        self.banked:bool = banked
        self.board:Board = NO_BOARD

    def set_board(self, board:Board) -> None:
        """
        Say which board the cartridge read has, so that a store to its ROM
        bank register is told from any other store.

        Args:
            board: its mapper and how many ROM banks it has
        """
        self.board = board

    def bank_for(self, here:str|None, number:int, state:Any) -> str|None:
        """
        Say which bank an address that code names is in.

        Args:
            here: the bank of the instruction that names it
            number: the address
            state: what reaches the instruction

        Returns:
            the bank: the instruction's own when the reader is not banked,
            None where the address has none or the state does not settle it
        """
        ret:str|None = here

        if ((self.banked) and (here is not None)):
            image, own = split_bank(here)
            known:int|None = state.rom_bank

            if (number >= SWITCHED_END):
                ret = None
            elif ((number < FIXED_END) and (image is not None)):
                ret = bank_name(image, 0)
            elif ((own is not None) and (own > 0)):
                ret = here
            elif ((known is not None) and (image is not None)):
                ret = bank_name(image, known)
            else:
                ret = None

        return ret

    def initial_state(
        self,
        facts:Optional[Mapping[str, Any]]=None,
    ) -> Any:
        """
        Give the state a function is entered in.

        Args:
            facts: what an entry_state says, which is rom_bank or nothing

        Returns:
            the state

        Raises:
            ValueError: when something else is said
        """
        ret:State = UNKNOWN

        if (facts is not None):
            for name, value in facts.items():
                if ((name != ROM_BANK) or (not isinstance(value, int))):
                    raise ValueError(
                        f"The SM83's entry_state says {ROM_BANK} and " +
                        f"nothing else, not {name}: {value!r}"
                    )

                ret = State(value)

        return ret

    def joined_state(self, first:Any, second:Any) -> Any:
        """
        Keep what two ways in agree on.

        Args:
            first: one way's state
            second: the other's

        Returns:
            the bank and the registers on which both agree
        """
        ret:State = tracking.joined(first, second)

        return ret

    def assumed(self, facts:Mapping[str, Any]) -> ASTInstruction:
        """
        Write down a person's word for the state, as text.

        Args:
            facts: what an entry_state says

        Returns:
            an assume of those facts and no length

        Raises:
            ValueError: when something else is said
        """
        self.initial_state(facts)
        said:list[ASTNode] = []

        for name, value in facts.items():
            said.append(ASTOperand(name, [ASTNumber(value)]))

        ret:ASTInstruction = ASTInstruction(NAME, ASSUME, said)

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
            ret = self._defined(node)["length"]

        return ret

    def next_state(self, node:ASTInstruction, state:Any) -> Any:
        """
        Say what state an instruction leaves.

        Args:
            node: the instruction
            state: the state it is in

        Returns:
            the state after it: an assume says the bank, and with a board
            that switches, a store to its register changes it and the
            registers known follow the code
        """
        ret:State = state

        if (node.mnemonic == ASSUME):
            facts:dict[str, Any] = {}

            for written in node.operands:
                if ((isinstance(written, ASTOperand)) and (written.values)):
                    held:ASTNode = written.values[0]

                    if (isinstance(held, ASTNumber)):
                        facts[written.kind] = held.value

            ret = State(self.initial_state(facts).rom_bank, state.known)
        else:
            ret = tracking.after(
                node,
                state,
                self.board,
                self.is_call(node),
                self.effects(node, state).writes,
            )

        return ret

    COMPARE_BORROWS:bool = True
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
        reaches, and else jp, which reaches anywhere.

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
            "jr",
            "jp",
            "absolute",
        )

        return ret

    def branch(self, condition:str, label:str) -> ASTInstruction:
        """
        Give the instruction a branch is: jr on the condition's flag, whose
        only form is the short one.

        Args:
            condition: what it tests, as `flags.zero` or `not flags.carry`
            label: where it goes

        Returns:
            the instruction

        Raises:
            ValueError: when no jump reads that
        """
        words:list[str] = [
            word for word, read in branches.BY_WORD.items()
            if (read == condition)
        ]

        if (len(words) == 0):
            raise ValueError(
                f"{self.name} has no branch on {condition!r}: it has " +
                ", ".join(f"{read!r}" for read in branches.BY_WORD.values())
            )

        ret:ASTInstruction = ASTInstruction(
            self.name,
            "jr",
            [
                ASTOperand(words[0], []),
                ASTOperand("relative", [ASTLabelReference(label)]),
            ],
        )

        return ret

    def branch_of(self, node:ASTInstruction) -> tuple[str, str]|None:
        """
        Read an instruction as a branch.

        Args:
            node: the instruction

        Returns:
            its condition and label, or None when it is no jr on a flag to
            a label
        """
        ret:tuple[str, str]|None = None
        operands:list = node.operands

        if (
            (node.mnemonic == "jr") and
            (len(operands) == 2) and
            (all(isinstance(each, ASTOperand) for each in operands)) and
            (operands[0].kind in branches.BY_WORD) and
            (operands[1].kind == "relative") and
            (len(operands[1].values) == 1) and
            (isinstance(operands[1].values[0], ASTLabelReference)) and
            (operands[1].values[0].addend == 0)
        ):
            ret = (
                branches.BY_WORD[operands[0].kind],
                operands[1].values[0].name,
            )

        return ret

    def compare(self, register:str, operand:ASTOperand) -> ASTInstruction:
        """
        Give the instruction that compares a register with an operand: cp,
        which has only the accumulator.

        Args:
            register: a
            operand: what it is compared with

        Returns:
            the instruction

        Raises:
            ValueError: when the register is not a
        """
        if (register != "a"):
            raise ValueError(f"{self.name} compares a, not {register}")

        ret:ASTInstruction = ASTInstruction(
            self.name,
            "cp",
            [ASTRegister("a"), operand],
        )

        return ret

    def compared(
        self,
        node:ASTInstruction,
    ) -> tuple[str, ASTOperand]|None:
        """
        Read an instruction as a compare of a with an operand.

        Args:
            node: the instruction

        Returns:
            the register and what it is compared with, or None
        """
        ret:tuple[str, ASTOperand]|None = None

        if (
            (node.mnemonic == "cp") and
            (len(node.operands) == 2) and
            (isinstance(node.operands[0], ASTRegister)) and
            (node.operands[0].name == "a") and
            (isinstance(node.operands[1], ASTOperand))
        ):
            ret = ("a", node.operands[1])

        return ret

    def operate(
        self,
        register:str,
        operator:str,
        operand:ASTNode,
        source:str|None=None,
    ) -> list[ASTInstruction]:
        """
        Give the instruction that works the accumulator with an operand.

        Args:
            register: a
            operator: +, -, &, |, ^, << or >> (by one)
            operand: a number, a register or an operand
            source: a, or None

        Returns:
            the instruction

        Raises:
            ValueError: when it is not a, or the operation is none of its
        """
        if ((register != "a") or (source not in (None, "a"))):
            raise ValueError(f"{self.name} works a with an operand")

        if (operator in SHIFTS):
            if (not (isinstance(operand, ASTNumber) and operand.value == 1)):
                raise ValueError(f"{self.name} shifts a by one at a time")

            ret:list[ASTInstruction] = [ASTInstruction(
                self.name,
                SHIFTS[operator],
                [ASTRegister("a")],
            )]
        elif (operator in OPERATORS):
            if (isinstance(operand, ASTNumber)):
                operand = ASTOperand("imm", [operand], BYTE_BITS)

            ret = [ASTInstruction(
                self.name,
                OPERATORS[operator],
                [ASTRegister("a"), operand],
            )]
        else:
            raise ValueError(f"{self.name} has no {operator!r} of a")

        return ret

    def operated(self, nodes:Sequence[ASTNode]) -> Operated|None:
        """
        Read an instruction as an operation of the accumulator.

        Args:
            nodes: the statements, from where to read

        Returns:
            the operation, or None
        """
        ret:Operated|None = None
        node:ASTNode|None = nodes[0] if (len(nodes) > 0) else None
        by_mnemonic:dict[str, str] = {
            mnemonic: operator for operator, mnemonic in OPERATORS.items()
        }
        shifts:dict[str, str] = {
            mnemonic: operator for operator, mnemonic in SHIFTS.items()
        }

        if (not isinstance(node, ASTInstruction)):
            pass
        elif (
            (node.mnemonic in shifts) and
            (branches.starts_with_a(node.operands)) and
            (len(node.operands) == 1)
        ):
            ret = Operated("a", "a", shifts[node.mnemonic], ASTNumber(1), 1)
        elif (
            (node.mnemonic in by_mnemonic) and
            (len(node.operands) == 2) and
            (branches.starts_with_a(node.operands))
        ):
            written:ASTNode = node.operands[1]

            if (
                (isinstance(written, ASTOperand)) and
                (written.kind == "imm") and
                (len(written.values) == 1) and
                (isinstance(written.values[0], ASTNumber))
            ):
                written = written.values[0]

            ret = Operated("a", "a", by_mnemonic[node.mnemonic], written, 1)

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
        goes_on:bool = True
        labels:list[str] = []

        if (node.mnemonic != ASSUME):
            mnemonic:str = node.mnemonic
            conditional:bool = _has_condition(node)

            if (mnemonic in ("jr", "jp")):
                goes_on = conditional
            elif (mnemonic in ("ret", "reti")):
                goes_on = conditional

            if (mnemonic in ("jr", "jp", "call")):
                labels = label_targets(node)

        ret:tuple[bool, list[str]] = (goes_on, labels)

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
            LookupError: when the byte is one the SM83 leaves undefined
            ValueError: when it runs past what there is
        """
        if (len(code) == 0):
            raise ValueError(f"There is nothing at {address}")

        operation:Operation = _operation_at(code, address)
        length:int = operation["length"]

        if (len(code) < length):
            raise ValueError(
                f"{operation['mnemonic']} at {address} is cut off"
            )

        operands:list[ASTNode] = []

        for place, manual in enumerate(_split(operation)):
            operands.append(_decoded(
                operation,
                place,
                manual,
                code,
                address,
                refer,
                self.bank_for,
                state,
            ))

        node:ASTInstruction = ASTInstruction(
            NAME,
            operation["mnemonic"],
            operands,
        )
        ret:tuple[ASTInstruction, int] = (node, length)

        return ret

    def is_indirect_jump(self, node:ASTInstruction) -> bool:
        """
        Say whether an instruction jumps to what a register holds.

        Args:
            node: the instruction

        Returns:
            True for jp hl
        """
        ret:bool = False

        if (node.mnemonic != ASSUME):
            operation:Operation = self._defined(node)
            ret = (
                (operation["mnemonic"] == "jp") and
                (operation["operands"] == "hl")
            )

        return ret

    def is_call(self, node:ASTInstruction) -> bool:
        """
        Say whether an instruction hands over and is expected back.

        Args:
            node: the instruction

        Returns:
            True for call and rst, conditional or not
        """
        ret:bool = (node.mnemonic in ("call", "rst"))

        return ret

    def direct_targets(
        self,
        code:list[AddressRange],
        read:Read,
    ) -> list[tuple[Address, Address]]:
        """
        Find what could be a jump, call, branch or rst that says its target.

        Every byte is tried, as where instructions start is not known, and
        no state reaches them: a target in the switched bank from the fixed
        bank has no bank here.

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
                    target:int|None = _target_of(
                        opcode,
                        run.start.offset + place,
                        held[place + 1:place + 3],
                    )

                    if (target is not None):
                        here:Address = run.start.plus(place)
                        ret.append((here, Address(
                            here.space,
                            self.bank_for(here.bank, target, UNKNOWN),
                            target,
                        )))

        return ret

    def leaves(self, node:ASTInstruction) -> bool:
        """
        Say whether an instruction may leave its function other than by
        going on or to a label of it: a return or a jump or call on a
        condition that goes to a place that is not one.

        Args:
            node: the instruction

        Returns:
            True when it may
        """
        ret:bool = False

        if (
            (node.mnemonic != ASSUME) and
            (node.mnemonic in ("jr", "jp", "ret", "reti")) and
            (_has_condition(node))
        ):
            ret = (node.mnemonic in ("ret", "reti"))

            for written in node.operands:
                if (isinstance(written, ASTOperand)):
                    for value in written.values:
                        if (not isinstance(value, ASTLabelReference)):
                            ret = True

        return ret

    def settled(
        self,
        source:Address,
        target:Address,
        state:Any,
    ) -> Address:
        """
        Say where a target that code names is, once what reaches the
        instruction is known: a target in the switched area that
        direct_targets found from the fixed bank has no bank, and the
        state's ROM bank settles it where that is known.

        Args:
            source: the instruction that names it
            target: what direct_targets found
            state: what reaches that instruction

        Returns:
            the target, in a bank if the state gives it one
        """
        ret:Address = target

        if (
            (self.banked) and
            (target.bank is None) and
            (source.bank is not None)
        ):
            ret = Address(
                target.space,
                self.bank_for(source.bank, target.offset, state),
                target.offset,
            )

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

    def effects(self, node:ASTInstruction, state:Any) -> Effects:
        """
        Say what an instruction reads and writes.

        Args:
            node: the instruction
            state: what reaches it, which changes nothing on the SM83

        Returns:
            its effects; an assume has none
        """
        ret:Effects = Effects(frozenset(), frozenset(), False, False, 0)

        if (node.mnemonic != ASSUME):
            operation:Operation = self._defined(node)
            ret = effects.effects_of(
                operation["mnemonic"],
                _split(operation),
            )

        return ret

    def cycles(
        self,
        node:ASTInstruction,
        state:Any,
    ) -> tuple[int, int|None]:
        """
        Say how many cycles an instruction takes, in the clock ticks the
        Game Boy's manuals count at single speed: the fewest where a
        conditional instruction does not act and the most where it does.

        Args:
            node: the instruction
            state: what reaches it, which changes nothing on the SM83

        Returns:
            the fewest and the most; an assume takes none
        """
        ret:tuple[int, int|None] = (0, 0)

        if (node.mnemonic != ASSUME):
            operation:Operation = self._defined(node)
            fewest:int = operation.get("cycles", 0)
            most:int = operation.get("cycles_taken", fewest)
            ret = (fewest, most)

        return ret

    def _defined(self, node:ASTInstruction) -> Operation:
        """
        Find what an instruction as written is.

        Args:
            node: the instruction

        Returns:
            its operation

        Raises:
            ValueError: when no opcode is written so
        """
        parts:list[str] = []

        for place, written in enumerate(node.operands):
            parts.append(_text_of(node.mnemonic, place, written))

        shape:tuple[str, tuple[str, ...]] = (node.mnemonic, tuple(parts))

        if (shape not in BY_SHAPE):
            raise ValueError(
                f"The SM83 has no {node.mnemonic} of " +
                f"{', '.join(parts) or 'no operands'}"
            )

        ret:Operation = BY_SHAPE[shape]

        return ret


def _operation_at(code:bytes, address:Address) -> Operation:
    """
    Find the operation whose opcode starts some bytes.

    Args:
        code: the bytes
        address: where they are, for a message

    Returns:
        the operation

    Raises:
        LookupError: for an opcode the SM83 leaves undefined
        ValueError: for a prefix with nothing after it
    """
    opcode:int = code[0]

    if (opcode == table.CB_PREFIX):
        if (len(code) < 2):
            raise ValueError(f"The prefix at {address} is cut off")

        opcode = (opcode << 8) | code[1]

    if (opcode not in OPERATIONS):
        raise LookupError(f"{opcode:#04x} at {address} is no SM83 opcode")

    ret:Operation = OPERATIONS[opcode]

    return ret


def _has_condition(node:ASTInstruction) -> bool:
    """
    Say whether an instruction's first operand is a condition.

    Args:
        node:  the instruction

    Returns:
        True when it is
    """
    ret:bool = False

    if (len(node.operands) > 0):
        first:ASTNode = node.operands[0]
        ret = (
            (isinstance(first, ASTOperand)) and
            (first.kind.startswith("if_"))
        )

    return ret


def _text_of(mnemonic:str, place:int, written:ASTNode) -> str:
    """
    Say how an operand as written is looked up: the shape of its manual
    text.

    Args:
        mnemonic: the instruction's name
        place: which operand it is
        written: the operand

    Returns:
        the text

    Raises:
        ValueError: when an operand does not say its kind
    """
    ret:str = ""

    match written:
        case ASTRegister():
            ret = written.name
        case ASTNumber():
            ret = str(written.value)
        case ASTOperand():
            ret = _kind_text(mnemonic, written)
        case _:
            raise ValueError(
                f"{mnemonic}'s operand has to say its mode, as in " +
                "absolute(...) or imm8(...)"
            )

    return ret


def _kind_text(mnemonic:str, written:ASTOperand) -> str:
    """
    Say how an operand that states its kind is looked up.

    Args:
        mnemonic: the instruction's name
        written: the operand

    Returns:
        the text

    Raises:
        ValueError: when the kind is none the SM83 has
    """
    kind:str = written.kind
    ret:str = ""

    if (kind in KIND_TEXTS):
        ret = KIND_TEXTS[kind]
    elif (kind == "imm"):
        ret = "d16"

        if (written.width == 8):
            ret = "d8"
    elif (kind == "absolute"):
        # A jump or a call goes to an address; a load reads or writes it.
        ret = "(a16)"

        if (mnemonic in ("jp", "call")):
            ret = "a16"
    elif (kind == "high_page"):
        ret = "(a8)"
    elif (kind == "relative"):
        ret = "r8"
    elif (kind == "signed"):
        ret = "e8"
    elif (kind == "sp_offset"):
        ret = "sp+e8"
    elif (kind == "vector"):
        ret = f"{_number_in(written) * 8:02x}h"
    elif (kind.startswith("if_")):
        ret = kind
    else:
        raise ValueError(f"The SM83 has no operand kind {kind!r}")

    return ret


def _number_in(written:ASTOperand) -> int:
    """
    Read the number an operand holds.

    Args:
        written: vector(n)

    Returns:
        n

    Raises:
        ValueError: when it is not a number from 0 to 7
    """
    held:ASTNode|None = None

    if (len(written.values) > 0):
        held = written.values[0]

    if (
        (not isinstance(held, ASTNumber)) or
        (held.value < 0) or
        (held.value > 7)
    ):
        raise ValueError("vector takes its number, 0 to 7, written out")

    ret:int = held.value

    return ret


def _decoded(
    operation:Operation,
    place:int,
    manual:str,
    code:bytes,
    address:Address,
    refer:Refer,
    bank_for:Banking,
    state:Any,
) -> ASTNode:
    """
    Turn one operand's bytes into the operand as written.

    Args:
        operation: the operation
        place: which operand it is
        manual: how the manual writes it
        code: the instruction's bytes
        address: where it is
        refer: answers what to write for an address
        bank_for: says which bank an address is in
        state: what reaches the instruction

    Returns:
        the operand
    """
    length:int = operation["length"]
    last:bytes = code[length - 1:length]
    whole:int = int.from_bytes(code[1:3], "little")
    ret:ASTNode

    if (_is_condition(operation, place, manual)):
        ret = ASTOperand(f"if_{manual}", [])
    elif (manual in REGISTERS):
        ret = ASTRegister(manual)
    elif (manual in MEMORY_KINDS):
        ret = ASTOperand(MEMORY_KINDS[manual], [])
    elif (manual == "d8"):
        ret = ASTOperand("imm", [ASTNumber(code[1])], 8)
    elif (manual == "d16"):
        ret = ASTOperand("imm", [ASTNumber(whole)], 16)
    elif (manual in ("a16", "(a16)")):
        ret = ASTOperand("absolute", [_named(whole, address, refer, bank_for, state)])
    elif (manual == "(a8)"):
        ret = ASTOperand("high_page", [
            _named(
                HIGH_PAGE | code[1],
                address,
                refer,
                bank_for,
                state,
            ),
        ])
    elif (manual == "r8"):
        after:int = address.offset + length
        target:int = (after + int.from_bytes(last, "little", signed=True))
        ret = ASTOperand("relative", [
            _named(
                target % BUS_END,
                address,
                refer,
                bank_for,
                state,
            ),
        ])
    elif (manual in ("e8", "sp+e8")):
        kind:str = "sp_offset"

        if (manual == "e8"):
            kind = "signed"

        signed:int = int.from_bytes(last, "little", signed=True)
        ret = ASTOperand(kind, [ASTNumber(signed)], 8)
    elif ((len(manual) == 3) and (manual.endswith("h"))):
        ret = ASTOperand("vector", [
            ASTNumber(int(manual[:-1], 16) // 8),
        ])
    else:
        ret = ASTNumber(int(manual))

    return ret


def _named(
    number:int,
    address:Address,
    refer:Refer,
    bank_for:Banking,
    state:Any,
) -> ASTNode:
    """
    Write an address as a name where one is known for it.

    Args:
        number: the address
        address: where the instruction is, whose space it is in
        refer: answers what to write for an address
        bank_for: says which bank the address is in
        state: what reaches the instruction

    Returns:
        the name, or the number
    """
    ret:ASTNode = name_address(
        number,
        address,
        bank_for(address.bank, number, state),
        refer,
    )

    return ret


def _target_of(opcode:int, here:int, after:bytes) -> int|None:
    """
    Find where a jump, call, branch or rst says it goes.

    Args:
        opcode: the first byte
        here: where it is
        after: the bytes after it, as many as there are up to two

    Returns:
        the target, or None for one that does not say
    """
    ret:int|None = None

    if ((opcode in RELATIVE_OPCODES) and (len(after) >= 1)):
        ret = (here + 2 + int.from_bytes(after[:1], "little", signed=True))
        ret %= BUS_END
    elif ((opcode in JUMPS | CALLS) and (len(after) >= 2)):
        ret = int.from_bytes(after[:2], "little")
    elif ((opcode >= RST_FIRST) and ((opcode - RST_FIRST) % 8 == 0)):
        ret = opcode - RST_FIRST

    return ret
