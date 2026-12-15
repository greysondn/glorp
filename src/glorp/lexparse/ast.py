"""
The syntax tree glorp's parser builds: its one intermediate language.

Both levels are here, and are described in docs/intermediate-language.md.
A node is plain data. What an instruction is (its encoding and effects) is
its processor's business and is never in the tree.

What a node means is told apart from what is only noted about it. Meaning
is the fields each class lists in MEANING. Everything noted goes in
`annotations`, and throwing all of it away changes no meaning.
"""

from enum import Enum
from typing import (
    Any,
    Optional,
)

from . import lexer

ORIGIN:str = "origin"
"""
The annotation that says where a node came from. It prints as a comment.
"""

SPELLING:str = "spelling"
"""
The annotation that keeps how a number was written. It is printed only
while it still says the node's value.
"""

ASM_ROOT:str = "asm"
"""
The word instructions are written under.
"""

REGISTER_ROOT:str = "reg"
"""
The word registers are written under.
"""

LABEL_WORD:str = "label"
"""
The word a label is written with.
"""

DATA_WORD:str = "data"
"""
The word data is written with.
"""

SOURCE_WORD:str = "source"
"""
The word a range of the user's own copy is written with.
"""


class Part(Enum):
    """
    Which part of what a reference names is meant.

    Addresses get split between instructions. CARRIED_HIGH is the high part
    that goes with a low part which will be sign extended.
    """

    ALL = "all"
    LOW = "low"
    HIGH = "high"
    CARRIED_HIGH = "carried_high"
    BANK = "bank"


PART_BY_WORD:dict[str, Part] = {part.value: part for part in Part}
"""
Every part, by the word it is written with.
"""


class ASTNode:
    """
    Base class of every node in the syntax tree.

    Nodes compare and hash by identity, so that layout and analysis can
    keep facts beside the tree for each occurrence. To ask whether two
    nodes say the same thing, compare their meaning().
    """

    MEANING:tuple[str, ...] = ()
    """
    The attributes that are this node's meaning.
    """

    def __init__(self) -> None:
        """
        Make a node with nothing noted about it.
        """
        self.annotations:dict[str, Any] = {}

    def meaning(self) -> tuple[Any, ...]:
        """
        Boil the node and those under it down to what they mean.

        Returns:
            the node's class name, then each meaningful field, in a form
            that compares by value
        """
        fields:list[Any] = [type(self).__name__]

        # Take the meaningful fields and nothing else.
        for attribute in self.MEANING:
            fields.append(_meaning_of(getattr(self, attribute)))

        ret:tuple[Any, ...] = tuple(fields)

        return ret


class ASTNumber(ASTNode):
    """
    A whole number written out.
    """

    MEANING:tuple[str, ...] = ("value",)
    """
    A number is its value, whatever base it was written in.
    """

    def __init__(self, value:int) -> None:
        """
        Make a number.

        Args:
            value: the number
        """
        super().__init__()

        self.value:int = value


class ASTRegister(ASTNode):
    """
    A register, by the manual's name for it.
    """

    MEANING:tuple[str, ...] = ("name",)
    """
    A register is its name.
    """

    def __init__(self, name:str) -> None:
        """
        Make a register.

        Args:
            name: the register's name, without any "$"

        Raises:
            ValueError: when the name would not lex as a name
        """
        super().__init__()

        # It has to read back.
        _check_name(name, "a register")
        self.name:str = name


class ASTReference(ASTNode):
    """
    A use of something by name.
    """

    MEANING:tuple[str, ...] = ("name", "addend", "part")
    """
    A reference is the name as written, how far past it, and which part.
    """

    def __init__(
        self,
        name:str,
        addend:int=0,
        part:Part=Part.ALL,
    ) -> None:
        """
        Make a reference.

        Args:
            name: the name as source writes it, such as "game.counter"
            addend: how far past the name, taken before the part is
            part: which part of the sum is meant

        Raises:
            ValueError: when the name could not be written
        """
        super().__init__()

        # What kind of name is allowed depends on the kind of reference.
        self._check(name)

        self.name:str = name
        self.addend:int = addend
        self.part:Part = part

    def _check(self, name:str) -> None:
        """
        Refuse a name that would not read back as this reference.

        Args:
            name: the name

        Raises:
            ValueError: when it would not
        """
        pieces:list[str] = name.split(".")

        # Each piece is a name.
        for piece in pieces:
            _check_name(piece, "a name")

        # These words would make it an instruction or a register.
        if (pieces[0] in (ASM_ROOT, REGISTER_ROOT)):
            raise ValueError(f"A name cannot start with {pieces[0]!r}")


