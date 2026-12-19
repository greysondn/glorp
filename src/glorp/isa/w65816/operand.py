"""
A 65816 operand, between what is written, the number and the bytes.
"""

from collections.abc import Callable

from glorp import constants
from glorp.address import Address
from glorp.contract import (
    Lookup,
    Refer,
)
from glorp.isa.w65816.definitions import (
    ACCUMULATOR,
    Definition,
    IMMEDIATE,
    Takes,
)
from glorp.isa.w65816.state import State
from glorp.lexparse.ast import (
    ASTInstruction,
    ASTNode,
    ASTNumber,
    ASTOperand,
    ASTReference,
    ASTRegister,
    Part,
)

BYTE_BITS:int = 8
"""
How many bits a byte has.
"""

BANK_BITS:int = 16
"""
How many bits of an address are inside its bank.
"""

IN_BANK:int = 0xFFFF
"""
All of those bits.
"""

BUS_END:int = 1 << 24
"""
One past the last address.
"""

Place = Callable[[int, str|None], int]
"""
Answers the one spelling of a number on the bus, mirrors being the same
place, given the bank (the image) it is in. It is the machine's to say, as
the processor has no mirrors.
"""


def kind_of(node:ASTInstruction) -> str|None:
    """
    Read what kind of operand is written.

    Args:
        node: the instruction

    Returns:
        the kind, or None for no operand

    Raises:
        ValueError: when it is not one operand that says its kind
    """
    ret:str|None = None

    if (len(node.operands) > 1):
        raise ValueError(f"{node.mnemonic} takes one operand at most")

    for written in node.operands:
        match written:
            case ASTRegister(name="a"):
                ret = ACCUMULATOR
            case ASTOperand():
                ret = written.kind
            case _:
                raise ValueError(
                    f"{node.mnemonic}'s operand has to say its mode, as " +
                    "in absolute(...) or imm8(...)"
                )

    return ret

def written_bytes(
    node:ASTInstruction,
    definition:Definition,
    state:State|None=None,
) -> int:
    """
    Say how many bytes an operand is, by what is written. An immediate that
    does not write its width, `imm(5)`, is as wide as the state says the
    register is: choosing the width is the lowering's work, and not the
    portable text's.

    Args:
        node: the instruction
        definition: what it is
        state: what is known there, for an immediate with no width

    Returns:
        the bytes

    Raises:
        ValueError: when a width is missing, or is one it cannot be, or
                    the state does not say it
    """
    ret:int = definition.width

    if (definition.takes != Takes.NOTHING):
        written:ASTOperand = node.operands[0]
        allowed:list[int] = [definition.width * BYTE_BITS]

        if (definition.flag is not None):
            allowed.append(BANK_BITS)

        # Only an immediate writes its width: a mode has just the one.
        if ((written.kind == IMMEDIATE) and (written.width is None)):
            ret = _chosen_width(node, definition, state)
        elif (written.kind == IMMEDIATE):
            if (written.width not in allowed):
                choices:list[str] = []

                for width in allowed:
                    choices.append(f"{IMMEDIATE}{width}")

                raise ValueError(
                    f"{node.mnemonic} takes {' or '.join(choices)}, " +
                    "written with the width"
                )

            ret = written.width // BYTE_BITS
        elif (written.width is not None):
            raise ValueError(f"{written.kind} takes no width on its end")
        else:
            ret = definition.width

    return ret

def _chosen_width(
    node:ASTInstruction,
    definition:Definition,
    state:State|None,
) -> int:
    """
    Choose the width of an immediate that is written with none.

    Args:
        node: the instruction
        definition: what it is
        state: what is known there

    Returns:
        the bytes: the width the flag says, or the one there is where it
        has no flag

    Raises:
        ValueError: when the flag is not known
    """
    ret:int = definition.width

    if (definition.flag is not None):
        flag:int|None = None

        if (state is not None):
            flag = getattr(state, definition.flag)

        if (flag is None):
            raise ValueError(
                f"{node.mnemonic} has no width written, and " +
                f"{definition.flag} is not known there to give it: set it " +
                "with rep or sep, or say it in an entry_state"
            )

        ret = 2 - flag

    return ret

