"""
The syntax tree glorp's parser builds: its one intermediate language.

Both levels are here, and are described in docs/internals/tree-and-passes.md.
A node is plain data. What an instruction is (its encoding and effects) is
its processor's business and is never in the tree.

What a node means is told apart from what is only noted about it. Meaning
is the fields each class lists in MEANING. Everything noted goes in
`annotations`, and throwing all of it away changes no meaning.
"""

import inspect
import re
from enum import Enum
from fractions import Fraction
from typing import (
    Any,
    Optional,
)

from . import lexer

ORIGIN:str = "origin"
"""
The annotation that says where a node came from. It prints as a comment.
"""

SOURCE_ADDRESS:str = "source_address"
"""
The annotation that says where a statement was in the user's copy: the
decoder notes it, and translation gives each node it makes the address of
what it was made from, which layout's source-to-target map is read from.
"""

LINE:str = "line"
"""
The annotation that says which line a statement was read from, for errors.
"""

SPELLING:str = "spelling"
"""
The annotation that keeps how a number was written. It is printed only
while it still says the node's value.
"""

CONSTANT_TYPE:str = "constant_type"
"""
The annotation that says a number is a typed constant's, and its type. The
field it goes in is checked against the type, not only the value.
"""

ARRAY_PLACE:str = "array_place"
"""
The annotation that says a subscript is an element of one of the map's arrays,
and where: a tuple of the array's start (a name with an addend that is every
index known when building), the element's type, and the (index, bytes) of each
index that is only known at run time.
"""

CLASS_STORE:str = "class_store"
"""
The annotation that says a local array is the space of a class by value, and
which class: how long it is is put in where the class's size is known.
"""

CLASS_VALUE:str = "class_value"
"""
The annotation that says a local is the address of a class held by value, and
which class.
"""

CLASS_COPY:str = "class_copy"
"""
The annotation that says an assignment copies a class by value onto another,
and which class.
"""

CLASS_NEW:str = "class_new"
"""
The annotation that says an assignment gives a new class value the values its
fields start with, and which class.
"""

UNTRACEABLE:str = "untraceable"
"""
The annotation that says a call of a method cannot be told which method it
runs, as it is of a class passed in: what to say if it is then called.
"""

PLACE_STRUCT:str = "place_struct"
"""
The annotation that says a place (marked with ARRAY_PLACE) is a whole struct,
given by reference: the struct's full name.
"""

ARRAY_ROW:str = "array_row"
"""
The annotation that says an element of one of the map's arrays (marked with
ARRAY_PLACE) is a row, with fewer indexes than lengths: the lengths that are
left, as a tuple.
"""

ARRAY_WHOLE:str = "array_whole"
"""
The annotation that says a name is a whole array of the map, as an argument:
a tuple of the array's start, the element's type and each length.
"""

PASSED_AS:str = "passed_as"
"""
The annotation that checking puts on the address it writes for what is given
to a function: ("reference" or "value", what), where what is ("array",
element, lengths) or ("scalar", type).
"""

REFERENCE_MARK:str = "&"
"""
What is written before a reference's type, and before the name given to it.
"""

REFERENCE_WORD:str = "reference_of"
"""
The name of the call that `&name` at a call site is in the tree: the variable
itself, given to a parameter whose type is a reference. A name that cannot be
called by hand.
"""

STAR_WORD:str = "star_of"
"""
The name of the call that `*x` is in the tree: on a value, a pointer to it;
on a pointer, the value it points at, a place that may be written to. Which
it is depends on the type of what follows, which checking finds. A name that
cannot be called by hand.
"""

STAR_MARK:str = "*"
"""
What is written before a value to point at it, or before a pointer to reach
what it points at.
"""

ANNOTATED_WORD:str = "Annotated"
"""
What a variable's type is written inside of to say more of it.
"""

ANNOTATE_WORD:str = "annotate"
"""
The decorator that says more of a whole function, struct or class.
"""

POINTER_TYPE:str = "Pointer"
"""
The type of a pointer, written Pointer[UInt8] with the type it points at.
"""

ASM_ROOT:str = "asm"
"""
The word instructions are written under.
"""

REGISTER_ROOT:str = "reg"
"""
The word registers are written under.
"""

ENV_ROOT:str = "env"
"""
What a setting of the build's execution environment is named under, as
env.debug: the project's settings, with the values a build is given.
"""

CONSTANT_WORD:str = "constant"
"""
The decorator that marks a top level assignment as a constant, so that the
build checks it is one.
"""

INLINE_WORD:str = "inline"
"""
The decorator of a function laid out where it is called.
"""

FREE_REGISTERS_WORD:str = "free_registers"
"""
The decorator of a function that does not keep A, X and Y for its caller: it
takes its arguments straight from them and leaves its result in them.
"""

ENV_IF_WORD:str = "env_if"
"""
The decorator of a function kept only when a condition on the environment
holds.
"""

SIZE_WORD:str = "size"
"""
The decorator of a struct that says how many bytes it is, to be checked.
"""

PACK_INTO_WORD:str = "pack_into"
"""
The decorator of a field that puts it in a pad of the struct it is a child
of, as pack_into(spare) or pack_into(spare, 1).
"""

STATIC_WORD:str = "static"
"""
The decorator of whatever belongs to a type itself, not to each instance of
it: `@static` before a constant in a struct.
"""

RESERVED_WORD:str = "reserved"
"""
The decorator of a pad that nothing may be packed into.
"""

PAD_TYPE:str = "Pad"
"""
The type of bytes that hold nothing yet, as Pad(1): a field of a struct that
a child may put its own fields in.
"""

RECEIVER:str = "receiver"
"""
The annotation that says a call is of a method of an element or a field of
an array of classes, as `voices[2].reset()`: the element, as the node that
names it. The call's own name is the method's.
"""

SELF_NAME:str = "self"
"""
What a method's first parameter is called, as a rule.
"""

SUPER_NAME:str = "Super"
"""
The reserved name of the class after the current one, in the order of the
instance's actual type: `Super.foo(self)`.
"""

STRUCT_NAME:re.Pattern[str] = re.compile(r"[A-Z][A-Za-z0-9]*[a-z][A-Za-z0-9]*")
"""
How a struct is named: a capital first, at least one lower case letter so
that it is no constant's name, and no underscore.
"""

QUALIFIED_STRUCT_NAME:re.Pattern[str] = re.compile(
    r"([a-z_][A-Za-z0-9_]*\.)*" + STRUCT_NAME.pattern
)
"""
How a struct is named where it may be of another module, as Python names it:
the module's name, a dot, and the struct's (`audio.Voice`).
"""

FIELD_NAME:re.Pattern[str] = re.compile(r"[a-z][a-z0-9_]*")
"""
How a field is named: lower case, as a variable is.
"""

LABEL_WORD:str = "label"
"""
The word a label is written with.
"""

GOTO_WORD:str = "goto"
"""
The word an unconditional jump to a label is written with.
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

MIRROR_WORD:str = "mirror"
"""
The word for the same place seen through another bank, as
mirror(name, 0x00).
"""

INTEGER_TYPES:tuple[str, ...] = (
    "UInt8", "Int8", "UInt16", "Int16", "UInt32", "Int32",
)
"""
The portable level's types: signed or not, and how many bits.
"""

LOAD_WORD:str = "load"
"""
The call that reads at a computed address, as load(UInt16, address).
"""

STORE_WORD:str = "store"
"""
The call that writes at a computed address, as store(UInt16, address, value).
"""

POINTER_WORD:str = POINTER_TYPE
"""
The call that makes a pointer of an address, as Pointer(UInt8, address): the
type pointed at is said, as the address does not say it. It is the class's
own name, the long form of its constructor. A pointer to a pointer is
Pointer(Pointer, address), or Pointer(Pointer[UInt8], address) where the
inner one is typed.
"""

OLD_POINTER_WORD:str = "to_pointer"
"""
What the long form was first called, still read as Pointer.
"""

UNKNOWN_POINTEE:str = "?"
"""
What a pointer points at, where it is a pointer and no more is said: a type
written Pointer with no brackets.
"""

PUSH_WORD:str = "stack_push"
"""
The call that puts a value on the processor's stack, as
stack_push(UInt16, value). The stack is the machine's own, so only a machine
that has one lowers it.
"""

PULL_WORD:str = "stack_pull"
"""
The call that takes a value of a type off the processor's stack, as
stack_pull(UInt16): the last that was pushed, which is dropped when the call
stands alone.
"""

ACCESS_WORDS:tuple[str, ...] = (
    LOAD_WORD, STORE_WORD, POINTER_WORD, PUSH_WORD, PULL_WORD,
)
"""
The calls that take a type as their first argument.
"""

CHAR_TYPE:str = "Char"
"""
The type of one character of text.
"""

TEXT_TYPES:tuple[str, ...] = ("Str", CHAR_TYPE)
"""
The types of text: a string, and a string of one character.
"""

BOOL_TYPE:str = "Bool"
"""
The type of true or false.
"""

CONSTANT_TYPES:tuple[str, ...] = (*INTEGER_TYPES, BOOL_TYPE, *TEXT_TYPES)
"""
The types a constant may say it is.
"""

FIXED_TYPE:re.Pattern[str] = re.compile(r"(U?Fixed)(8|16|32)F([1-9][0-9]*)")
"""
How a fixed-point type is spelled: Fixed or UFixed, its width, then "F" and
how many of its bits are fraction, as UFixed16F8.
"""

OLD_TYPES:tuple[str, ...] = (
    "u8", "s8", "u16", "s16", "u32", "s32", "bool", "str", "char",
)
"""
How the types were spelled before they took a capital.
"""

SHORT_TYPE:re.Pattern[str] = re.compile(r"([USus])(8|16|32)")
"""
How an integer type was spelled before it took its long name.
"""

OLD_FIXED:re.Pattern[str] = re.compile(r"([USus])(8|16|32)[Ff]([1-9][0-9]*)")
"""
How a fixed-point type was spelled before it took its long name.
"""

TRUTHS:dict[str, int] = {"True": 1, "False": 0}
"""
How true and false are written, and the number each is.
"""

TEXT_FORMATS:tuple[str, ...] = ("ascii",)
"""
The formats of data that hold text, each named by its encoding.
"""

DEEPEST_EXPRESSION:int = 64
"""
How deep an expression may be, operators in a row counted. What walks one
goes a few calls deeper for each, and Python's stack is about a thousand.
"""

DEEPEST_BLOCKS:int = 64
"""
How deep blocks may be, each elif counting as one.
"""


class Operator(Enum):
    """
    The portable level's operators, each by how it is written.
    """

    OR = "or"
    AND = "and"
    NOT = "not"
    EQUAL = "=="
    NOT_EQUAL = "!="
    LESS = "<"
    LESS_EQUAL = "<="
    GREATER = ">"
    GREATER_EQUAL = ">="
    BIT_OR = "|"
    BIT_XOR = "^"
    BIT_AND = "&"
    SHIFT_LEFT = "<<"
    SHIFT_RIGHT = ">>"
    ADD = "+"
    SUBTRACT = "-"
    MULTIPLY = "*"
    DIVIDE = "/"
    MODULO = "%"
    INVERT = "~"


COMPARISONS:frozenset[Operator] = frozenset((
    Operator.EQUAL,
    Operator.NOT_EQUAL,
    Operator.LESS,
    Operator.LESS_EQUAL,
    Operator.GREATER,
    Operator.GREATER_EQUAL,
))
"""
The operators that compare.
"""

ARITHMETIC:frozenset[Operator] = frozenset((
    Operator.ADD,
    Operator.SUBTRACT,
    Operator.BIT_OR,
    Operator.BIT_XOR,
    Operator.BIT_AND,
    Operator.SHIFT_LEFT,
    Operator.SHIFT_RIGHT,
    Operator.MULTIPLY,
    Operator.DIVIDE,
    Operator.MODULO,
))
"""
The operators an operand's value may use, worked out when building.
"""

WORKED_OUT_UNARY:frozenset[Operator] = frozenset((
    Operator.INVERT,
    Operator.SUBTRACT,
))
"""
The operators an operand's value may have before it: ~ and -.
"""

BINARY_BINDING:dict[Operator, int] = {
    Operator.OR:            1,
    Operator.AND:           2,
    Operator.EQUAL:         4,
    Operator.NOT_EQUAL:     4,
    Operator.LESS:          4,
    Operator.LESS_EQUAL:    4,
    Operator.GREATER:       4,
    Operator.GREATER_EQUAL: 4,
    Operator.BIT_OR:        5,
    Operator.BIT_XOR:       6,
    Operator.BIT_AND:       7,
    Operator.SHIFT_LEFT:    8,
    Operator.SHIFT_RIGHT:   8,
    Operator.ADD:           9,
    Operator.SUBTRACT:      9,
    Operator.MULTIPLY:      10,
    Operator.DIVIDE:        10,
    Operator.MODULO:        10,
}
"""
How tightly each operator between two values binds. It is Python's order,
and more is tighter.
"""

UNARY_BINDING:dict[Operator, int] = {
    Operator.NOT:      3,
    Operator.SUBTRACT: 11,
    Operator.INVERT:   11,
}
"""
How tightly each operator before one value binds.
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