class ASTLabelReference(ASTReference):
    """
    A use of one of the function's own labels, written as a string.
    """

    def _check(self, name:str) -> None:
        """
        Refuse a name that would not read back as a label.

        Args:
            name: the label's name

        Raises:
            ValueError: when it would not
        """
        # A label is any text a string can hold.
        _check_text(name, "a label")


class ASTOperand(ASTNode):
    """
    An operand that says its kind: an addressing mode or a field's role.

    An operand with no kind to state is just its value: a number, a
    register or a reference.
    """

    MEANING:tuple[str, ...] = ("kind", "width", "values")
    """
    An operand is its kind, its width if stated, and what it is made of.
    """

    def __init__(
        self,
        kind:str,
        values:Optional[list[ASTNode]]=None,
        width:Optional[int]=None,
    ) -> None:
        """
        Make an operand.

        Args:
            kind: the mode or role, such as "absolute" or "offset"
            values: what it is made of, in the order it is written
            width: its width in bits, where that is part of what it means

        Raises:
            TypeError: when a value is not a node an operand can hold
            ValueError: when the kind or width could not be read back, or
                        it would nest deeper than text can
        """
        super().__init__()

        # A kind is written as a word with the width on its end.
        _check_name(kind, "an operand's kind")

        if ((kind in PART_BY_WORD) or (kind[-1].isdigit())):
            raise ValueError(
                f"{kind!r} cannot be a kind: it would read as a part or " +
                "as ending in a width"
            )

        if (width is not None):
            if (width <= 0):
                raise ValueError(f"An operand cannot be {width} bits wide")

        self.kind:str = kind
        self.width:int|None = width
        self.values:list[ASTNode] = _checked_values(values)

        # The statement it ends up in takes a level of brackets too.
        if (_nesting_of(self) >= lexer.DEEPEST_BRACKETS):
            raise ValueError(
                f"A {kind} operand here would nest too deep to read back"
            )


class ASTFunctionCall(ASTNode):
    """
    A call to a function. Arguments come with the portable level.
    """

    MEANING:tuple[str, ...] = ("reference",)
    """
    A call is what it calls.
    """

    def __init__(self, reference:ASTReference) -> None:
        """
        Make a call.

        Args:
            reference: the function called

        Raises:
            ValueError: when the reference is not a plain name, or is a
                        word that makes another statement
        """
        super().__init__()

        # A call is written as a name and brackets, so it can be only that.
        if (
            (isinstance(reference, ASTLabelReference)) or
            (reference.addend != 0) or
            (reference.part != Part.ALL) or
            (reference.name in (LABEL_WORD, DATA_WORD))
        ):
            raise ValueError(f"{reference.name!r} cannot be called like that")

        self.reference:ASTReference = reference

    @property
    def name(self) -> str:
        """
        The name called, as written.

        Returns:
            the reference's name
        """
        ret:str = self.reference.name

        return ret


class ASTInstruction(ASTNode):
    """
    Exactly one instruction of one processor.
    """

    MEANING:tuple[str, ...] = ("isa", "mnemonic", "operands")
    """
    An instruction is its processor, its mnemonic and its operands.
    """

    def __init__(
        self,
        isa:str,
        mnemonic:str,
        operands:Optional[list[ASTNode]]=None,
    ) -> None:
        """
        Make an instruction.

        Args:
            isa: the instruction set it belongs to
            mnemonic: the manual's name for it, with no underscore added
            operands: its operands, in the order they are written

        Raises:
            TypeError: when an operand is not a node that can be one
            ValueError: when the mnemonic could not be read back
        """
        super().__init__()

        # A keyword is fine, as it is written with an underscore after it.
        _check_name(_spell_mnemonic(mnemonic), "a mnemonic")

        # So one that already has that underscore would read back without.
        if (
            (mnemonic.endswith("_")) and
            (not lexer.is_name(mnemonic[:-1]))
        ):
            raise ValueError(
                f"Give the mnemonic {mnemonic!r} without its underscore"
            )

        self.isa:str = isa
        self.mnemonic:str = mnemonic
        self.operands:list[ASTNode] = _checked_values(operands)

    @property
    def spelled(self) -> str:
        """
        The mnemonic as source writes it.

        Returns:
            the mnemonic, with an underscore after it if it is a keyword
        """
        ret:str = _spell_mnemonic(self.mnemonic)

        return ret


