"""
What a processor's package gives the middle of the program, and is given.

The middle knows a processor only by this. A package satisfies it without
inheriting from anything here. See docs/design.md, "What processors share,
and what they do not".
"""

from collections.abc import (
    Callable,
    Collection,
    Hashable,
)
from typing import (
    Any,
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


class InstructionSet(Protocol):
    """
    One processor, as the middle sees it.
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

    pointer_type:str
    """
    The portable type that holds an address.
    """

    def lower(self, checked:Checked) -> ASTFunctionDef:
        """
        Lower a checked portable body to a tree at the machine level.

        Args:
            checked: the body, which is left as it was

        Returns:
            a new function
        """
        ...

    def initial_state(self) -> Any:
        """
        Give the state that layout starts a function in.

        Returns:
            the state, which only the processor looks inside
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

    def fill(self, length:int) -> bytes:
        """
        Give what fills a replaced extent: it stops loudly if it is run.

        Args:
            length: how many bytes

        Returns:
            that many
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

    def loaded(self, data:bytes) -> list[tuple[int, AddressRange]]:
        """
        Find what a file says about where it loads.

        Args:
            data: all of the file

        Returns:
            each run's position in the file and its range
        """
        ...