class ASTDecimal(ASTNode):
    """
    A number with a fraction written out, as 1.5. It is worked out exactly,
    for a constant of a fixed-point type.
    """

    MEANING:tuple[str, ...] = ("value",)
    """
    A number with a fraction is its value, exactly.
    """

    def __init__(self, value:Fraction) -> None:
        """
        Make a number with a fraction.

        Args:
            value: the number, exactly

        Raises:
            ValueError: when it has no end in decimal, so cannot be written
        """
        super().__init__()

        exact:Fraction = Fraction(value)
        bottom:int = exact.denominator

        # Only 2s and 5s under it make it end, as 10 is made of them.
        for factor in (2, 5):
            while (bottom % factor == 0):
                bottom //= factor

        if (bottom != 1):
            raise ValueError(f"{exact} has no end in decimal")

        self.value:Fraction = exact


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

    MEANING:tuple[str, ...] = ("name", "addend", "part", "mirror")
    """
    A reference is the name as written, how far past it, which part, and
    the bank it is seen through when not its own.
    """

    def __init__(
        self,
        name:str,
        addend:int=0,
        part:Part=Part.ALL,
        mirror:int|None=None,
    ) -> None:
        """
        Make a reference.

        Args:
            name: the name as source writes it, such as "game.counter"
            addend: how far past the name, taken before the part is
            part: which part of the sum is meant
            mirror: the bank the sum is seen through, which the machine
                    has to show the same place in, or None for its own

        Raises:
            ValueError: when the name could not be written
        """
        super().__init__()

        # What kind of name is allowed depends on the kind of reference.
        self._check(name)

        self.name:str = name
        self.addend:int = addend
        self.part:Part = part
        self.mirror:int|None = mirror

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


class ASTList(ASTNode):
    """
    The elements of an array written out, as [0, 1, 2, 3]. An element may be
    a list too, for an array of arrays.
    """

    MEANING:tuple[str, ...] = ("elements",)
    """
    A list is its elements, in order.
    """

    def __init__(self, elements:list[ASTNode]) -> None:
        """
        Make a list.

        Args:
            elements: what is in it, in order: expressions, or lists

        Raises:
            TypeError: when an element is no expression
            ValueError: when it is empty
        """
        super().__init__()

        if (len(elements) == 0):
            raise ValueError("A list has at least one element")

        for element in elements:
            # What is worked out when building may name a place and add to it.
            if (not _is_written(element)):
                _check_written(element)

        self.elements:list[ASTNode] = list(elements)


def _array_name(node:ASTNode) -> str:
    """
    Find the name of the array under a chain of subscripts and fields.

    Args:
        node: a subscript or a member

    Returns:
        the array's name
    """
    root:ASTNode = node

    while (isinstance(root, (ASTSubscript, ASTMember))):
        root = root.base

    ret:str = root.name

    return ret


class ASTSubscript(ASTNode):
    """
    One element of an array: a name or another subscript, and an index in
    brackets, as `table[3]` or `grid[row][column]`.
    """

    MEANING:tuple[str, ...] = ("base", "index")
    """
    A subscript is what it is of and which element.
    """

    def __init__(self, base:ASTNode, index:ASTNode) -> None:
        """
        Make a subscript.

        Args:
            base: the array: a name, or a subscript of an array of arrays
            index: which element, from 0

        Raises:
            TypeError: when the base is neither, or the index is no
                       expression
            ValueError: when it would nest too deep
        """
        super().__init__()

        if (not isinstance(base, (ASTReference, ASTSubscript, ASTMember))):
            raise TypeError(
                f"{type(base).__name__} is no array: only a name is " +
                "subscripted"
            )

        if (isinstance(base, ASTReference)):
            _check_name_only(base)

        # What is worked out when building may name a place and add to it.
        if (not _is_worked_out(index)):
            _check_expression(index)

        self.base:ASTNode = base
        self.index:ASTNode = index
        self.depth:int = _depth_over([index]) + 1

    @property
    def name(self) -> str:
        """
        The name of the array, under all its subscripts.

        Returns:
            the name
        """
        ret:str = _array_name(self)

        return ret


class ASTMember(ASTNode):
    """
    A field of an element of an array of structs, as `channels[2].duty`.
    """

    MEANING:tuple[str, ...] = ("base", "member")
    """
    A member is what it is of and the field's name.
    """

    def __init__(self, base:ASTNode, member:str) -> None:
        """
        Make a member.

        Args:
            base: the element: a subscript, or another member
            member: the field's name

        Raises:
            TypeError: when the base is neither
            ValueError: when the field's name could not be one
        """
        super().__init__()

        if (not isinstance(base, (ASTSubscript, ASTMember))):
            raise TypeError(
                f"{type(base).__name__} has no fields written like that: " +
                "only an element of an array of structs does"
            )

        _check_name(member, "a field")

        self.base:ASTNode = base
        self.member:str = member
        self.depth:int = _depth_over([base]) + 1

    @property
    def name(self) -> str:
        """
        The name of the array, under all its indexes and fields.

        Returns:
            the name
        """
        ret:str = _array_name(self)

        return ret


class ASTLabelReference(ASTReference):
    """
    A use of one of the function's own labels, written as its name.
    """

    def _check(self, name:str) -> None:
        """
        Refuse a name that would not read back as a label.

        Args:
            name: the label's name

        Raises:
            ValueError: when it would not
        """
        # A label is a name, as a name of its own function.
        _check_name(name, "a label")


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
    A call: a statement, or a value where what is called gives one.

    A conversion and a load or store at a computed address are calls by
    name too (see docs/internals/tree-and-passes.md).
    """

    MEANING:tuple[str, ...] = ("reference", "arguments", "type")
    """
    A call is what it calls and what with, and the type a load or store is
    of.
    """

    def __init__(
        self,
        reference:ASTReference,
        arguments:Optional[list[ASTNode]]=None,
        type_:str|None=None,
    ) -> None:
        """
        Make a call.

        Args:
            reference: what is called
            arguments: the expressions given, in order
            type_: for a load or a store, the type it is of, which is written
                   as the call's first argument and is no expression

        Raises:
            TypeError: when an argument is no expression
            ValueError: when the reference is not a plain name or is a
                        word that makes another statement, or it would
                        nest too deep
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

        # The node keeps a list of its own.
        given:list[ASTNode] = []

        if (arguments is not None):
            given.extend(arguments)

        is_access:bool = (reference.name in ACCESS_WORDS)

        if ((is_access) and (type_ is None)):
            raise ValueError(
                f"{reference.name} is given a type first, as " +
                f"{reference.name}(UInt16, address)"
            )

        if ((not is_access) and (type_ is not None)):
            raise ValueError(
                f"{reference.name} is given no type: only " +
                f"{', '.join(ACCESS_WORDS)} are"
            )

        if (
            (type_ is not None) and
            (type_ not in INTEGER_TYPES) and
            (not _is_pointee(type_, reference.name == POINTER_WORD))
        ):
            raise ValueError(
                f"{type_!r} is no type to {reference.name}. They are " +
                ", ".join(INTEGER_TYPES)
            )

        self.reference:ASTReference = reference
        self.arguments:list[ASTNode] = given
        self.type:str|None = type_

        # A charset's name called on one text is looked up when building.
        is_lookup:bool = (
            (reference.name[:1].isupper()) and
            (len(given) == 1) and
            (isinstance(given[0], ASTText))
        )
        # Text as a whole argument is a Char's, or a lookup's.
        worked:list[ASTNode] = [
            argument for argument in given
            if (not isinstance(argument, ASTText))
        ]
        self.depth:int = 1 if (is_lookup) else _depth_over(worked)

        for argument in worked:
            if (not is_lookup):
                _check_expression(argument)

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