class ASTLabel(ASTNode):
    """
    A place in a function, named.
    """

    MEANING:tuple[str, ...] = ("name",)
    """
    A label is its name.
    """

    def __init__(self, name:str) -> None:
        """
        Make a label.

        Args:
            name: the name, which is local to its function

        Raises:
            ValueError: when a string could not hold the name
        """
        super().__init__()

        # It is written as a string.
        _check_text(name, "a label")
        self.name:str = name


class ASTData(ASTNode):
    """
    A run of data: what the user wrote, or where it is in the user's copy.

    It is never both, so a node that stands for a game's bytes has nowhere
    to hold them.
    """

    MEANING:tuple[str, ...] = ("format", "length", "values", "source")
    """
    Data is how to read it, how long it is, and what it is or where.
    """

    def __init__(
        self,
        format_:str,
        length:int,
        *,
        values:Optional[list[ASTNode]]=None,
        source:Optional[tuple[int, int]]=None,
    ) -> None:
        """
        Make some data.

        Args:
            format_: how to read it, in the words of docs/data-formats.md
            length: how many bytes the whole run is
            values: what the user wrote: numbers and references
            source: where it is in the user's copy, as a start and an
                    exclusive end

        Raises:
            TypeError: when a value is not a number or a reference
            ValueError: when it is given both or neither of values and
                        source, or a length that does not fit
        """
        super().__init__()

        # The format is written as a string.
        _check_text(format_, "a format")

        if (length <= 0):
            raise ValueError(f"Data cannot be {length} bytes long")

        # It is one or the other.
        written:list[ASTNode] = _checked_values(values)

        if ((len(written) > 0) == (source is not None)):
            raise ValueError("Data is either values or a source range")

        # A range says the length too, and has to agree.
        if (source is not None):
            start, end = source

            if ((start < 0) or (end - start != length)):
                raise ValueError(
                    f"{start:#x} to {end:#x} is not {length:#x} bytes " +
                    "of a source"
                )

        # Registers and operands only mean something to an instruction.
        for value in written:
            if (not isinstance(value, (ASTNumber, ASTReference))):
                raise TypeError(
                    f"Data cannot hold an {type(value).__name__}"
                )

        self.format:str = format_
        self.length:int = length
        self.values:list[ASTNode] = written
        self.source:tuple[int, int]|None = source


class ASTNodeWithBody(ASTNode):
    """
    A node that holds a list of other nodes, such as a function.
    """

    MEANING:tuple[str, ...] = ("body",)
    """
    A body is what is in it, in order.
    """

    def __init__(self) -> None:
        """
        Make a node with an empty body.
        """
        super().__init__()

        self.body:list[ASTNode] = []

    def add_node(self, node:ASTNode) -> None:
        """
        Add a node to the end of the body.

        Args:
            node: the node to add
        """
        self.body.append(node)


class ASTFunctionDef(ASTNodeWithBody):
    """
    The definition of a function.
    """

    MEANING:tuple[str, ...] = ("namespace", "name", "isa", "body")
    """
    A function is its full name, its processor if tied to one, and its body.
    """

    def __init__(
        self,
        name:str,
        namespace:str="",
        isa:Optional[str]=None,
    ) -> None:
        """
        Make a definition with an empty body.

        Args:
            name: the function's name
            namespace: the namespace its entry gives it
            isa: the instruction set its entry gives it, or None for none

        Raises:
            ValueError: when the name would not lex as a name
        """
        super().__init__()

        # It has to read back.
        _check_name(name, "a function's name")

        self.name:str = name
        self.namespace:str = namespace
        self.entry_isa:str|None = isa

    def add_node(self, node:ASTNode) -> None:
        """
        Add a statement to the end of the body.

        Args:
            node: an instruction, label, data or call

        Raises:
            TypeError: when the node is not a statement
            ValueError: when a machine level statement has no isa to belong
                        to, or is for another one
        """
        # Only statements stand on their own.
        if (not isinstance(
            node,
            (ASTInstruction, ASTLabel, ASTData, ASTFunctionCall),
        )):
            raise TypeError(f"{type(node).__name__} is not a statement")

        # The machine level is always some one machine's.
        if ((_is_machine_level(node)) and (self.entry_isa is None)):
            raise ValueError(
                f"{self.name} has machine level code, so it needs an isa"
            )

        if (isinstance(node, ASTInstruction)):
            if (node.isa != self.entry_isa):
                raise ValueError(
                    f"{self.name} is {self.entry_isa}, and cannot hold " +
                    f"{node.mnemonic} of {node.isa}"
                )

        super().add_node(node)

    @property
    def isa(self) -> str|None:
        """
        The processor the function is tied to.

        Returns:
            its isa if any of it is at the machine level, or None if all of
            it is portable
        """
        ret:str|None = None

        # One machine level statement ties all of it down.
        for node in self.body:
            if (_is_machine_level(node)):
                ret = self.entry_isa

        return ret


