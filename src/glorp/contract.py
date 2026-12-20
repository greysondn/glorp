"""
What a processor's package gives the middle of the program, and is given.

The middle knows a processor only by this. A package satisfies it without
inheriting from anything here. See docs/why/back-ends.md, "What processors
share, and what they do not".
"""

import dataclasses
from collections.abc import (
    Callable,
    Collection,
    Hashable,
    Mapping,
    Sequence,
)
from typing import (
    Any,
    NamedTuple,
    Protocol,
    TypedDict,
)

from glorp.address import (
    Address,
    AddressRange,
)
from glorp.lexparse.ast import (
    ASTFunctionDef,
    ASTInstruction,
    ASTNode,
    ASTNumber,
    ASTReference,
)
from glorp.portable.checker import Checked

Lookup = Callable[[ASTReference], Address]
"""
Answers where a reference is, its addend added. The part is not taken, as
what a part is belongs to the processor.
"""

Refer = Callable[[Address], ASTReference|None]
"""
Answers what to write for an address an instruction names, or None to
write the number.
"""

Read = Callable[[AddressRange], bytes|None]
"""
Answers the bytes in a range, or None where there are none to be had.
"""


def name_address(
    number:int,
    at:Address,
    bank:str|None,
    refer:Refer,
) -> ASTNode:
    """
    Write an address as a name where one is known for it.

    Args:
        number: the address
        at: where the instruction is, whose space it is in
        bank: what is switched in at the address, or None
        refer: answers what to write for an address

    Returns:
        the name, or the number
    """
    ret:ASTNode = ASTNumber(number)
    named:ASTReference|None = refer(Address(at.space, bank, number))

    if (named is not None):
        ret = named

    return ret


@dataclasses.dataclass(frozen=True)
class Effects:
    """
    What one instruction reads and writes, so that liveness and lowering can
    be written once for every processor.

    Attributes:
        reads: the registers and flags it reads, by the processor's names
               (flags as "p.c")
        writes: those it writes
        reads_memory: whether it reads memory, the stack aside
        writes_memory: whether it writes memory, the stack aside
        stack: how many bytes it pushes (pulls are negative), or None where
               that is not known from the state
    """

    reads:frozenset[str]
    writes:frozenset[str]
    reads_memory:bool
    writes_memory:bool
    stack:int|None


class Operated(NamedTuple):
    """
    Some statements read as an operation of registers.

    Attributes:
        register: the register that is set
        source: the register that is worked on
        operator: +, -, &, |, ^, << or >>
        operand: what it is worked with, a number, a register or an operand
        used: how many statements it was
    """

    register:str
    source:str
    operator:str
    operand:Any
    used:int


class Problem(TypedDict):
    """
    One broken rule.

    Keys:
        key: what is wrong, said so that it is the same wherever the code
             is. It is counted to tell what the user's copy already has.
        address: where it is
        message: what is wrong and what to do about it
    """

    key:Hashable
    address:Address
    message:str