class ASTUnaryOperation(ASTNode):
    """
    An operator before one value.
    """

    MEANING:tuple[str, ...] = ("operator", "operand")
    """
    It is the operator and the value.
    """

    def __init__(self, operator:Operator, operand:ASTNode) -> None:
        """
        Make one.

        Args:
            operator: the operator
            operand: the value

        Raises:
            TypeError: when the value is no expression
            ValueError: when the operator does not go before one value, or
                        it would nest too deep
        """
        super().__init__()

        if (operator not in UNARY_BINDING):
            raise ValueError(f"{operator.value} needs a value each side")

        self.operator:Operator = operator
        self.operand:ASTNode = operand
        self.depth:int = _depth_over([operand])


class ASTBinaryOperation(ASTNode):
    """
    An operator between two values, or two conditions.
    """

    MEANING:tuple[str, ...] = ("operator", "left", "right")
    """
    It is the operator and the two, in order.
    """

    def __init__(
        self,
        operator:Operator,
        left:ASTNode,
        right:ASTNode,
    ) -> None:
        """
        Make one.

        Args:
            operator: the operator
            left: what is before it, which is worked out first
            right: what is after it

        Raises:
            TypeError: when either is no expression
            ValueError: when the operator does not go between two, or it
                        would nest too deep
        """
        super().__init__()

        if (operator not in BINARY_BINDING):
            raise ValueError(f"{operator.value} takes one value")

        self.operator:Operator = operator
        self.left:ASTNode = left
        self.right:ASTNode = right
        # Text is no term of arithmetic, but a Char can be compared with it.
        self.depth:int = _depth_over([
            child for child in (left, right)
            if (not _is_compared_text(operator, child))
        ])


class ASTAssignment(ASTNode):
    """
    A value put in a local or in one of the map's variables.
    """

    MEANING:tuple[str, ...] = ("target", "type", "value", "annotated")
    """
    It is where, the type if it says one, and what.
    """

    def __init__(
        self,
        target:ASTReference|ASTSubscript|ASTMember,
        value:ASTNode,
        type_:Optional[str]=None,
    ) -> None:
        """
        Make one.

        Args:
            target: the name assigned
            value: the expression
            type_: the local's type, where this declares one

        Raises:
            TypeError: when the value is no expression
            ValueError: when the target is not a plain name, or the type
                        is not one
        """
        super().__init__()

        if (isinstance(target, (ASTSubscript, ASTMember, ASTFunctionCall))):
            if (type_ is not None):
                raise ValueError("An element is not declared: it has no type")

            if (
                (isinstance(target, ASTFunctionCall)) and
                (target.name != STAR_WORD)
            ):
                raise TypeError("A call is not a place to put a value")

            _check_expression(target)
        else:
            _check_plain(target)

        _check_written(value)

        if (type_ is not None):
            # A local may also be one of these by itself, which is held as
            # an integer. A parameter and a result may not.
            if ((not is_held_type(type_)) and (not is_struct_type(type_))):
                _check_type(type_)

            # Only a local is declared, and a local has no namespace.
            if ("." in target.name):
                raise ValueError(
                    f"{target.name} is not a local, so it has no type to " +
                    "declare: the map says it"
                )

            _check_local(target.name)

        self.target:ASTReference|ASTSubscript|ASTMember = target
        self.type:str|None = type_
        self.value:ASTNode = value
        self.annotated:tuple[str, ...] = ()


class ASTReturn(ASTNode):
    """
    The end of a function, with its result if it has one.
    """

    MEANING:tuple[str, ...] = ("value",)
    """
    It is what is given back.
    """

    def __init__(self, value:Optional[ASTNode]=None) -> None:
        """
        Make one.

        Args:
            value: the result, or None for none

        Raises:
            TypeError: when the value is no expression
        """
        super().__init__()

        if ((value is not None) and (not isinstance(value, ASTText))):
            _check_expression(value)

        self.value:ASTNode|None = value


class ASTParameter(ASTNode):
    """
    One of a function's parameters.
    """

    MEANING:tuple[str, ...] = ("name", "type", "annotated")
    """
    It is its name, and its type where the text says it.
    """

    def __init__(self, name:str, type_:Optional[str]=None) -> None:
        """
        Make one.

        Args:
            name: its name
            type_: its type, or None for what the entry says

        Raises:
            ValueError: when the name or the type cannot be one
        """
        super().__init__()

        _check_name(name, "a parameter")
        _check_local(name)

        if (type_ is not None):
            # A reference is a parameter's type and no other's. A struct is
            # one of its own, which the portable level takes by reference.
            held:str = type_.removeprefix(REFERENCE_MARK)

            if (
                ((not is_struct_type(held)) or
                 (pointer_to(held) is not None)) and
                # One of these is a value, and no reference is made to it.
                (not is_held_type(type_))
            ):
                _check_type(held)

        self.name:str = name
        self.type:str|None = type_
        self.annotated:tuple[str, ...] = ()


