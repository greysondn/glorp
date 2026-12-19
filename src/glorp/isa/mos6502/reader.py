"""
The 6502 as code is read: decoded, followed, and its effects and cycles
told, for translation from it (M7b). It is not written to, so it is a
Reader and not an InstructionSet.

Every documented 6502 opcode is the same on the 65816, with the same bytes
and the same operand, and the 65816 in emulation mode runs it as the 6502
does. So this reads through the 65816's back end, given only the 6502's
opcodes and a state that never changes: emulation, one byte registers,
the direct page and the data bank at 0. What differs is told here: the
cycles are the 6502's own, the registers and flags only the 65816 has are
left out of the effects, and an indirect jump through a pointer on a
page's last byte, which the 6502 reads wrongly, is a broken rule.
"""

from collections.abc import (
    Collection,
    Mapping,
    Sequence,
)
from typing import (
    Any,
    Optional,
)

from glorp.address import (
    Address,
    AddressRange,
)
from glorp.contract import (
    Effects,
    Operated,
    Problem,
    Read,
    Refer,
)
from glorp import branches
from glorp.raising import Raiser
from glorp.isa.base import Operation
from glorp.isa.mos6502 import (
    raising,
    table,
)
from glorp.isa.w65816 import (
    definitions,
    operand,
)
from glorp.isa.w65816.instruction_set import (
    InstructionSet as W65816,
)
from glorp.lexparse.ast import (
    ASTInstruction,
    ASTLabelReference,
    ASTNode,
    ASTOperand,
)

NAME:str = "mos6502"
"""
What a function's entry calls this processor.
"""

PINNED:dict[str, int] = {"e": 1, "m": 1, "x": 1, "dp": 0, "db": 0}
"""
The one state the 6502 is ever in, as the 65816 says it.
"""

ABSENT:frozenset[str] = frozenset(("d", "db", "pb", "p.m", "p.x", "p.e"))
"""
The registers and flags only the 65816 has.
"""

PAGE_END:int = 0xFF
"""
The low byte of a page's last address.
"""

TAKEN_MOST:int = 2
"""
The most a branch takes beyond its count: one when taken, one more when it
lands on another page.
"""

OPERATIONS:dict[int, Operation] = {
    operation["opcode"]: operation for operation in table.ISA.operations
}
"""
The 6502's opcodes, each by its number.
"""