def check_width(definition:Definition, width:int, state:State) -> None:
    """
    Refuse a written width that the state does not surely agree with.

    Args:
        definition: the instruction
        width: the bytes written
        state: what is known there

    Raises:
        ValueError: when it is not known, or disagrees
    """
    if (definition.flag is not None):
        flag:int|None = getattr(state, definition.flag)

        if (flag is None):
            raise ValueError(
                f"{definition.flag} is not known at this " +
                f"{definition.mnemonic}, so its width cannot be checked: " +
                "set it with rep or sep, or say it in an entry_state"
            )

        if (width != 2 - flag):
            raise ValueError(
                f"{definition.mnemonic} is written {width * BYTE_BITS} " +
                f"bits wide and {definition.flag} is {flag} here, which " +
                f"makes it {(2 - flag) * BYTE_BITS}"
            )


class Reader:
    """
    Turns one instruction's operand to bytes and back, at one place.
    """

    def __init__(
        self,
        definition:Definition,
        address:Address,
        state:State,
        place:Place,
    ) -> None:
        """
        Get ready for one instruction.

        Args:
            definition: the instruction
            address: where it is
            state: what is known there
            place: gives a number's one spelling
        """
        self._definition:Definition = definition
        self._address:Address = address
        self._state:State = state
        self._place:Place = place

    def encoded(
        self,
        node:ASTInstruction,
        width:int,
        lookup:Lookup,
    ) -> bytes:
        """
        Turn the operand to bytes.

        Args:
            node: the instruction
            width: how many bytes it is
            lookup: answers where a reference is

        Returns:
            the bytes

        Raises:
            ValueError: when it does not fit or cannot be reached
        """
        ret:bytes = b""

        match self._definition.takes:
            case Takes.NOTHING:
                ret = b""
            case Takes.BANKS:
                banks:list[ASTNode] = node.operands[0].values

                if (len(banks) != 2):
                    raise ValueError("block takes the source bank, then to")

                source:int = self._value(banks[0], 1, lookup)
                target:int = self._value(banks[1], 1, lookup)

                # Assembly has them the other way round from the bytes.
                ret = bytes((target, source))
            case _:
                values:list[ASTNode] = node.operands[0].values

                if (len(values) != 1):
                    raise ValueError(
                        f"{node.operands[0].kind} takes one value"
                    )

                number:int = self._number(values[0], width, lookup)
                ret = number.to_bytes(width, "little")

        return ret

    def decoded(self, held:bytes, refer:Refer) -> list[ASTNode]:
        """
        Turn bytes to the operand as written.

        Args:
            held: the operand's bytes
            refer: answers what to write for an address

        Returns:
            the operands, of which there is one or none
        """
        ret:list[ASTNode] = []
        kind:str|None = self._definition.kind
        number:int = int.from_bytes(held, "little")

        match self._definition.takes:
            case Takes.NOTHING:
                if (kind is not None):
                    ret.append(ASTRegister(kind))
            case Takes.BANKS:
                ret.append(ASTOperand(
                    kind,
                    [ASTNumber(held[1]), ASTNumber(held[0])],
                ))
            case Takes.VALUE:
                ret.append(ASTOperand(
                    kind,
                    [ASTNumber(number)],
                    len(held) * BYTE_BITS,
                ))
            case Takes.RELATIVE:
                target:int = self.relative_target(held)
                ret.append(ASTOperand(kind, [self._named(target, refer)]))
            case _:
                ret.append(ASTOperand(kind, [self._named(number, refer)]))

        return ret

    def relative_target(self, held:bytes) -> int:
        """
        Find where a branch's bytes go.

        Args:
            held: its operand's bytes

        Returns:
            the number, which stays in the program bank
        """
        here:int = self._address.offset
        distance:int = int.from_bytes(held, "little", signed=True)
        after:int = here + 1 + len(held) + distance
        ret:int = (here - (here & IN_BANK)) + (after & IN_BANK)

        return ret

    def _named(self, number:int, refer:Refer) -> ASTNode:
        """
        Write an address as a name where that gives the same bytes back.

        Args:
            number: the number in the instruction
            refer: answers what to write for an address

        Returns:
            the name, or the number
        """
        ret:ASTNode = ASTNumber(number)
        reached:int|None = self._reached(number)

        if (reached is not None):
            placed:int = self._place(reached, self._address.bank)
            same:bool = True

            # A long number is written whole, so a mirror is not the same.
            if (self._definition.takes == Takes.LONG):
                same = (placed == number)
            elif (self._definition.takes == Takes.DIRECT):
                same = ((placed & IN_BANK) == (reached & IN_BANK))
            else:
                # The bank is not in it.
                same = True

            if (same):
                found:ASTReference|None = refer(
                    Address(self._address.space, self._address.bank, placed),
                )

                if (found is not None):
                    ret = found

        return ret

    def _is_apart(self, first:int, second:int) -> bool:
        """
        Tell whether two numbers are two places, in this one's bank.

        Args:
            first: a number on the bus
            second: another

        Returns:
            True when they are not one place
        """
        bank:str|None = self._address.bank
        ret:bool = (self._place(first, bank) != self._place(second, bank))

        return ret

    def _reached(self, number:int) -> int|None:
        """
        Find what address an operand reaches, where that is known.

        Args:
            number: the number in the instruction

        Returns:
            the whole address, or None
        """
        ret:int|None = None

        match self._definition.takes:
            case Takes.LONG | Takes.RELATIVE:
                ret = number
            case Takes.PROGRAM:
                ret = (self._address.offset & ~IN_BANK) | number
            case Takes.BANK_ZERO:
                ret = number
            case Takes.ABSOLUTE:
                if (self._state.db is not None):
                    ret = (self._state.db << BANK_BITS) | number
            case Takes.DIRECT:
                if (self._state.dp is not None):
                    ret = (self._state.dp + number) & IN_BANK
            case _:
                ret = None

        return ret

    def _number(self, node:ASTNode, width:int, lookup:Lookup) -> int:
        """
        Work out the number an operand's bytes hold.

        Args:
            node: what is in the operand's brackets
            width: how many bytes there are
            lookup: answers where a reference is

        Returns:
            the number, unsigned

        Raises:
            ValueError: when what is named cannot be reached
        """
        ret:int = 0
        takes:Takes = self._definition.takes

        if (takes == Takes.RELATIVE):
            ret = self._distance(node, width, lookup)
        elif (
            (isinstance(node, ASTReference)) and
            (node.part == Part.ALL) and
            (takes not in (Takes.VALUE, Takes.LONG, Takes.STACK))
        ):
            ret = self._reaching(node, lookup)
        else:
            ret = self._value(node, width, lookup)

        return ret

    def _reaching(self, node:ASTReference, lookup:Lookup) -> int:
        """
        Find the number that reaches a name without saying its bank.

        Args:
            node: the name
            lookup: answers where it is

        Returns:
            the number

        Raises:
            ValueError: when it cannot be known to
        """
        wanted:int = lookup(node).offset
        ret:int = wanted & IN_BANK
        takes:Takes = self._definition.takes

        if (takes == Takes.DIRECT):
            if (self._state.dp is None):
                raise ValueError(
                    f"The direct page is not known, so {node.name} cannot " +
                    "be reached by it: say dp in an entry_state, or write " +
                    f"low({node.name}) to say that you know"
                )

            ret = (wanted - self._state.dp) & IN_BANK

            if (ret > 0xFF):
                raise ValueError(f"{node.name} is not in the direct page")

        if ((takes == Takes.ABSOLUTE) and (self._state.db is None)):
            raise ValueError(
                f"The data bank is not known, so {node.name} cannot be " +
                "reached by absolute: use long, say db in an entry_state, " +
                f"or write low({node.name}) to say that you know"
            )

        reached:int|None = self._reached(ret)

        if (self._is_apart(reached, wanted)):
            raise ValueError(
                f"{node.name} is at {wanted:#x}, which is not in the bank " +
                f"that {self._definition.mnemonic} reaches from here " +
                f"({reached:#x})"
            )

        return ret

    def _distance(self, node:ASTNode, width:int, lookup:Lookup) -> int:
        """
        Work out a branch's bytes.

        Args:
            node: where it goes
            width: how many bytes there are
            lookup: answers where a reference is

        Returns:
            the number, unsigned

        Raises:
            ValueError: when it is another bank or too far
        """
        target:int = 0

        match node:
            case ASTReference():
                target = lookup(node).offset
            case ASTNumber():
                target = node.value
            case _:
                raise ValueError("A branch takes a label, name or address")

        after:int = self._address.offset + 1 + width
        bank:int = self._address.offset & ~IN_BANK
        reached:int = bank | (target & IN_BANK)

        # Part of a bank can be a mirror, whose one spelling is another bank.
        if (self._is_apart(reached, target)):
            raise ValueError(f"A branch cannot leave its bank for {target:#x}")

        bits:int = width * BYTE_BITS
        distance:int = (target - after) & IN_BANK

        if (distance >= (1 << (BANK_BITS - 1))):
            distance -= (1 << BANK_BITS)

        if (
            (distance < -(1 << (bits - 1))) or
            (distance >= (1 << (bits - 1)))
        ):
            raise ValueError(
                f"{target:#x} is {distance} bytes away, which " +
                f"{self._definition.mnemonic} does not reach: use brl or jmp"
            )

        ret:int = distance % (1 << bits)

        return ret

    def _value(self, node:ASTNode, width:int, lookup:Lookup) -> int:
        """
        Work out a value that is written as it is.

        Args:
            node: a number or a name
            width: how many bytes it has
            lookup: answers where a reference is

        Returns:
            the number, unsigned

        Raises:
            ValueError: when it does not fit
        """
        value:int = 0
        bits:int = width * BYTE_BITS

        match node:
            case ASTNumber():
                constants.check_field(node, bits)
                value = node.value
            case ASTReference():
                value = part_of(lookup(node).offset, node.part, width)
            case _:
                raise ValueError("An operand holds a number or a name")

        lowest:int = 0

        # Only a value can be below zero.
        if (self._definition.takes == Takes.VALUE):
            lowest = -(1 << (bits - 1))

        if ((value < lowest) or (value >= (1 << bits))):
            raise ValueError(
                f"{value:#x} does not fit in {self._definition.mnemonic}'s " +
                f"{width} bytes"
            )

        ret:int = value % (1 << bits)

        return ret

def part_of(value:int, part:Part, width:int) -> int:
    """
    Take the part of an address that is asked.

    Args:
        value: the address
        part: which part
        width: how many bytes it is to fill

    Returns:
        the part: low is as much as fits, high is the second byte and bank
        the third

    Raises:
        ValueError: for a part the 65816 has not
    """
    ret:int = value

    match part:
        case Part.ALL:
            ret = value
        case Part.LOW:
            ret = value & ((1 << (width * BYTE_BITS)) - 1)
        case Part.HIGH:
            ret = (value >> BYTE_BITS) & 0xFF
        case Part.BANK:
            ret = (value >> BANK_BITS) & 0xFF
        case _:
            raise ValueError(
                "Nothing is sign extended here, so there is no carried high"
            )

    return ret