class ASTText(ASTNode):
    """
    Text: in data of a text format, or a constant of type str or char.
    """

    MEANING:tuple[str, ...] = ("text",)
    """
    Text is its characters. Its bytes are its data's encoding's.
    """

    def __init__(self, text:str) -> None:
        """
        Make text.

        Args:
            text: its characters

        Raises:
            ValueError: when a string could not hold it
        """
        super().__init__()

        _check_text(text, "text")

        self.text:str = text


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
            ValueError: when it is not a name
        """
        super().__init__()

        # It is written as a name after the word label.
        _check_name(name, "a label")
        self.name:str = name


class ASTBranch(ASTNode):
    """
    A jump to a label of the function when a condition holds, as one
    instruction of the processor: `if flags.zero: goto done`.

    It is at the machine level: layout turns it into the processor's own
    branch for that condition, and the decoder writes one for each branch it
    reads. The condition is only what the instruction tests, as a flag or
    two registers; which instruction set that flag is not said.
    """

    MEANING:tuple[str, ...] = ("condition", "target")
    """
    A branch is its condition and the label it goes to.
    """

    SHAPES:tuple[re.Pattern[str], ...] = (
        re.compile(r"(not )?flags\.[a-z_]+"),
        re.compile(r"reg\.[a-z0-9_]+ (==|!=) reg\.[a-z0-9_]+"),
    )
    """
    What a condition is written as: a flag set or clear, or two registers
    equal or not.
    """

    def __init__(self, condition:str, target:ASTNode) -> None:
        """
        Make a branch.

        Args:
            condition: what it tests, as `flags.zero`, `not flags.carry` or
                       `reg.t1 == reg.zero`
            target: the label, as a reference to it

        Raises:
            TypeError: when the target is not a reference to a label
            ValueError: when the condition is not written so
        """
        super().__init__()

        if (not isinstance(target, ASTLabelReference)):
            raise TypeError(
                f"A branch goes to a label, not a {type(target).__name__}"
            )

        if (not any(shape.fullmatch(condition) for shape in self.SHAPES)):
            raise ValueError(
                f"{condition!r} is no condition of a branch: it is a flag " +
                "(flags.zero, not flags.carry) or two registers " +
                "(reg.a == reg.b)"
            )

        self.condition:str = condition
        self.target:ASTLabelReference = target


class ASTCompareBranch(ASTNode):
    """
    A jump to a label of the function when a register compares so with an
    operand, as two instructions of the processor: its compare, then the
    branch that reads what the compare set. `if reg.a >= imm8(5): goto top`.

    It is at the machine level. The relations are unsigned, which is what the
    carry says after a compare: ==, !=, < and >=, and > and <= made of them.
    Layout gives the compare and the branch; the decoder writes one where a compare is directly
    followed by a branch on what it sets, so nothing between could change it.
    """

    MEANING:tuple[str, ...] = ("register", "operator", "operand", "target")
    """
    A compare and branch is the register, how it compares, what it is
    compared with and the label it goes to.
    """

    OPERATORS:tuple[str, ...] = ("==", "!=", "<", ">=", ">", "<=")
    """
    How a register may compare. A compare decides the first four with one
    branch; layout makes the last two of them, which are not the processor's.
    """

    def __init__(
        self,
        register:str,
        operator:str,
        operand:ASTNode,
        target:ASTNode,
    ) -> None:
        """
        Make a compare and branch.

        Args:
            register: the register, as `a`
            operator: ==, !=, < or >=
            operand: what it is compared with, an operand
            target: the label, as a reference to it

        Raises:
            TypeError: when the operand is not an operand, or the target not
                       a reference to a label
            ValueError: when the operator is not one of those
        """
        super().__init__()

        if (not isinstance(operand, ASTOperand)):
            raise TypeError(
                f"A register is compared with an operand, not a " +
                type(operand).__name__
            )

        if (not isinstance(target, ASTLabelReference)):
            raise TypeError(
                f"A branch goes to a label, not a {type(target).__name__}"
            )

        if (operator not in self.OPERATORS):
            raise ValueError(
                f"{operator!r} is no way to compare: " +
                ", ".join(self.OPERATORS)
            )

        self.register:str = register
        self.operator:str = operator
        self.operand:ASTNode = operand
        self.target:ASTLabelReference = target


class ASTRegisterOperation(ASTNode):
    """
    A register set to another worked on by an operand, as the instructions
    of the processor that do it: `reg.a = reg.a + 5`, or on a processor with
    three registers to an instruction `reg.t0 = reg.t1 + reg.t2`. It is the
    machine's own add, subtract, and, or, exclusive or and shift by a
    number, written as the sum it is, with what the instructions do about the
    carry left out: an add is made with the carry cleared first, and a
    subtract with it set.

    It is at the machine level. Layout gives the instructions, and the
    decoder writes one where those instructions are exactly what layout would
    give back, so that nothing is lost by it.

    A constant is the number, as portable code writes it. How wide it is, as
    `imm8` or `imm16`, is for lowering to choose from what the state says of
    the register. Anything else is an operand of the processor, such as
    `absolute(0x1234)`.
    """

    MEANING:tuple[str, ...] = ("register", "source", "operator", "operand")
    """
    An operation is the register that is set, the one that is worked on, what
    is done and what it is done with.
    """

    OPERATORS:tuple[str, ...] = ("+", "-", "&", "|", "^", "<<", ">>")
    """
    What may be done: add, subtract, and, or, exclusive or, and a shift left
    or right by a number.
    """

    def __init__(
        self,
        register:str,
        operator:str,
        operand:ASTNode,
        source:str|None=None,
    ) -> None:
        """
        Make an operation.

        Args:
            register: the register that is set, as `a`
            operator: +, -, &, |, ^, << or >>
            operand: what it is worked with, a number, a register or an
                     operand
            source: the register that is worked on, or None for the same one

        Raises:
            TypeError: when the operand is none of those
            ValueError: when the operator is not one of those
        """
        super().__init__()

        if (not isinstance(operand, (ASTNumber, ASTOperand, ASTRegister))):
            raise TypeError(
                f"A register is worked with a number, register or operand, " +
                "not a " +
                type(operand).__name__
            )

        if (operator not in self.OPERATORS):
            raise ValueError(
                f"{operator!r} is no operation of a register: " +
                ", ".join(self.OPERATORS)
            )

        self.register:str = register
        self.source:str = register if (source is None) else source
        self.operator:str = operator
        self.operand:ASTNode = operand


class ASTGoto(ASTNode):
    """
    An unconditional jump to a label of the function, whichever instruction
    the processor does it with.

    It is at the machine level: layout turns it into the processor's jump,
    the short one where the label is near enough, and the decoder writes one
    where a jump is exactly what layout would give back.
    """

    MEANING:tuple[str, ...] = ("target",)
    """
    A goto is the label it goes to.
    """

    def __init__(self, target:ASTNode) -> None:
        """
        Make a goto.

        Args:
            target: the label, as a reference to it

        Raises:
            TypeError: when it is not a reference to a label
        """
        super().__init__()

        if (not isinstance(target, ASTLabelReference)):
            raise TypeError(
                f"A goto goes to a label, not a {type(target).__name__}"
            )

        self.target:ASTLabelReference = target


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
            format_: how to read it, in the words of docs/reference/files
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

        # Registers and operands only mean something to an instruction,
        # and text only to data that has an encoding.
        for value in written:
            is_text:bool = (
                (isinstance(value, ASTText)) and
                ((format_ in TEXT_FORMATS) or (format_[:1].isupper()))
            )

            if ((not _is_worked_out(value)) and (not is_text)):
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


class ASTIf(ASTNodeWithBody):
    """
    A condition, what to do if it holds and what to do if not.

    An elif is an if by itself in what to do if not.
    """

    MEANING:tuple[str, ...] = ("condition", "body", "otherwise")
    """
    It is the condition and the two blocks.
    """

    def __init__(self, condition:ASTNode) -> None:
        """
        Make one with both blocks empty.

        Args:
            condition: the condition

        Raises:
            TypeError: when it is no expression
        """
        super().__init__()

        _check_expression(condition)
        self.condition:ASTNode = condition
        self.otherwise:list[ASTNode] = []

    def add_node(self, node:ASTNode) -> None:
        """
        Add a statement to what is done when the condition holds.

        Args:
            node: the statement

        Raises:
            TypeError: when it is no statement
        """
        _check_statement(node)
        super().add_node(node)

    def add_otherwise(self, node:ASTNode) -> None:
        """
        Add a statement to what is done when it does not.

        Args:
            node: the statement

        Raises:
            TypeError: when it is no statement
        """
        _check_statement(node)
        self.otherwise.append(node)


class ASTWhile(ASTNodeWithBody):
    """
    What is done again for as long as a condition holds.
    """

    MEANING:tuple[str, ...] = ("condition", "body")
    """
    It is the condition and the block.
    """

    def __init__(self, condition:ASTNode) -> None:
        """
        Make one with an empty block.

        Args:
            condition: the condition

        Raises:
            TypeError: when it is no expression
        """
        super().__init__()

        _check_expression(condition)
        self.condition:ASTNode = condition

    def add_node(self, node:ASTNode) -> None:
        """
        Add a statement to the block.

        Args:
            node: the statement

        Raises:
            TypeError: when it is no statement
        """
        _check_statement(node)
        super().add_node(node)


class ASTLoop(ASTWhile):
    """
    A loop at the machine level: its block is done again for as long as a
    test of flags, registers or a compare holds.
    `while reg.a < imm8(5):`, with machine statements in it.

    Layout writes it as the test at the top, branching out when it does not
    hold, then the block, then a jump back. The decoder writes one where a
    function has exactly that shape and nothing else uses the loop's labels.
    """

    MEANING:tuple[str, ...] = ("test", "body")
    """
    A loop is its test and the block.
    """

    TARGET:str = "loop"
    """
    The label the test is made with, which it has no use for.
    """

    def __init__(self, test:ASTNode) -> None:
        """
        Make one with an empty block.

        Args:
            test: a branch or a compare and branch, whose condition is what
                  must hold to go round; its label is not used

        Raises:
            TypeError: when it is neither
        """
        super().__init__(ASTNumber(1))

        if (not isinstance(test, (ASTBranch, ASTCompareBranch))):
            raise TypeError(
                "A loop is tested by a branch or a compare and branch, not " +
                f"a {type(test).__name__}"
            )

        self.test:ASTNode = test


class ASTDoWhile(ASTWhile):
    """
    A block done once, and again for as long as a condition holds:
    `do while (condition):` and the block.

    It is a while that tests at the bottom, so its block runs at least once.
    Its condition is read as a while's is.
    """

    MEANING:tuple[str, ...] = ("condition", "body")
    """
    It is the condition for going round and the block.
    """


class ASTFunctionDef(ASTNodeWithBody):
    """
    The definition of a function.
    """

    MEANING:tuple[str, ...] = (
        "namespace",
        "name",
        "parameters",
        "result",
        "isa",
        "inline",
        "free_registers",
        "env_if",
        "annotated",
        "result_annotated",
        "body",
    )
    """
    A function is its full name, its signature as written, its processor
    if tied to one, its decorators, and its body.
    """

    def __init__(
        self,
        name:str,
        namespace:str="",
        isa:Optional[str]=None,
        parameters:Optional[list[ASTParameter]]=None,
        result:Optional[str]=None,
        inline:bool=False,
        env_if:Optional[ASTNode]=None,
        free_registers:bool=False,
    ) -> None:
        """
        Make a definition with an empty body.

        Args:
            name: the function's name
            namespace: the namespace its entry gives it
            isa: the instruction set its entry gives it, or None for none
            parameters: its parameters, in order
            result: the type of what it gives back, where the text says it
            inline: whether it is laid out where it is called
            env_if: the condition on the environment it is kept on, or None
                    to keep it always
            free_registers: whether it leaves A, X and Y as it likes

        Raises:
            TypeError: when the condition is no expression
            ValueError: when the name would not lex as a name, a parameter
                        is there twice, or the result is no type
        """
        super().__init__()

        # It has to read back.
        _check_name(name, "a function's name")

        given:list[ASTParameter] = []
        seen:set[str] = set()

        if (parameters is not None):
            given.extend(parameters)

        for parameter in given:
            if (parameter.name in seen):
                raise ValueError(f"{name} has {parameter.name} twice")

            seen.add(parameter.name)

        if (
            (result is not None) and
            (not is_held_type(result)) and
            # A class by value is made a place of before it is checked.
            (not is_struct_type(result))
        ):
            _check_type(result)

        if (env_if is not None):
            _check_expression(env_if)

        self.name:str = name
        self.namespace:str = namespace
        self.entry_isa:str|None = isa
        self.parameters:list[ASTParameter] = given
        self.result:str|None = result
        self.inline:bool = inline
        self.free_registers:bool = free_registers
        self.env_if:ASTNode|None = env_if
        self.annotated:tuple[str, ...] = ()
        self.result_annotated:tuple[str, ...] = ()
        self.doc:str|None = None

    def set_doc(self, text:str|None) -> None:
        """
        Say what the function is, in a doc comment. It is not part of what
        the function means, as a change to it changes no code.

        Args:
            text: the doc comment's text, or None for none

        Raises:
            ValueError: when it would not read back, as `cleaned_doc` says
        """
        self.doc = None

        if (text is not None):
            self.doc = cleaned_doc(text)

    def add_node(self, node:ASTNode) -> None:
        """
        Add a statement to the end of the body.

        Args:
            node: any statement, with whatever blocks it has

        Raises:
            TypeError: when the node is not a statement
            ValueError: when a machine level statement in it has no isa to
                        belong to or is for another one, or blocks in it
                        nest too deep
        """
        # Only statements stand on their own.
        _check_statement(node)

        for inner in statements_in([node]):
            # The machine level is always some one machine's.
            if ((_is_machine_level(inner)) and (self.entry_isa is None)):
                raise ValueError(
                    f"{self.name} has machine level code, so it needs an isa"
                )

            if (isinstance(inner, ASTInstruction)):
                if (inner.isa != self.entry_isa):
                    raise ValueError(
                        f"{self.name} is {self.entry_isa}, and cannot hold " +
                        f"{inner.mnemonic} of {inner.isa}"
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
        for node in statements_in(self.body):
            if (_is_machine_level(node)):
                ret = self.entry_isa

        return ret

    @property
    def needs_lowering(self) -> bool:
        """
        Say whether any of it is at the portable level.

        A body with nothing in it is portable: it does nothing and returns.

        Returns:
            True when it has to be lowered before layout
        """
        ret:bool = (len(self.body) == 0)

        for node in statements_in(self.body):
            if (not _is_machine_level(node)):
                ret = True

        return ret


class ASTImport(ASTNode):
    """
    An import at the top of a module: of a module, or of names in one.
    """

    MEANING:tuple[str, ...] = ("module", "level", "names", "alias")
    """
    An import is what it names and how it renames it.
    """

    def __init__(
        self,
        module:str,
        level:int=0,
        names:Optional[list[tuple[str, str|None]]]=None,
        alias:Optional[str]=None,
    ) -> None:
        """
        Make an import.

        Args:
            module: the module's name with dots, empty for "from . import"
            level: how many dots it starts with: 0 for an absolute import
            names: each name taken from it and what it is renamed, or None
                   for an import of the module itself
            alias: what the module itself is renamed, or None

        Raises:
            ValueError: when it names nothing, or renames both ways
        """
        super().__init__()

        if ((module == "") and (level == 0)):
            raise ValueError("An import names a module")

        if ((names is not None) and (alias is not None)):
            raise ValueError("A from import renames each name, not the module")

        if ((names is None) and (level > 0)):
            raise ValueError(
                "A relative import is written from . import name"
            )

        self.module:str = module
        self.level:int = level
        self.names:list[tuple[str, str|None]]|None = names
        self.alias:str|None = alias


CONSTANT_NAME:re.Pattern[str] = re.compile(r"[A-Z][A-Z0-9_]*")
"""
How a constant's name is spelled: upper case, as Python spells one.
"""


class ASTConstant(ASTNode):
    """
    A constant: a name at the top of a module for a number worked out when
    building.
    """

    MEANING:tuple[str, ...] = ("name", "type", "value", "annotated")
    """
    A constant is its name, its annotations, its type if it says one, and its value. Whether
    it is marked @constant() changes what is checked, not what it is.
    """

    def __init__(
        self,
        name:str,
        value:ASTNode,
        type_:Optional[str]=None,
        marked:bool=False,
    ) -> None:
        """
        Make a constant.

        Args:
            name: its name, in upper case
            value: what it is worked out of: numbers and other constants,
                   or text
            type_: its type, or None to take the type of where it is used
            marked: whether it is written @constant(), which says the author
                    means it to be one, so that it is refused if it is not

        Raises:
            TypeError: when the value is not arithmetic on numbers and names
            ValueError: when the name is not upper case, the type is not
                        one, or a name in the value is a label's or a part
        """
        super().__init__()

        if ((marked) and (CONSTANT_NAME.fullmatch(name) is None)):
            raise ValueError(
                f"{name} is marked @{CONSTANT_WORD}(), and a constant's " +
                "name is in all upper case"
            )

        if (CONSTANT_NAME.fullmatch(name) is None):
            raise ValueError(
                f"{name} is a constant, and a constant's name is in upper " +
                "case"
            )

        if (not _is_written(value)):
            raise TypeError(
                f"{name} is {type(value).__name__}: a constant is worked " +
                "out of numbers and other constants, or is text"
            )

        _check_constant_terms(name, value, marked)

        # An array of a class may be a charset's, which the constants pass
        # knows and this cannot.
        if (
            (type_ is not None) and
            (not is_constant_type(type_)) and
            (not _is_array_of_class(type_))
        ):
            raise ValueError(
                f"{type_!r} is no type of constant. They are " +
                ", ".join(CONSTANT_TYPES) + ", and fixed point, as UFixed16F8"
            )

        self.name:str = name
        self.value:ASTNode = value
        self.type:str|None = type_
        self.marked:bool = marked
        self.annotated:tuple[str, ...] = ()


class ASTVariable(ASTNode):
    """
    A variable of a module: storage that glorp puts in free RAM.
    """

    MEANING:tuple[str, ...] = ("name", "type", "value", "annotated")
    """
    A variable is its name, its type, the value it starts with and its
    annotations, which say what it needs of the memory it is in.
    """

    def __init__(
        self,
        name:str,
        type_:str,
        value:Optional[ASTNode]=None,
        annotated:tuple[str, ...]=(),
    ) -> None:
        """
        Make a variable.

        Args:
            name: its name
            type_: its type
            value: what it starts with, or None for nothing
            annotated: the words of its annotations, as zero_page

        Raises:
            TypeError: when the value is not arithmetic on numbers and names
        """
        super().__init__()

        if ((value is not None) and (not _is_written(value))):
            raise TypeError(
                f"{name} is {type(value).__name__}: a variable starts with " +
                "numbers, constants or text"
            )

        self.name:str = name
        self.type:str = type_
        self.value:ASTNode|None = value
        self.annotated:tuple[str, ...] = annotated


class ASTField(ASTNode):
    """
    A field of a struct: a name, a type, and where it is meant to go.
    """

    MEANING:tuple[str, ...] = (
        "name",
        "type",
        "length",
        "default",
        "pack_into",
        "offset",
        "reserved",
        "dims",
        "annotated",
    )
    """
    A field is its name, type, the length of a pad, its starting value, the
    pad it is packed into and how far in, and whether it is reserved. Its
    doc comment is not part of what it means.
    """

    def __init__(
        self,
        name:str,
        type_:str,
        default:ASTNode|None=None,
        length:ASTNode|None=None,
        pack_into:str|None=None,
        offset:ASTNode|None=None,
        reserved:bool=False,
        dims:Optional[list[ASTNode|None]]=None,
    ) -> None:
        """
        Make a field.

        Args:
            name: its name, in lower case
            type_: an integer, bool, char or fixed-point type, or Pad
            default: the value it starts as, worked out when building, or
                     None for none
            length: how many bytes of Pad, worked out when building; only
                    a Pad has one
            pack_into: the name of the pad it goes in, or None to go after
                       the struct it is a child of
            offset: how many bytes into that pad, or None for its start
            reserved: whether nothing may be packed into the pad
            dims: for an array, how many elements in each dimension, the
                  first being the outermost (`UInt8[3][4]` is 3, 4),
                  each worked
                  out when building, or None for a first one a list gives;
                  none for a field that is not an array

        Raises:
            ValueError: when the name is not lower case, the type is not one
                        a field may be, a Pad has no length or a value, a
                        field has a length, an offset is without a pad to
                        go in, a pad is itself packed or a field reserved,
                        or a value is not worked out
        """
        super().__init__()

        if (FIELD_NAME.fullmatch(name) is None):
            raise ValueError(
                f"{name!r} is no field name: they are lower case"
            )

        if ((field_bytes(type_) is None) and (not is_struct_type(type_))):
            raise ValueError(
                f"{type_!r} is no type of field. They are " +
                ", ".join((*INTEGER_TYPES, BOOL_TYPE, CHAR_TYPE)) +
                f", fixed point as UFixed16F8, {PAD_TYPE}(bytes), and a struct"
            )

        # An array of a class may be a charset's, and have a value; the
        # constants pass refuses it for any other.
        if (
            (is_struct_type(type_)) and
            (default is not None) and
            (len(dims or []) == 0)
        ):
            raise ValueError(
                f"{name} is a {type_}, which takes no value of its own: " +
                "its fields have theirs"
            )

        is_pad:bool = (type_ == PAD_TYPE)

        if ((is_pad) and (length is None)):
            raise ValueError(f"{name} is a {PAD_TYPE}, so it has a length")

        if ((not is_pad) and (length is not None)):
            raise ValueError(
                f"{name} is {type_}, which has no length: only {PAD_TYPE} has"
            )

        if ((is_pad) and (default is not None)):
            raise ValueError(f"{name} is a {PAD_TYPE}, which holds no value")

        if ((is_pad) and (pack_into is not None)):
            raise ValueError(f"{name} is a {PAD_TYPE}, which is not packed")

        if ((reserved) and (not is_pad)):
            raise ValueError(
                f"{name} is {type_}: only a {PAD_TYPE} is @{RESERVED_WORD}"
            )

        if ((offset is not None) and (pack_into is None)):
            raise ValueError(
                f"{name} has an offset but no pad to be in"
            )

        counts:list[ASTNode|None] = list(dims or [])

        _check_dims(name, type_, counts, default)

        for value in (length, default, offset, *counts):
            if ((value is not None) and (not _is_written(value))):
                raise ValueError(
                    f"{name}: a length, value or offset is worked out of " +
                    "numbers and constants"
                )

            if (value is not None):
                _check_constant_terms(name, value)

        self.annotated:tuple[str, ...] = ()
        self.name:str = name
        self.type:str = type_
        self.default:ASTNode|None = default
        self.length:ASTNode|None = length
        self.pack_into:str|None = pack_into
        self.offset:ASTNode|None = offset
        self.reserved:bool = reserved
        self.dims:list[ASTNode|None] = counts
        self.doc:str|None = None

    def set_doc(self, text:str|None) -> None:
        """
        Say what the field is, in a doc comment.

        Args:
            text: the doc comment's text, or None for none

        Raises:
            ValueError: when it would not read back, as `cleaned_doc` says
        """
        self.doc = None

        if (text is not None):
            self.doc = cleaned_doc(text)


class ASTClass(ASTNode):
    """
    A class: fields in the order written, each after the one before, and
    methods. It may inherit from several classes, the first being the one
    whose offsets hold in it.
    """

    MEANING:tuple[str, ...] = (
        "name",
        "bases",
        "size",
        "fields",
        "statics",
        "methods",
        "static_functions",
        "annotated",
    )
    """
    A class is its name, its bases in order, the size it says it is, its
    fields, statics, methods and static functions. Its doc comment is not
    part of what it means.
    """

    def __init__(
        self,
        name:str,
        bases:Optional[list[str]]=None,
        size:ASTNode|None=None,
    ) -> None:
        """
        Make a class with no fields or methods yet.

        Args:
            name: its name, a capital first
            bases: the names of what it inherits from, in order
            size: how many bytes it must come to, worked out when building,
                  or None to say nothing

        Raises:
            ValueError: when a name is not a class's, a base is there twice
                        or is the class itself, or the size is not worked out
        """
        super().__init__()

        given:list[str] = list(bases or [])

        if (STRUCT_NAME.fullmatch(name) is None):
            raise ValueError(
                f"{name!r} is no class name: a capital first, some lower " +
                "case, and no underscore"
            )

        for each in given:
            if (QUALIFIED_STRUCT_NAME.fullmatch(each) is None):
                raise ValueError(
                    f"{each!r} is no class name: a capital first, some " +
                    "lower case, and no underscore"
                )

            if (each == name):
                raise ValueError(f"{name} is its own parent")

        if (len(set(given)) != len(given)):
            raise ValueError(f"{name} inherits from a class twice")

        if ((size is not None) and (not _is_worked_out(size))):
            raise ValueError(
                f"{name}: the size is worked out of numbers and constants"
            )

        if (size is not None):
            _check_constant_terms(name, size)

        self.name:str = name
        self.parent:str|None = given[0] if (given) else None
        self.bases:list[str] = given
        self.size:ASTNode|None = size
        self.fields:list[ASTField] = []
        self.statics:list[ASTConstant] = []
        self.methods:list[ASTFunctionDef] = []
        self.static_functions:list[ASTFunctionDef] = []
        self.doc:str|None = None
        self.annotated:tuple[str, ...] = ()

    def add_static(self, constant:ASTConstant) -> None:
        """
        Add a static constant: one that belongs to the struct itself.

        Args:
            constant: the constant, in upper case

        Raises:
            ValueError: when the struct has a static of that name
        """
        for have in self.statics:
            if (have.name == constant.name):
                raise ValueError(f"{self.name} has {constant.name} twice")

        self.statics.append(constant)

    def set_doc(self, text:str|None) -> None:
        """
        Say what the struct is, in a doc comment.

        Args:
            text: the doc comment's text, or None for none

        Raises:
            ValueError: when it would not read back, as `cleaned_doc` says
        """
        self.doc = None

        if (text is not None):
            self.doc = cleaned_doc(text)

    def add_method(self, method:ASTFunctionDef, static:bool) -> None:
        """
        Add a method, or a static function, to the class.

        Args:
            method: the function; a method's first parameter is the
                    instance's name, `self` as a rule
            static: whether it belongs to the class itself, with no instance

        Raises:
            ValueError: when the class has a static function, field or static
                        constant of that name, a method of that name that
                        takes the same parameter types, a method takes
                        nothing to be the instance, or a static function's
                        first parameter is called self
        """
        for have in [*self.methods, *self.static_functions]:
            # A method may be overloaded: it is a second of one name only
            # where it takes the same parameter types as the first.
            is_overload:bool = (
                (have in self.methods) and
                (not static) and
                ([each.type for each in have.parameters[1:]] !=
                 [each.type for each in method.parameters[1:]])
            )

            if ((have.name == method.name) and (not is_overload)):
                raise ValueError(f"{self.name} has {method.name} twice")

        if (any(field.name == method.name for field in self.fields)):
            raise ValueError(
                f"{self.name} has a field and a method called {method.name}"
            )

        if ((not static) and (len(method.parameters) == 0)):
            raise ValueError(
                f"{self.name}.{method.name} is a method, so its first " +
                "parameter is the instance, written self: a function of the " +
                f"class itself is marked @{STATIC_WORD}"
            )

        if (
            (static) and
            (len(method.parameters) > 0) and
            (method.parameters[0].name == SELF_NAME)
        ):
            raise ValueError(
                f"{self.name}.{method.name} is @{STATIC_WORD}, so it has no " +
                f"{SELF_NAME}"
            )

        if (static):
            self.static_functions.append(method)
        else:
            self.methods.append(method)

    def add_field(self, field:ASTField) -> None:
        """
        Add a field to the end of the class.

        Args:
            field: the field

        Raises:
            ValueError: when the class has a field or method of that name
        """
        for have in self.fields:
            if (have.name == field.name):
                raise ValueError(f"{self.name} has {field.name} twice")

        for have in [*self.methods, *self.static_functions]:
            if (have.name == field.name):
                raise ValueError(
                    f"{self.name} has a field and a method called " +
                    field.name
                )

        self.fields.append(field)


class AST(ASTNodeWithBody):
    """
    The root of a syntax tree: a module, which holds imports and functions.
    """

    MEANING:tuple[str, ...] = ("imports", "constants", "structs", "body")
    """
    A module is what it imports, its constants, structs and its functions, in
    order.
    """

    def __init__(self) -> None:
        """
        Make an empty module.
        """
        super().__init__()

        self.imports:list[ASTImport] = []
        self.constants:list[ASTConstant] = []
        self.variables:list[ASTVariable] = []
        self.structs:list[ASTClass] = []
        self.doc:str|None = None

    def set_doc(self, text:str|None) -> None:
        """
        Say what the module is, in a doc comment. It is not part of what the
        module means.

        Args:
            text: the doc comment's text, or None for none

        Raises:
            ValueError: when it would not read back, as `cleaned_doc` says
        """
        self.doc = None

        if (text is not None):
            self.doc = cleaned_doc(text)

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

def blocks_of(node:ASTNode) -> list[list[ASTNode]]:
    """
    List the blocks under one statement.

    Args:
        node: the statement

    Returns:
        its blocks, or none if it has none
    """
    ret:list[list[ASTNode]] = []

    match node:
        case ASTIf():
            ret = [node.body, node.otherwise]
        case ASTWhile():
            ret = [node.body]
        case _:
            ret = []

    return ret

def statements_in(body:list[ASTNode]) -> list[ASTNode]:
    """
    List every statement in a body, blocks and all.

    Args:
        body: the body

    Returns:
        the statements, in the order they are written

    Raises:
        ValueError: when blocks nest too deep to be walked
    """
    ret:list[ASTNode] = []
    waiting:list[tuple[ASTNode, int]] = []

    # It keeps its own stack, as a tree built by hand may be any depth.
    for node in reversed(body):
        waiting.append((node, 0))

    while (len(waiting) > 0):
        statement, depth = waiting.pop()

        if (depth > DEEPEST_BLOCKS):
            raise ValueError(
                f"Blocks more than {DEEPEST_BLOCKS} deep, counting each elif"
            )

        ret.append(statement)

        for block in reversed(blocks_of(statement)):
            for inner in reversed(block):
                waiting.append((inner, depth + 1))

    return ret

def expressions_of(node:ASTNode) -> list[ASTNode]:
    """
    List the expressions that a statement has itself, not in its blocks.

    Args:
        node: the statement

    Returns:
        each, in the order they are worked out
    """
    ret:list[ASTNode] = []

    match node:
        case ASTFunctionCall():
            ret = [node]
        case ASTAssignment():
            ret = [node.value]
        case ASTReturn():
            if (node.value is not None):
                ret = [node.value]
        case ASTIf() | ASTWhile():
            ret = [node.condition]
        case _:
            ret = []

    return ret

def operands_of(node:ASTNode) -> list[ASTNode]:
    """
    List what is directly under an expression.

    Args:
        node: the expression

    Returns:
        each, in the order they are worked out
    """
    ret:list[ASTNode] = []

    match node:
        case ASTUnaryOperation():
            ret = [node.operand]
        case ASTBinaryOperation():
            ret = [node.left, node.right]
        case ASTFunctionCall():
            ret = node.arguments
        case ASTSubscript():
            ret = [node.base, node.index]
        case ASTMember():
            ret = [node.base]
        case _:
            ret = []

    return ret

def expression_nodes(root:ASTNode) -> list[ASTNode]:
    """
    List every node in an expression, itself first.

    Args:
        root: the expression

    Returns:
        the nodes
    """
    ret:list[ASTNode] = [root]

    # Nodes refuse to nest deep, so this ends soon.
    for inner in operands_of(root):
        ret.extend(expression_nodes(inner))

    return ret

def _check_statement(node:ASTNode) -> None:
    """
    Refuse what does not stand on its own.

    Args:
        node: the node

    Raises:
        TypeError: when it does not
    """
    if (not isinstance(
        node,
        (
            ASTAssignment,
            ASTBranch,
            ASTCompareBranch,
            ASTRegisterOperation,
            ASTConstant,
            ASTData,
            ASTFunctionCall,
            ASTGoto,
            ASTIf,
            ASTInstruction,
            ASTLabel,
            ASTReturn,
            ASTVariable,
            ASTWhile,
        ),
    )):
        raise TypeError(f"{type(node).__name__} is not a statement")

def _check_name_only(reference:ASTReference) -> None:
    """
    Refuse a label, or a name with a part, as an array.

    Args:
        reference: the name

    Raises:
        ValueError: when it is a label, has a part or an addend
    """
    if (
        (isinstance(reference, ASTLabelReference)) or
        (reference.addend != 0) or
        (reference.part != Part.ALL)
    ):
        raise ValueError(f"{reference.name!r} is no array's name")

def _check_plain(reference:ASTNode) -> None:
    """
    Refuse a name with anything on it, as the portable level has none.

    Args:
        reference: the name

    Raises:
        TypeError: when it is no name
        ValueError: when it has an addend or part, or is a label's
    """
    if (not isinstance(reference, ASTReference)):
        raise TypeError(f"{type(reference).__name__} is not a name")

    if (
        (isinstance(reference, ASTLabelReference)) or
        (reference.addend != 0) or
        (reference.part != Part.ALL)
    ):
        raise ValueError(f"{reference.name!r} has to be a plain name here")

def _check_expression(node:ASTNode) -> None:
    """
    Refuse what is no portable expression, looking all the way down.

    Args:
        node: the node

    Raises:
        TypeError: when it is none
        ValueError: when a name in it has something on it
    """
    _check_term(node)

    # A call checked its own arguments when it was made.
    match node:
        case ASTList():
            for element in node.elements:
                _check_expression(element)
        case ASTSubscript():
            _check_expression(node.index)
        case ASTMember():
            _check_expression(node.base)
        case ASTReference():
            _check_plain(node)
        case ASTUnaryOperation():
            _check_expression(node.operand)
        case ASTBinaryOperation():
            for child in (node.left, node.right):
                if (not _is_compared_text(node.operator, child)):
                    _check_expression(child)
        case _:
            pass

def _is_compared_text(operator:Operator, node:ASTNode) -> bool:
    """
    Say whether a node is text that a comparison is on.

    Args:
        operator: the operator it is under
        node: the node

    Returns:
        True when it is
    """
    ret:bool = ((operator in COMPARISONS) and (isinstance(node, ASTText)))

    return ret

def _check_term(node:ASTNode) -> None:
    """
    Refuse what is no term of arithmetic.

    Arithmetic in an operand is worked out when building, so a name in it may
    have an addend or part; arithmetic in a portable statement may not, and
    the statement checks that.

    Args:
        node: the node

    Raises:
        TypeError: when it is none
    """
    if (isinstance(node, ASTText)):
        raise TypeError(
            f"\"{node.text}\" is text: there is no arithmetic on text"
        )

    if ((not _is_lookup(node)) and (not isinstance(
        node,
        (
            ASTBinaryOperation,
            ASTDecimal,
            ASTFunctionCall,
            ASTList,
            ASTNumber,
            ASTMember,
            ASTReference,
            ASTSubscript,
            ASTUnaryOperation,
        ),
    ))):
        raise TypeError(f"{type(node).__name__} is not a portable value")

def _depth_over(children:list[ASTNode]) -> int:
    """
    Say how deep an expression is, refusing one that is too deep.

    Args:
        children: what is directly under it

    Returns:
        its depth, which is one more than the deepest under it

    Raises:
        TypeError: when one under it is no expression
        ValueError: when it is too deep
    """
    deepest:int = 0

    for child in children:
        _check_term(child)

        if (isinstance(
            child,
            (
                ASTBinaryOperation,
                ASTFunctionCall,
                ASTMember,
                ASTSubscript,
                ASTUnaryOperation,
            ),
        )):
            deepest = max(deepest, child.depth)

    if (deepest >= DEEPEST_EXPRESSION):
        raise ValueError(
            f"More than {DEEPEST_EXPRESSION} operations deep or in a row: " +
            "put part of it in a local"
        )

    ret:int = deepest + 1

    return ret

def spelled_before(word:str) -> str|None:
    """
    Say what a word that was a type's name, or a call by a type's name, is
    now written as.

    Args:
        word: a name as written

    Returns:
        what to write instead, or None when the word is not one that was
    """
    ret:str|None = None
    start:str = ""
    rest:str = word

    for start in (f"{LOAD_WORD}_", f"{STORE_WORD}_"):
        if (word.startswith(start)):
            rest = word.removeprefix(start)

    if (rest != word):
        if (_is_old_type(rest)):
            kind:str = word.removesuffix(f"_{rest}")
            ret = f"{kind}({_capital(rest)}, ...)"
    elif (_is_old_type(word)):
        ret = _capital(word)

    return ret

def _is_old_type(word:str) -> bool:
    """
    Say whether a word was a type's name and is not now.

    Args:
        word: a name as written

    Returns:
        whether it was
    """
    ret:bool = (
        (word in OLD_TYPES) or
        (OLD_FIXED.fullmatch(word) is not None) or
        (SHORT_TYPE.fullmatch(word) is not None)
    )

    return ret

def _capital(word:str) -> str:
    """
    Spell an old type name as it is now.

    Args:
        word: the old name, as u16, U16, u16f8, S16F8 or bool

    Returns:
        the new one, as UInt16, UFixed16F8 or Bool
    """
    short:re.Match[str]|None = SHORT_TYPE.fullmatch(word)

    fixed:re.Match[str]|None = OLD_FIXED.fullmatch(word)

    if (short is not None):
        start:str = "Int" if (short.group(1) in "Ss") else "UInt"
        ret:str = f"{start}{short.group(2)}"
    elif (fixed is not None):
        start = "Fixed" if (fixed.group(1) in "Ss") else "UFixed"
        ret = f"{start}{fixed.group(2)}F{fixed.group(3)}"
    else:
        ret = word[:1].upper() + word[1:]

    return ret

ARRAY_TYPE:re.Pattern[str] = re.compile(r"([^\[\]]+)((?:\[[0-9]*\])+)")
"""
How an array's type is spelled: an element's type, then each length in
brackets, outermost first, as UInt8[3][4], or empty for one a value gives,
as UInt8[].
"""

class ArrayIndexError(ValueError, IndexError):
    """
    An index past the end of an array, found when building.
    """


def check_index(name:str, index:int, length:int) -> None:
    """
    Refuse an index outside an array.

    Args:
        name: the array, for the message
        index: the index
        length: how many elements the array has

    Raises:
        ArrayIndexError: when it is below zero or at or past the length
    """
    if ((index < 0) or (index >= length)):
        raise ArrayIndexError(
            f"index {index} of {name} is out of range: it has {length} " +
            f"elements, from 0 to {length - 1}"
        )

def reference_to(type_:str) -> str|None:
    """
    Take the type that a reference type refers to.

    Args:
        type_: a type's name, as written

    Returns:
        what it refers to (`UInt8[4]` of `&UInt8[4]`), or None when it is no
        reference's type
    """
    ret:str|None = None

    if (type_.startswith(REFERENCE_MARK)):
        ret = type_[len(REFERENCE_MARK):]

    return ret

def array_parts(type_:str) -> tuple[str, tuple[int|None, ...]]|None:
    """
    Take an array's type apart.

    Args:
        type_: a type's name

    Returns:
        the element's type and each length, outermost first (None for one
        left empty), or None when it is no array's type
    """
    ret:tuple[str, tuple[int|None, ...]]|None = None
    found:re.Match[str]|None = ARRAY_TYPE.fullmatch(type_)

    if (found is not None):
        counts:list[int|None] = [
            int(count) if (count != "") else None
            for count in re.findall(r"\[([0-9]*)\]", found.group(2))
        ]
        ret = (found.group(1), tuple(counts))

    return ret

def _check_array_lengths(type_:str, counts:tuple[int|None, ...]) -> None:
    """
    Refuse the lengths of an array's type that cannot be.

    Args:
        type_: the type, for the message
        counts: each length, outermost first

    Raises:
        ValueError: when one is below one, or one is left empty but the first
    """
    if (any(count is None for count in counts[1:])):
        raise ValueError(
            f"{type_!r}: only the first length may be left out"
        )

    if (any((count is not None) and (count < 1) for count in counts)):
        raise ValueError(f"{type_!r}: an array has at least one element")

def pointer_to(type_:str) -> str|None:
    """
    Take the type that a pointer type points at.

    Args:
        type_: a type's name, as written

    Returns:
        what it points at (`UInt8` of `Pointer[UInt8]`), or None when it is no
        pointer's type
    """
    ret:str|None = None
    head:str = f"{POINTER_TYPE}["

    if (type_ == POINTER_TYPE):
        ret = UNKNOWN_POINTEE
    elif ((type_.startswith(head)) and (type_.endswith("]"))):
        ret = type_[len(head):-1]

    return ret

def _is_pointee(name:str, may_be_struct:bool=True) -> bool:
    """
    Say whether a type can be pointed at: an integer, a bool, a char, a
    fixed point number or a struct, and no pointer or array.

    Args:
        name: the type
        may_be_struct: whether a struct will do

    Returns:
        whether it can be
    """
    ret:bool = (
        (name in INTEGER_TYPES) or
        (name in (BOOL_TYPE, CHAR_TYPE)) or
        (fixed_parts(name) is not None) or
        (pointer_to(name) is not None) or
        ((may_be_struct) and (is_struct_type(name)))
    )

    return ret

def is_held_type(name:str) -> bool:
    """
    Say whether a type is a scalar that is held as an integer and is not
    one: Bool, Char or fixed point.

    Args:
        name: the type's name

    Returns:
        whether it is
    """
    ret:bool = (
        (name in (BOOL_TYPE, CHAR_TYPE)) or
        (fixed_parts(name) is not None)
    )

    return ret

def _check_type(name:str) -> None:
    """
    Refuse what is not one of the portable types, or an array of one.

    Args:
        name: the type's name

    Raises:
        ValueError: when it is not one
    """
    pointee:str|None = pointer_to(name)

    if (pointee is not None):
        if ((pointee != UNKNOWN_POINTEE) and (not _is_pointee(pointee))):
            raise ValueError(
                f"{name!r}: a pointer points at an integer, a bool, a char, " +
                "a fixed point number, a struct or a pointer"
            )

        return

    parts:tuple[str, tuple[int|None, ...]]|None = array_parts(name)
    held:bool = False

    if (parts is not None):
        _check_array_lengths(name, parts[1])
        name = parts[0]

        # An array of these is one of the integers that hold them.
        held = (
            (name in (BOOL_TYPE, CHAR_TYPE)) or
            (fixed_parts(name) is not None) or
            # A class's name may be a charset's, which is bytes. The
            # constants pass knows; what is none is refused when lowered.
            (is_struct_type(name))
        )

    if ((name not in INTEGER_TYPES) and (not held)):
        raise ValueError(
            f"{name!r} is no type. They are {', '.join(INTEGER_TYPES)}"
        )

def _check_local(name:str) -> None:
    """
    Refuse a local's name that means something else when it is written.

    Args:
        name: the name

    Raises:
        ValueError: when it does
    """
    if (name in (
        ASM_ROOT,
        DATA_WORD,
        LABEL_WORD,
        REGISTER_ROOT,
        *ACCESS_WORDS,
        *INTEGER_TYPES,
    )):
        raise ValueError(f"{name!r} cannot be a local's name")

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
        True for an instruction, label, goto, branch, data, a table or a
        variable
    """
    ret:bool = isinstance(
        node,
        (
            ASTConstant,
            ASTInstruction,
            ASTLabel,
            ASTGoto,
            ASTBranch,
            ASTCompareBranch,
            ASTRegisterOperation,
            ASTLoop,
            ASTData,
            ASTVariable,
        ),
    )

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