class Reader(Protocol):
    """
    One processor, as far as reading its code needs: decoding, flow, the
    state that changes how bytes read, and what each instruction does. A
    processor that is only translated from implements this alone.
    """

    name:str
    """
    The isa its instructions state.
    """

    byte_order:str
    """
    Which end of a number is first: "little" or "big".
    """

    alignment:int
    """
    What an instruction's address is a multiple of.
    """

    longest:int
    """
    The most bytes one instruction takes.
    """

    def initial_state(self, facts:Mapping[str, Any]|None=None) -> Any:
        """
        Give the state that a function is entered in.

        Args:
            facts: what an entry_state says of it, or None for nothing said

        Returns:
            the state, which only the processor looks inside
        """
        ...

    def joined_state(self, first:Any, second:Any) -> Any:
        """
        Keep what two ways in agree on.

        Args:
            first: one way's state
            second: the other's

        Returns:
            what is so of both
        """
        ...

    def following(self, node:ASTInstruction) -> tuple[bool, list[str]]:
        """
        Say where in its function the state goes on to from an instruction.

        Args:
            node: the instruction

        Returns:
            whether to the one after it, and which labels besides
        """
        ...

    def leaves(self, node:ASTInstruction) -> bool:
        """
        Say whether an instruction may leave its function other than by
        going on or to a label of it, such as a return or a jump on a
        condition to a place that is not one, which what is read after it
        has to count.

        Args:
            node: the instruction

        Returns:
            True when it may
        """
        ...

    def goto(self, label:str, distance:int|None) -> ASTInstruction:
        """
        Give the one instruction that jumps, unconditionally, to a label of
        the same function. It is the short relative jump where the processor
        has one and it reaches, and else the one that reaches anywhere in
        the function.

        Args:
            label: the label
            distance: bytes from the end of the short jump to the label, or
                      None where that is not known

        Returns:
            the instruction
        """
        ...

    def branch(self, condition:str, label:str) -> ASTInstruction:
        """
        Give the one instruction that jumps to a label of the same function
        when a condition holds, as `flags.zero`, `not flags.carry` or
        `reg.a == reg.b`. It has one form: the branch the processor has for
        that condition.

        Args:
            condition: what it tests
            label: where it goes

        Returns:
            the instruction

        Raises:
            ValueError: when the processor has no branch on that
        """
        ...

    def branch_of(self, node:ASTInstruction) -> tuple[str, str]|None:
        """
        Read an instruction as a branch, the inverse of `branch`.

        Args:
            node: the instruction

        Returns:
            its condition and label, or None when it is no branch to a label
        """
        ...

    def compare(self, register:str, operand:Any) -> ASTInstruction:
        """
        Give the one instruction that compares a register with an operand,
        setting the flags a branch then reads: the carry, which for an
        unsigned compare says larger or equal (or smaller, where
        `COMPARE_BORROWS`), and the zero.

        Args:
            register: the register, a, x or y
            operand: what it is compared with, an operand

        Returns:
            the instruction

        Raises:
            ValueError: when it has no such compare
        """
        ...

    def compared(self, node:ASTInstruction) -> tuple[str, Any]|None:
        """
        Read an instruction as a compare, the inverse of `compare`.

        Args:
            node: the instruction

        Returns:
            the register and what it is compared with, or None
        """
        ...

    def operate(
        self,
        register:str,
        operator:str,
        operand:Any,
        source:str|None=None,
    ) -> list[ASTInstruction]:
        """
        Give the instructions that set a register to another worked with an
        operand, as the processor does an add, subtract, and, or, exclusive
        or or shift by a number: the carry set as it needs, then the
        operation. A number is as wide as lowering chooses.

        Args:
            register: the register that is set
            operator: +, -, &, |, ^, << or >>
            operand: what it is worked with, a number, a register or an
                     operand
            source: the register that is worked on, or None for the same

        Returns:
            the instructions

        Raises:
            ValueError: when it has no such operation
        """
        ...

    def operated(
        self,
        nodes:Sequence[ASTNode],
    ) -> Operated|None:
        """
        Read the start of some statements as an operation, the inverse of
        `operate`.

        Args:
            nodes: the statements, from where to read

        Returns:
            the operation, or None
        """
        ...

    def assumed(self, facts:Mapping[str, Any]) -> ASTInstruction:
        """
        Write down a person's word for the state at a place, as text.

        Args:
            facts: what an entry_state says

        Returns:
            an instruction of no length that says it
        """
        ...

    def length(self, node:ASTInstruction, state:Any) -> int:
        """
        Say how long an instruction is in a state.

        Args:
            node: the instruction
            state: the state it is in

        Returns:
            its length in bytes
        """
        ...

    def next_state(self, node:ASTInstruction, state:Any) -> Any:
        """
        Say what state an instruction leaves.

        Args:
            node: the instruction
            state: the state it is in

        Returns:
            the state after it
        """
        ...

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
            state: the state it is in
            refer: answers what to write for an address it names

        Returns:
            the instruction and its length in bytes
        """
        ...

    def is_indirect_jump(self, node:ASTInstruction) -> bool:
        """
        Say whether an instruction jumps where the tree does not say.

        A return by the processor's convention is not one, and nor is a
        call, which comes back.

        Args:
            node: the instruction

        Returns:
            True when it does
        """
        ...

    def is_call(self, node:ASTInstruction) -> bool:
        """
        Say whether an instruction hands over and is expected back.

        Args:
            node: the instruction

        Returns:
            True when it does
        """
        ...

    def direct_targets(
        self,
        code:list[AddressRange],
        read:Read,
    ) -> list[tuple[Address, Address]]:
        """
        Find where code says outright that it jumps, branches or calls.

        What does not decode is passed over, as code and data are mixed.

        Args:
            code: the runs to look through
            read: gives their bytes

        Returns:
            each jump's address, and where it goes
        """
        ...

    def settled(
        self,
        source:Address,
        target:Address,
        state:Any,
    ) -> Address:
        """
        Say where a target that code names is, once what reaches the
        instruction is known.

        direct_targets works from bytes alone, so a target whose meaning
        depends on the state (the Game Boy's switched ROM bank) is found
        without it, and settled here.

        Args:
            source: the instruction that names it
            target: what direct_targets found
            state: what reaches that instruction

        Returns:
            where it goes
        """
        ...

    def check(
        self,
        code:list[AddressRange],
        entered:Collection[Address],
        read:Read,
    ) -> list[Problem]:
        """
        Find where code breaks the processor's rules.

        Args:
            code: the runs of instructions to check
            entered: places in them known to be jumped to
            read: gives the bytes of those runs and of what is around them

        Returns:
            each rule broken
        """
        ...

    def effects(self, node:ASTInstruction, state:Any) -> Effects:
        """
        Say what an instruction reads and writes, as far as the state
        reaching it shows.

        Args:
            node: the instruction
            state: what reaches it

        Returns:
            its effects
        """
        ...


    def cycles(
        self,
        node:ASTInstruction,
        state:Any,
    ) -> tuple[int, int|None]:
        """
        Say how many of the processor's cycles an instruction takes, as far
        as the state reaching it shows. What a cycle costs in time, by the
        memory it touches, is the platform's.

        Args:
            node: the instruction
            state: what reaches it

        Returns:
            the fewest and the most, the most None where there is no bound
        """
        ...

class InstructionSet(Reader, Protocol):
    """
    One processor that is written to as well: lowering, laying out and
    encoding. Writing needs all of reading, as layout follows flow and state.
    """

    pointer_type:str
    """
    The portable type that holds an address.
    """

    places:Mapping[str, tuple[int, ...]]
    """
    Each operand kind whose values name places, and which of its values do:
    a constant there is a warning, as a constant is a number, not a place.
    """

    def lower(
        self,
        checked:Checked,
        entries:Mapping[Address, Mapping[str, Any]|None]|None=None,
        entered:Mapping[str, Any]|None=None,
    ) -> ASTFunctionDef:
        """
        Lower a checked portable body to a tree at the machine level.

        Args:
            checked: the body, which is left as it was
            entries: the facts on entry to what it may call, or None for
                     what is lowered too and so takes any
            entered: the facts said of how this body is entered, which is
                     how the function it replaces was

        Returns:
            a new function
        """
        ...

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
            state: the state it is in
            lookup: answers where a reference is

        Returns:
            its bytes
        """
        ...

    def fill(self, length:int) -> bytes:
        """
        Give what fills a replaced extent: it stops loudly if it is run.

        Args:
            length: how many bytes

        Returns:
            that many
        """
        ...

    def part_of(self, value:int, part:Any, width:int) -> int:
        """
        Take part of an address, as the processor's operands mean it, for
        data of that width.

        Args:
            value: the address
            part: which part (a lexparse Part)
            width: how many bytes it fills

        Returns:
            the part

        Raises:
            ValueError: for a part the processor has not, or a width that
                        cannot hold it
        """
        ...

    def mirrored(self, address:Address, bank:int) -> Address:
        """
        Give the same place seen through another bank, as an operand
        writes it.

        Args:
            address: the place
            bank: the bank to see it through

        Returns:
            the address through that bank, which names the same place

        Raises:
            ValueError: when that bank does not show the place, or the
                        processor has no banks
        """
        ...


class Transport(Protocol):
    """
    Anything that can read and write bytes at an address as a game runs.
    """

    is_atomic:bool
    """
    Whether it can write only if some bytes still hold a value, as one step.
    """

    def read(self, span:AddressRange) -> bytes|None:
        """
        Read the running game.

        Args:
            span: the range

        Returns:
            its bytes, or None
        """
        ...

    def write(self, address:Address, data:bytes) -> None:
        """
        Write the running game.

        Args:
            address: where the first byte goes
            data: the bytes

        Raises:
            OSError: when they could not all be written
        """
        ...


class Platform(Protocol):
    """
    One machine, as the middle sees it.
    """

    name:str
    """
    What meta's platform calls it.
    """

    instruction_set:InstructionSet
    """
    Its main processor.
    """

    pointer_bytes:int
    """
    How many bytes an address in a jump table is.
    """

    made_extension:str
    """
    What a made image's file ends with when it is written, as ".sfc".
    """

    def address(
        self,
        number:int,
        space:str|None=None,
        bank:str|None=None,
    ) -> Address:
        """
        Read an address as a data file writes it, mirrors as one spelling.

        Args:
            number: the number, as pasted
            space: what it says it is in, or None for the main bus
            bank: what it says is switched in, or None

        Returns:
            the address
        """
        ...

    def entries(
        self,
        data:bytes,
        bank:str|None=None,
    ) -> list[tuple[Address, str]]:
        """
        Find where a file's header says the machine enters its code.

        These are known entries by definition: no patch may write over
        the middle of what one of them enters, and no opt-in covers that.

        Args:
            data: all of the file
            bank: the image's name, put in every address, or None

        Returns:
            each entry and what names it, or none when the file says none
        """
        ...

    def loaded(
        self,
        data:bytes,
        bank:str|None=None,
        layout:str|None=None,
    ) -> list[tuple[int, AddressRange]]:
        """
        Find what a file says about where it loads.

        An image a project names is a bank of its own: its name is put in
        every address, and the machine keeps what it learns of the image's
        layout for the addresses it reads in that bank afterwards.

        Args:
            data: all of the file
            bank: the image's name, or None
            layout: the layout of an image that is made and says none, as
                    the machine words it, or None to read the file

        Returns:
            each run's position in the file and its range
        """
        ...