class Reader:
    """
    Reads 6502 code, through the 65816's back end.
    """

    def __init__(self) -> None:
        """
        Make one, with the 6502's opcodes alone.
        """
        self._inner:W65816 = W65816(
            registered=definitions.make_registry(OPERATIONS.keys()),
        )
        self._inner.name = NAME
        self._state:Any = self._inner.initial_state(PINNED)
        self.name:str = NAME
        self.byte_order:str = "little"
        self.alignment:int = 1
        self.longest:int = 3

    def initial_state(
        self,
        facts:Optional[Mapping[str, Any]]=None,
    ) -> Any:
        """
        Give the one state there is.

        Args:
            facts: what is said, which has to be nothing

        Returns:
            the state

        Raises:
            ValueError: when something is said
        """
        if ((facts is not None) and (len(facts) > 0)):
            raise ValueError(
                "The 6502 reads the same whatever is said of it, so an " +
                "entry_state says nothing of it"
            )

        ret:Any = self._state

        return ret

    def joined_state(self, first:Any, second:Any) -> Any:
        """
        Keep what two ways in agree on, which is everything.

        Args:
            first: one way's state
            second: the other's

        Returns:
            the one state
        """
        ret:Any = self._state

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
        Give the instruction a goto is. The 6502 has no relative jump that
        is always there, so it is jmp however near the label is.

        Args:
            label: the label
            distance: not used, as there is only the one form

        Returns:
            the instruction
        """
        ret:ASTInstruction = ASTInstruction(
            self.name,
            "jmp",
            [ASTOperand("absolute", [ASTLabelReference(label)])],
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
        ret:ASTInstruction = branches.index_compare(
            self.name,
            register,
            operand,
        )

        return ret

    def compared(
        self,
        node:ASTInstruction,
    ) -> tuple[str, ASTOperand]|None:
        """
        Read an instruction as a compare.

        Args:
            node: the instruction

        Returns:
            the register and what it is compared with, or None
        """
        ret:tuple[str, ASTOperand]|None = branches.index_compared(node)

        return ret

    def operate(
        self,
        register:str,
        operator:str,
        operand:ASTNode,
        source:str|None=None,
    ) -> list[ASTInstruction]:
        """
        Give the instructions that work the accumulator with an operand.

        Args:
            register: a
            operator: +, -, &, |, ^, << or >> (by one)
            operand: what it is worked with
            source: a, or None

        Returns:
            the instructions

        Raises:
            ValueError: when it is not a or no operation of it
        """
        ret:list[ASTInstruction] = branches.index_operate(
            self.name,
            register,
            operator,
            operand,
            source,
        )

        return ret

    def operated(self, nodes:Sequence[ASTNode]) -> Operated|None:
        """
        Read the start of some statements as an operation of the
        accumulator.

        Args:
            nodes: the statements, from where to read

        Returns:
            the operation, or None
        """
        ret:Operated|None = branches.index_operated(nodes)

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
        ret:tuple[bool, list[str]] = self._inner.following(node)

        return ret

    def assumed(self, facts:Mapping[str, Any]) -> ASTInstruction:
        """
        Refuse an assume: there is nothing to say.

        Args:
            facts: what would be said

        Raises:
            ValueError: always
        """
        raise ValueError("The 6502 has no state to assume")

    def length(self, node:ASTInstruction, state:Any) -> int:
        """
        Say how long an instruction is.

        Args:
            node: the instruction
            state: what reaches it

        Returns:
            its length in bytes
        """
        ret:int = self._inner.length(node, self._state)

        return ret

    def next_state(self, node:ASTInstruction, state:Any) -> Any:
        """
        Say what state an instruction leaves, which is the one there is.

        Args:
            node: the instruction
            state: what reaches it

        Returns:
            the state
        """
        ret:Any = self._state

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
            code: the bytes from there on
            address: where they are
            state: what reaches it, which is the one state
            refer: names what an operand points at

        Returns:
            the instruction and how many bytes it took

        Raises:
            LookupError: when the byte is no 6502 opcode
            ValueError: when it is cut off
        """
        ret:tuple[ASTInstruction, int] = self._inner.decode(
            code,
            address,
            self._state,
            refer,
        )

        return ret

    def is_indirect_jump(self, node:ASTInstruction) -> bool:
        """
        Say whether an instruction jumps to what memory holds.

        Args:
            node: the instruction

        Returns:
            True for jmp through a pointer
        """
        ret:bool = self._inner.is_indirect_jump(node)

        return ret

    def is_call(self, node:ASTInstruction) -> bool:
        """
        Say whether an instruction hands over and is expected back.

        Args:
            node: the instruction

        Returns:
            True for jsr and brk
        """
        ret:bool = self._inner.is_call(node)

        return ret

    def direct_targets(
        self,
        code:list[AddressRange],
        read:Read,
    ) -> list[tuple[Address, Address]]:
        """
        Find what could be a jump, call or branch that says its target.

        Args:
            code: the runs to look through
            read: gives their bytes

        Returns:
            each one's address, and where it goes
        """
        ret:list[tuple[Address, Address]] = self._inner.direct_targets(
            code,
            read,
        )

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
        Find a jump through a pointer on a page's last byte: the 6502
        takes the high byte from that page's start, the 65816 from the
        next page, so the same bytes go elsewhere.

        Every byte is tried, as where instructions start is not known.

        Args:
            code: the runs of instructions
            entered: places in them known to be jumped to
            read: gives their bytes

        Returns:
            each such jump
        """
        ret:list[Problem] = []
        opcode:int = self._inner.registry.named("jmp", "indirect").opcode

        for run in code:
            held:bytes|None = read(run)

            if (held is not None):
                for place in range(len(held) - 2):
                    if (
                        (held[place] == opcode) and
                        (held[place + 1] == PAGE_END)
                    ):
                        ret.append(Problem(
                            key="mos6502: jmp through a page's last byte",
                            address=run.start.plus(place),
                            message=(
                                "jmp reads its target across a page here, " +
                                "which the 6502 does wrongly and the " +
                                "65816 does not"
                            ),
                        ))

        return ret

    def effects(self, node:ASTInstruction, state:Any) -> Effects:
        """
        Say what an instruction reads and writes, as the 6502 has them.

        Args:
            node: the instruction
            state: what reaches it

        Returns:
            its effects
        """
        found:Effects = self._inner.effects(node, self._state)
        kept:frozenset[str] = ABSENT

        # The 65816's brk clears decimal mode; the 6502's leaves it.
        if (node.mnemonic == "brk"):
            kept = ABSENT | {"p.d"}

        ret:Effects = Effects(
            found.reads - ABSENT,
            found.writes - kept,
            found.reads_memory,
            found.writes_memory,
            found.stack,
        )

        return ret

    def cycles(
        self,
        node:ASTInstruction,
        state:Any,
    ) -> tuple[int, int|None]:
        """
        Say how many cycles an instruction takes, as the 6502 does: one
        more where an indexed read may cross a page, and up to two more
        for a branch taken.

        Args:
            node: the instruction
            state: what reaches it

        Returns:
            the fewest and the most
        """
        definition:Any = self._inner.registry.named(
            node.mnemonic,
            operand.kind_of(node),
        )
        found:Operation = OPERATIONS[definition.opcode]
        fewest:int = found.get("cycles", 0)
        most:int = fewest

        if ("cycles_taken" in found):
            most = fewest + TAKEN_MOST
        elif (found.get("adds_page_cycle", False)):
            most = fewest + 1

        ret:tuple[int, int|None] = (fewest, most)

        return ret