def cleaned_doc(text:str) -> str:
    """
    Put a doc comment's text in the one form it is kept in: the first
    line's leading space and the common indentation of the others taken
    off, blank lines at the start and the end dropped, and no space left at
    the end of a line. The form of a doc comment on the page is then only
    layout, and the printer chooses it.

    Args:
        text: the text, as written between the quotes

    Returns:
        the cleaned text, with LF line breaks

    Raises:
        ValueError: when nothing is left, or the text has what a doc comment
                    cannot hold: three quotes together, a backslash, or a
                    character the lexer refuses
    """
    ret:str = "\n".join(
        line.rstrip() for line in inspect.cleandoc(text).split("\n")
    ).strip("\n")

    if (ret == ""):
        raise ValueError("A doc comment has to say something")

    if (lexer.DOC_QUOTES in ret):
        raise ValueError("A doc comment cannot hold three quotes together")

    if ("\\" in ret):
        raise ValueError("A doc comment cannot hold a backslash")

    for symbol in lexer.REFUSED_SYMBOLS:
        if (symbol in ret):
            raise ValueError(f"A doc comment cannot hold {symbol!r}")

    return ret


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

def _is_value(node:ASTNode) -> bool:
    """
    Say whether a node is a value: one thing, or arithmetic on values.

    Args:
        node: the node

    Returns:
        True if it is a value
    """
    ret:bool = isinstance(
        node,
        (
            ASTNumber,
            ASTDecimal,
            ASTRegister,
            ASTReference,
            ASTMember,
            ASTOperand,
            ASTSubscript,
            ASTText,
        ),
    )

    # Arithmetic is a value if it is worked out of numbers and names.
    if (isinstance(node, (ASTUnaryOperation, ASTBinaryOperation))):
        ret = _is_worked_out(node)

    return ret

