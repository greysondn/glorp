"""
The state an instruction is encoded or decoded in, for the MIPS I
instruction set.
"""

import dataclasses

from glorp.address import Address
from glorp.contract import (
    Lookup,
    Refer,
)
from glorp.lexparse.ast import ASTReference


@dataclasses.dataclass(frozen=True)
class Context:
    """
    The facts around one instruction, and nothing that can change them.

    MIPS I has no state that changes a length, so there is none of that.

    Attributes:
        address: where the instruction is
        lookup: answers where a reference is, when encoding
        refer: answers what to write for an address, when decoding
    """

    address:Address
    lookup:Lookup|None = None
    refer:Refer|None = None

    def address_of(self, reference:ASTReference) -> Address:
        """
        Find where a reference is.

        Args:
            reference: the reference

        Returns:
            its address, with the addend added

        Raises:
            LookupError: when there is nothing to look it up in
        """
        # Encoding with names needs to be told where they are.
        if (self.lookup is None):
            raise LookupError(f"{reference.name} is not bound to an address")

        ret:Address = self.lookup(reference)

        return ret

    def reference_to(self, address:Address) -> ASTReference|None:
        """
        Find what to write for an address.

        Args:
            address: the address

        Returns:
            a reference, or None to write the number
        """
        ret:ASTReference|None = None

        # With no one to ask, it is the number.
        if (self.refer is not None):
            ret = self.refer(address)

        return ret