class AST(ASTNodeWithBody):
    """
    The root of a syntax tree: a module, which holds functions.
    """

    def add_node(self, node:ASTNode) -> None:
        """
        Add a function to the end of the module.

        Args:
            node: the function

        Raises:
            TypeError: when the node is not a function
            ValueError: when its namespace is not the module's
        """
        # A module holds functions and nothing else.
        if (not isinstance(node, ASTFunctionDef)):
            raise TypeError(f"{type(node).__name__} is not a function")

        # Text has one namespace to a file, so a module has too.
        if (len(self.body) > 0):
            if (node.namespace != self.body[0].namespace):
                raise ValueError(
                    f"{node.name} is in {node.namespace!r}, and this " +
                    f"module is {self.body[0].namespace!r}"
                )

        super().add_node(node)

def _meaning_of(value:Any) -> Any:
    """
    Boil one field of a node down to what it means.

    Args:
        value: the field's value

    Returns:
        the value, with each node in it replaced by its meaning
    """
    ret:Any = value

    # Only nodes and lists of them have more to them than their value.
    if (isinstance(value, ASTNode)):
        ret = value.meaning()
    elif (isinstance(value, list)):
        meanings:list[Any] = []

        for item in value:
            meanings.append(_meaning_of(item))

        ret = tuple(meanings)
    else:
        ret = value

    return ret

def _nesting_of(value:ASTNode) -> int:
    """
    Count the levels of brackets a value prints with.

    Args:
        value: the value

    Returns:
        the levels, which are none for a number, register or plain name
    """
    ret:int = 0

    # An operand has brackets of its own, and so does a part.
    if (isinstance(value, ASTOperand)):
        deepest:int = 0

        for inner in value.values:
            deepest = max(deepest, _nesting_of(inner))

        ret = deepest + 1
    elif (isinstance(value, ASTReference)):
        if (value.part != Part.ALL):
            ret = 1
    else:
        ret = 0

    return ret

def _is_machine_level(node:ASTNode) -> bool:
    """
    Say whether a statement is at the machine level.

    Args:
        node: the statement

    Returns:
        True for an instruction, label or data
    """
    ret:bool = isinstance(node, (ASTInstruction, ASTLabel, ASTData))

    return ret

def _spell_mnemonic(mnemonic:str) -> str:
    """
    Write a mnemonic as source does.

    Args:
        mnemonic: the manual's name

    Returns:
        the name, with an underscore after it if it could not stand alone
    """
    ret:str = mnemonic

    # "and" is a keyword, so it is written "and_".
    if ((mnemonic != "") and (not lexer.is_name(mnemonic))):
        ret = f"{mnemonic}_"

    return ret

def _check_name(name:str, what:str) -> None:
    """
    Refuse a name that would not lex as one identifier.

    Args:
        name: the name
        what: what it is the name of, for the error

    Raises:
        ValueError: when it would not
    """
    # Anything else would print as text that reads differently, or not at
    # all.
    if (not lexer.is_name(name)):
        raise ValueError(f"{name!r} cannot be {what}")

def _check_text(text:str, what:str) -> None:
    """
    Refuse text that a string could not hold.

    Args:
        text: the text
        what: what it is, for the error

    Raises:
        ValueError: when it is empty or could not be held
    """
    # Strings have no escapes, so some characters have no spelling.
    if (text == ""):
        raise ValueError(f"Nothing cannot be {what}")

    for symbol in (*lexer.STRING_STOPS, *lexer.REFUSED_SYMBOLS):
        if (symbol in text):
            raise ValueError(f"{text!r} cannot be {what}")

def _checked_values(values:list[ASTNode]|None) -> list[ASTNode]:
    """
    Copy a list of operands or values, refusing what cannot be one.

    Args:
        values: the values, or None for none

    Returns:
        a list of the caller's nodes that is the new node's own

    Raises:
        TypeError: when one is not a value node
    """
    ret:list[ASTNode] = []

    # Check each, so that printing cannot fail later on.
    if (values is not None):
        for value in values:
            if (not isinstance(
                value,
                (ASTNumber, ASTRegister, ASTReference, ASTOperand),
            )):
                raise TypeError(f"{value!r} is not a value node")

            ret.append(value)

    return ret