def _check_dims(
    name:str,
    type_:str,
    dims:list[ASTNode|None],
    default:ASTNode|None,
) -> None:
    """
    Refuse an array field that cannot be one.

    Args:
        name: the field's name, for the message
        type_: the element's type
        dims: how many elements in each dimension, outermost first
        default: the value the field starts as, or None

    Raises:
        ValueError: when a Pad is an array, a length is left out anywhere but
                    first or with no list to give it, or a list is given to
                    what is no array
    """
    if (len(dims) == 0):
        if (isinstance(default, ASTList)):
            raise ValueError(f"{name} is no array, so it takes no list")

        return

    if (type_ == PAD_TYPE):
        raise ValueError(f"{name} is a {PAD_TYPE}, which is no array's element")

    if (any(count is None for count in dims[1:])):
        raise ValueError(
            f"{name}: only the first length may be left out, and a list " +
            "gives it"
        )

    if ((dims[0] is None) and (not isinstance(default, ASTList))):
        raise ValueError(
            f"{name} has no length, and no list to give it one"
        )

def _is_written(node:ASTNode) -> bool:
    """
    Say whether a node may be the value of a declaration: worked out, text,
    or a list of those.

    Args:
        node: the node

    Returns:
        True if it may
    """
    ret:bool = False

    if (isinstance(node, ASTText)):
        ret = True
    elif (isinstance(node, ASTList)):
        ret = all(_is_written(element) for element in node.elements)
    elif (_is_lookup(node)):
        ret = True
    else:
        ret = _is_worked_out(node)

    return ret

