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
    ASTInstruction,
    ASTReference,
)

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
