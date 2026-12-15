"""
What an instruction of the MIPS I instruction set is, as data.

A definition is shared and never changes. It lists every field of the
word, and the call a person writes is a projection of that list.
"""

import functools
from enum import (
    Enum,
    Flag,
    auto,
)

from glorp.isa.mips_i.asm.operand import (
    ConstantOperand,
    Operand,
    RegisterOperand,
)

WORD_BITS:int = 32
"""
How wide every instruction is.
"""

HI:str = "hi"
"""
The register a multiply or divide leaves its high half or remainder in.
"""

LO:str = "lo"
"""
The register a multiply or divide leaves its low half or quotient in.
"""

LINK:str = "ra"
"""
The register a call leaves its return address in, unless it says another.
"""

UNNAMED_REGISTERS:frozenset[str] = frozenset((HI, LO, LINK))
"""
Registers an instruction can use without a field that names them.
"""

Field = Operand|functools.partial
"""
One field of a word. It is an operand when it is fixed, and what makes an
operand when its payload is still open.
"""

Syntax = str|tuple[str, tuple[str, ...]]
"""
One operand as it is written: a field's role, or a kind and the roles in
its brackets.
"""


class Flow(Enum):
    """
    Where an instruction may go once its delay slot, if it has one, is run.
    """

    NEXT = "the instruction after it"
    BRANCH = "its target, or past its delay slot"
    JUMP = "its target"
    CALL = "its target, which comes back past its delay slot"


class Trait(Flag):
    """
    What the hazard rules need to know that effects do not say.
    """

    NONE = 0
    DELAYED = auto()
    MERGES = auto()
    MULTIPLIES = auto()
    COMMAND = auto()


class Definition:
    """
    One instruction: its fields, how it is written and what it does.
    """

    def __init__(
        self,
        mnemonic:str,
        doc:str,
        fields:tuple[Field, ...],
        syntax:tuple[Syntax, ...]=(),
        reads:tuple[str, ...]=(),
        writes:tuple[str, ...]=(),
        flow:Flow=Flow.NEXT,
        traits:Trait=Trait.NONE,
    ) -> None:
        """
        Make a definition, checking that it covers the word and holds up.

        Args:
            mnemonic: the manual's name for it
            doc: what it does, in a few words
            fields: every field of the word, from the top
            syntax: its operands, in the order a person writes them. An
                    open field that is not here is one the processor
                    ignores.
            reads: the roles and unnamed registers it reads
            writes: the roles and unnamed registers it writes
            flow: where it may go afterwards
            traits: what else the hazard rules need to know

        Raises:
            ValueError: when those do not agree with each other
        """
        self.mnemonic:str = mnemonic
        self.doc:str = doc
        self.fields:tuple[Field, ...] = fields
        self.syntax:tuple[Syntax, ...] = syntax
        self.reads:tuple[str, ...] = reads
        self.writes:tuple[str, ...] = writes
        self.flow:Flow = flow
        self.traits:Trait = traits

        # The rest is worked out from the one list, so it cannot drift.
        self.arguments:list[str] = _roles_written(syntax)
        self.open:dict[str, functools.partial] = {}
        self.mask:int = 0
        self.match:int = 0

        self._take_fields()
        self.ignored:list[str] = self._find_ignored()
        self._check_effects()

    @property
    def usage(self) -> str:
        """
        How it is written, for an error to show.

        Returns:
            the mnemonic and the roles of its operands
        """
        shapes:list[str] = []

        # A kind has its roles in brackets.
        for item in self.syntax:
            if (isinstance(item, str)):
                shapes.append(item)
            else:
                kind, roles = item
                shapes.append(f"{kind}({', '.join(roles)})")

        ret:str = f"{self.mnemonic}({', '.join(shapes)})"

        return ret

    def split(self, word:int) -> dict[str, int]:
        """
        Cut a word into its fields.

        Args:
            word: the word

        Returns:
            each field's bits, by its role
        """
        ret:dict[str, int] = {}
        place:int = WORD_BITS

        # A field's place is the sum of the widths above it.
        for field in self.fields:
            width:int = width_of(field)
            place -= width
            ret[role_of(field)] = (word >> place) & ((1 << width) - 1)

        return ret

    def _take_fields(self) -> None:
        """
        Find which bits are fixed and which fields are open.

        Raises:
            ValueError: when the fields are not one word, or a role is
                        there twice
        """
        place:int = WORD_BITS
        roles:set[str] = set()

        # Fixed fields are what decoding matches on.
        for field in self.fields:
            width:int = width_of(field)
            role:str = role_of(field)
            place -= width

            if (role in roles):
                raise ValueError(f"{self.mnemonic} has two {role} fields")

            if (isinstance(field, Operand)):
                self.mask |= ((1 << width) - 1) << max(place, 0)
                self.match |= int(field.payload) << max(place, 0)
            else:
                self.open[role] = field

            roles.add(role)

        if (place != 0):
            raise ValueError(
                f"{self.mnemonic}'s fields are {WORD_BITS - place} bits, " +
                f"and a word is {WORD_BITS}"
            )

    def _find_ignored(self) -> list[str]:
        """
        Find the open fields that nobody writes.

        Returns:
            their roles, in the order of the word

        Raises:
            ValueError: when the syntax names what is not an open field,
                        or leaves out one that is more than bits
        """
        ret:list[str] = []

        # The syntax is only ever a view of the fields.
        for role in self.arguments:
            if ((role not in self.open) or (self.arguments.count(role) > 1)):
                raise ValueError(
                    f"{self.mnemonic} cannot write {role} like that"
                )

        # An ignored field is bits, so a register there was forgotten.
        for role, field in self.open.items():
            if (role not in self.arguments):
                if (field.func is not ConstantOperand):
                    raise ValueError(
                        f"{self.mnemonic} leaves out {role}, which is not " +
                        "a field to ignore"
                    )

                ret.append(role)

        return ret

    def _check_effects(self) -> None:
        """
        Refuse an effect on what is not a register of this instruction.

        Raises:
            ValueError: when there is one
        """
        # A slip here would quietly switch a hazard rule off.
        for name in (*self.reads, *self.writes):
            is_register:bool = (name in UNNAMED_REGISTERS)

            if (name in self.arguments):
                is_register = (self.open[name].func is RegisterOperand)

            if (not is_register):
                raise ValueError(
                    f"{self.mnemonic} has no register {name} to use"
                )

def role_of(field:Field) -> str:
    """
    Say what role a field plays, whether it is fixed or open.

    Args:
        field: the field

    Returns:
        its role
    """
    ret:str = ""

    # An open field holds it among what is bound.
    if (isinstance(field, Operand)):
        ret = field.role
    else:
        ret = field.keywords["role"]

    return ret

def width_of(field:Field) -> int:
    """
    Say how wide a field is, whether it is fixed or open.

    Args:
        field: the field

    Returns:
        its width in bits
    """
    ret:int = 0

    # An open field holds it among what is bound.
    if (isinstance(field, Operand)):
        ret = field.width
    else:
        ret = field.keywords["width"]

    return ret

def _roles_written(syntax:tuple[Syntax, ...]) -> list[str]:
    """
    List the roles a person writes.

    Args:
        syntax: the operands as written

    Returns:
        the roles, in that order
    """
    ret:list[str] = []

    # A kind holds more than one.
    for item in syntax:
        if (isinstance(item, str)):
            ret.append(item)
        else:
            ret.extend(item[1])

    return ret