def _is_lookup(node:ASTNode) -> bool:
    """
    Say whether a node is a charset's name called on text, which is a number
    once it is looked up.

    Args:
        node: the node

    Returns:
        True when it is
    """
    ret:bool = (
        (isinstance(node, ASTOperand)) and
        (node.kind[:1].isupper()) and
        (len(node.values) == 1) and
        (isinstance(node.values[0], ASTText))
    )

    return ret

def _check_written(node:ASTNode) -> None:
    """
    Refuse what is no value to declare or assign: a portable expression,
    text, or a list of those. Text is only a value on its own or in a list,
    never a term of arithmetic.

    Args:
        node: the node

    Raises:
        TypeError: when it is none
        ValueError: when a name in it has something on it
    """
    match node:
        case ASTText():
            pass
        case ASTList():
            for element in node.elements:
                _check_written(element)
        case _:
            _check_expression(node)

def _is_array_of_class(type_:str) -> bool:
    """
    Say whether a type is an array whose element is written as a class's
    name, which a charset is.

    Args:
        type_: the type's name

    Returns:
        True when it is
    """
    parts:tuple[str, tuple[int|None, ...]]|None = array_parts(type_)
    ret:bool = ((parts is not None) and (is_struct_type(parts[0])))

    return ret

def _is_worked_out(node:ASTNode) -> bool:
    """
    Say whether a node is a number, a name, a character looked up in a
    charset, or arithmetic on those.

    Args:
        node: the node

    Returns:
        True if it is
    """
    ret:bool = isinstance(node, (ASTNumber, ASTDecimal, ASTReference))

    match node:
        case _ if (_is_lookup(node)):
            ret = True
        case ASTSubscript():
            ret = _is_worked_out(node.index)
        case ASTMember():
            ret = _is_worked_out(node.base)
        case ASTList():
            ret = all(_is_worked_out(element) for element in node.elements)
        case ASTUnaryOperation() if (node.operator in WORKED_OUT_UNARY):
            ret = _is_worked_out(node.operand)
        case ASTBinaryOperation() if (node.operator in ARITHMETIC):
            ret = (_is_worked_out(node.left) and _is_worked_out(node.right))
        case _:
            pass

    return ret

def quotient_of(left:int, right:int) -> int:
    """
    Work out what / gives: a division that rounds toward zero, as the
    processors do it.

    Args:
        left: the dividend
        right: the divisor

    Returns:
        the quotient

    Raises:
        ValueError: when the divisor is zero
    """
    if (right == 0):
        raise ValueError("Nothing divides by zero")

    ret:int = abs(left) // abs(right)

    if ((left < 0) != (right < 0)):
        ret = -ret

    return ret

def remainder_of(left:int, right:int) -> int:
    """
    Work out what % gives: what is left of a division that rounds toward
    zero, as the processors do it, so it has the dividend's sign.

    Args:
        left: the dividend
        right: the divisor

    Returns:
        the remainder

    Raises:
        ValueError: when the divisor is zero
    """
    if (right == 0):
        raise ValueError("Nothing divides by zero")

    ret:int = abs(left) % abs(right)

    if (left < 0):
        ret = -ret

    return ret

def fixed_parts(type_:str) -> tuple[str, int]|None:
    """
    Take a fixed-point type apart.

    Args:
        type_: a type's name

    Returns:
        the integer type it is held in and how many bits are fraction, or
        None when it is no fixed-point type
    """
    ret:tuple[str, int]|None = None
    found:re.Match[str]|None = FIXED_TYPE.fullmatch(type_)

    # The fraction is some of the bits, never more.
    if (found is not None):
        fraction:int = int(found.group(3))

        if (fraction <= int(found.group(2))):
            start:str = "Int" if (found.group(1) == "Fixed") else "UInt"
            ret = (f"{start}{found.group(2)}", fraction)

    return ret

def field_bytes(type_:str) -> int|None:
    """
    Say how many bytes a field of a type takes.

    Args:
        type_: the type's name

    Returns:
        its bytes, 1 for a Pad (which is as long as it says), or None when
        no field may be of it
    """
    ret:int|None = None
    held:str = type_
    parts:tuple[str, int]|None = fixed_parts(type_)

    if (parts is not None):
        held = parts[0]

    if (held in INTEGER_TYPES):
        ret = int(held.removeprefix("UInt").removeprefix("Int")) // 8
    elif ((held == BOOL_TYPE) or (held == CHAR_TYPE)):
        ret = 1
    elif (held == PAD_TYPE):
        ret = 1

    return ret

def is_struct_type(type_:str) -> bool:
    """
    Say whether a type's name could be a struct's: written as one, and none
    of the language's own types.

    Args:
        type_: the type's name

    Returns:
        True when it could be, which says nothing of whether there is one
    """
    ret:bool = (
        (QUALIFIED_STRUCT_NAME.fullmatch(type_) is not None) and
        (type_ not in CONSTANT_TYPES) and
        (type_ != PAD_TYPE) and
        (type_ != POINTER_TYPE) and
        (fixed_parts(type_) is None)
    )

    return ret

def is_constant_type(type_:str) -> bool:
    """
    Say whether a constant may be of a type.

    Args:
        type_: the type's name

    Returns:
        True when it is one of the constant types or a fixed-point type
    """
    parts:tuple[str, tuple[int|None, ...]]|None = array_parts(type_)

    if (parts is not None):
        type_ = parts[0]

    ret:bool = (
        (type_ in CONSTANT_TYPES) or (fixed_parts(type_) is not None)
    )

    return ret

def _check_constant_terms(
    name:str,
    node:ASTNode,
    addresses:bool=False,
) -> None:
    """
    Refuse a label or a part in what a constant is worked out of.

    Args:
        name: the constant's name, for the message
        node: its value, or a part of it
        addresses: whether an element of a list may be an address: a part of
                   a name, which is known when the image is laid out, so
                   nothing is worked out of it

    Raises:
        ValueError: when there is one
    """
    match node:
        case ASTSubscript():
            _check_constant_terms(name, node.index)
        case ASTMember():
            _check_constant_terms(name, node.base)
        case ASTList():
            for element in node.elements:
                if (
                    (addresses) and
                    (isinstance(element, ASTReference)) and
                    (not isinstance(element, ASTLabelReference)) and
                    (element.part != Part.ALL)
                ):
                    continue

                _check_constant_terms(name, element, addresses)
        case ASTReference():
            if (
                (isinstance(node, ASTLabelReference)) or
                (node.part != Part.ALL)
            ):
                raise ValueError(
                    f"{name} names {node.name!r} with a part or as a label: " +
                    "a constant is worked out of numbers and other constants"
                )
        case ASTUnaryOperation():
            _check_constant_terms(name, node.operand)
        case ASTBinaryOperation():
            _check_constant_terms(name, node.left)
            _check_constant_terms(name, node.right)
        case _:
            pass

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
            if (not _is_value(value)):
                raise TypeError(f"{value!r} is not a value node")

            ret.append(value)

    return ret
