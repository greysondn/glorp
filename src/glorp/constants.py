"""
Constants: worked out once every module is read, and put where they are
used.

A constant is a number with a name at the top of a module. Once every name
is written in full, each constant is worked out from the others, checked
against its type, and put in as a number wherever it is named. Arithmetic in
an operand or in data is worked out too, into a number, or into a name and
how far past it. See docs/intermediate-language.md, "Constants, types and
choices made when building".
"""

import copy
import itertools
import math
import operator
import re
from fractions import Fraction
from collections.abc import (
    Callable,
    Mapping,
    Sequence,
)
from typing import (
    Any,
    TypedDict,
)

from glorp.diagnostic import (
    Diagnostic,
    Level,
)
from glorp.lexparse.ast import (
    ARRAY_PLACE,
    ARRAY_ROW,
    ARRAY_WHOLE,
    ArrayIndexError,
    is_struct_type,
    PLACE_STRUCT,
    pointer_to,
    REFERENCE_MARK,
    REFERENCE_WORD,
    STAR_WORD,
    statements_in,
    CONSTANT_TYPE,
    AST,
    ASTAssignment,
    ASTBinaryOperation,
    ASTConstant,
    ASTLabelReference,
    ASTVariable,
    ASTData,
    ASTDecimal,
    ASTFunctionCall,
    ASTIf,
    ASTCompareBranch,
    ASTRegisterOperation,
    ASTLoop,
    ASTField,
    ASTFunctionDef,
    ASTClass,
    ASTInstruction,
    ASTLabel,
    blocks_of,
    ASTList,
    ASTMember,
    ASTNode,
    ASTNumber,
    ASTOperand,
    ASTReference,
    ASTReturn,
    ASTSubscript,
    ASTText,
    ASTUnaryOperation,
    ASTWhile,
    BOOL_TYPE,
    CHAR_TYPE,
    INTEGER_TYPES,
    TEXT_FORMATS,
    array_parts,
    check_index as _check_index,
    field_bytes,
    fixed_parts,
    Operator,
    quotient_of,
    remainder_of,
    PAD_TYPE,
    Part,
    CLASS_COPY,
    CLASS_NEW,
    CLASS_STORE,
    CLASS_VALUE,
)
from glorp.portable import integers

START_NAME:str = "_start_variables"
"""
The name of the function that holds what a module's variables start with,
until it is written where it is wanted.
"""

NAMESPACE_MARK:str = "::"
"""
What joins a module and a name in the map's data, where source has a dot.
"""

SIZE_NAME:str = "SIZE"
"""
The name, after a struct's, of its size in bytes: upper case, as a constant
of the struct (`Channel.SIZE`). No field may take it, as fields are lower
case.
"""

WORKED_OUT:dict[Operator, Callable[[int, int], int]] = {
    Operator.ADD:         operator.add,
    Operator.SUBTRACT:    operator.sub,
    Operator.BIT_OR:      operator.or_,
    Operator.BIT_XOR:     operator.xor,
    Operator.BIT_AND:     operator.and_,
    Operator.SHIFT_LEFT:  operator.lshift,
    Operator.SHIFT_RIGHT: operator.rshift,
    Operator.MULTIPLY:    operator.mul,
    Operator.DIVIDE:      quotient_of,
    Operator.MODULO:      remainder_of,
}
"""
How each operator of arithmetic in an operand is worked out.
"""

BYTE_TYPE:str = "UInt8"
"""
The type of one byte: what a bool or a char is where it is used.
"""

STR_TYPE:str = "Str"
"""
The type of text of any length, and of text a constant does not type.
"""

CHAR_TYPE:str = "Char"

BANK_ANNOTATION:re.Pattern[str] = re.compile(r"bank\(([A-Za-z0-9_]+)\)")
"""
An annotation that says which bank an array is placed in.
"""

CHARS_STATIC:str = "CHARS"
"""
The static of a charset class that is its characters, in one text.
"""

CODES_STATIC:str = "CODES"
"""
The static of a charset class that is the byte of each character, in order.
When it is not there each character's byte is its place.
"""

CHARSET_DATA_FORMAT:str = "bytes"
"""
What the data of a charset is once its text is bytes.
"""
"""
The type of text of one character, which is its byte where a number goes.
"""

WIDEST_SHIFT:int = 64
"""
The furthest a number may be shifted left, so that a mistake cannot make a
number too big to hold.
"""


class PlacedTable(TypedDict):
    """
    One of a module's arrays that code names as a place.

    Keys:
        module: the module it is in
        name: its name there
        data: its bytes, as data
        length: how many they are
        users: the full names of the functions that name it
        bank: the bank its annotation `bank(...)` asks for, or None
    """

    module:str
    name:str
    data:ASTData
    length:int
    users:set[str]
    bank:str|None


class DeclaredVariable(TypedDict):
    """
    One variable declared in source, which has to be given a place in RAM.

    Keys:
        module: the module it is in
        name: its name there
        type: its type, with a length that was left out filled in, or None
              for one that is a number
        length: how many bytes it is
        align: what its address has to be a multiple of
        format: how to read its bytes
        starts: whether it says what it starts with
        needs: what its annotations ask of the memory it is in
    """

    module:str
    name:str
    type:str|None
    length:int
    align:int
    format:str
    starts:bool
    needs:tuple[str, ...]


def _data_of(values:Sequence[int|ASTNode], element:str) -> ASTData:
    """
    Make the data of an array's numbers.

    Args:
        values: the numbers, the last dimension running fastest, and an
                address where an element is one
        element: the element's type

    Returns:
        the data
    """
    format_:str = "uint"

    if (element.startswith(("Int", "Fixed"))):
        format_ = "int"

    ret:ASTData = ASTData(
        format_,
        len(values) * field_bytes(element),
        values=[
            (ASTNumber(value) if (isinstance(value, int)) else value)
            for value in values
        ],
    )
    return ret


def fold(
    trees:Mapping[str, AST],
    places:Mapping[str, Mapping[str, tuple[int, ...]]]|None=None,
    instances:Mapping[str, tuple[str, int, str]]|None=None,
    placed:dict[str, "PlacedTable"]|None=None,
    declared:dict[str, "DeclaredVariable"]|None=None,
) -> list[Diagnostic]:
    """
    Work out every module's constants, and put them where they are used.

    Args:
        trees: each module's text, read, by its full name, with every name
               in it written in full
        places: for each instruction set by name, each operand kind whose
                values name places and which do; None for none
        instances: each variable of the map that is an instance of a struct,
                   by its full name in source: the struct as the map wrote
                   it, the variable's length and where it was written
        placed: filled with each array that code names as a place, by its
                full name, which has to be put in the image; None to leave
                them out
        declared: filled with each variable declared in source, by its full
                  name; None to leave them out

    Returns:
        a warning for each constant used as a place, which is a number and
        an error from "all"; and, from "all", one for each constant that is
        never used

    Raises:
        ValueError: when a constant is defined twice, refers to itself,
                    names what is no constant, does not fit its type or is
                    assigned to; or when arithmetic is on a place
    """
    known:_Known = _Known(trees, places or {}, instances or {})
    found:dict[str, DeclaredVariable] = known.declare(trees)

    if (declared is not None):
        declared.update(found)

    for module, tree in trees.items():
        for function in tree.body:
            known.function = function.name

            # A struct that is taken by reference is reached like an
            # instance in the map, through the address that is passed.
            taken:dict[str, str] = {
                parameter.name: parameter.type.removeprefix(REFERENCE_MARK)
                for parameter in function.parameters
                if (
                    (parameter.type is not None) and
                    (parameter.type.startswith(REFERENCE_MARK)) and
                    (is_struct_type(parameter.type[len(REFERENCE_MARK):]))
                )
            }
            pointed:dict[str, str] = {}

            # A class held by value is reached through its address too.
            for each in statements_in(function.body):
                if (CLASS_VALUE in each.annotations):
                    taken[each.target.name] = each.annotations[CLASS_VALUE]

            # A pointer to a struct is reached the same way.
            for parameter in function.parameters:
                inner:str|None = pointer_to(parameter.type or "")

                if ((inner is not None) and (is_struct_type(inner))):
                    pointed[parameter.name] = inner

            for each in statements_in(function.body):
                if ((isinstance(each, ASTAssignment)) and (each.type)):
                    inner = pointer_to(each.type)

                    if ((inner is not None) and (is_struct_type(inner))):
                        pointed[each.target.name] = inner

            known.size_stores(function.body)
            known.take(taken, pointed)
            known.write_values(function.body)
            known._user = _full_name(module, function.name)
            known.lay_tables(function.body, module)
            known._spell_function(function, module)
            known.put_in(function.body)
            known.take({})

    ret:list[Diagnostic] = known.warnings

    if (placed is not None):
        for user, used in known.table_uses.items():
            for name in used:
                module, _, short = name.rpartition(".")
                data, length = known.table_of(name)
                table:PlacedTable = placed.setdefault(name, PlacedTable(
                    module=module,
                    name=short,
                    data=data,
                    length=length,
                    users=set(),
                    bank=known.table_bank(name),
                ))
                table["users"].add(user)

    for name in known.unused():
        ret.append(Diagnostic(
            f"{name} is a constant that nothing uses",
            Level.ALL,
        ))

    return ret


def _element(name:str, place:tuple[int, ...]) -> ASTNode:
    """
    Write an element of an array.

    Args:
        name: the array
        place: an index for each of its lengths

    Returns:
        the subscripts
    """
    ret:ASTNode = ASTReference(name)

    for index in place:
        ret = ASTSubscript(ret, ASTNumber(index))

    return ret

def _started(name:str, fields_:tuple) -> list[ASTNode]:
    """
    Write what a new class value's fields start with, where not zero.

    Args:
        name: the value
        fields_: its class's fields (see `structs.Slot`)

    Returns:
        the assignments
    """
    ret:list[ASTNode] = []

    for slot in fields_:
        if (slot.default):
            ret.append(ASTAssignment(
                ASTReference(f"{name}.{slot.name}"), ASTNumber(slot.default),
            ))
        elif (slot.values is not None):
            ret.extend(
                ASTAssignment(_element(f"{name}.{slot.name}", place),
                              ASTNumber(value))
                for place, value in zip(
                    itertools.product(*map(range, slot.dims)), slot.values,
                )
            )
        elif (slot.inner is not None):
            ret.extend(_started(f"{name}.{slot.name}", slot.inner))

    return ret

def _holds_text(value:ASTNode) -> bool:
    """
    Say whether a value is text, or a list with text in it.

    Args:
        value: the value

    Returns:
        True when it is
    """
    ret:bool = isinstance(value, ASTText)

    if (isinstance(value, ASTList)):
        ret = any(_holds_text(element) for element in value.elements)

    return ret


def check_field(node:ASTNode, bits:int) -> None:
    """
    Refuse a typed constant in a field narrower than its type, even when
    its value fits: its type says what it may be.

    Args:
        node: what goes in the field
        bits: how wide the field is

    Raises:
        ValueError: when it is a typed constant's number, and its type is
                    wider than the field
    """
    if (isinstance(node, ASTNumber)):
        type_:str|None = _type_of(node)

        if ((type_ is not None) and (integers.bits(type_) > bits)):
            raise ValueError(
                f"{node.value:#x} is a {type_}, which is wider than the " +
                f"{bits}-bit field it goes in: narrow it with & or give " +
                "the constant a narrower type"
            )


def _full_name(module:str, name:str) -> str:
    """
    Write a constant's name in full, as references are once resolved.

    Args:
        module: its module
        name: its name

    Returns:
        the two with a dot
    """
    ret:str = f"{module}.{name}"

    return ret


def _qualified(
    module:str,
    structs:list[ASTClass],
) -> dict[str, ASTClass]:
    """
    Make each struct of a module as another module reaches it: named in
    full, with its parent and the structs it holds, which are the module's
    own, in full as well.

    Args:
        module: the module
        structs: its structs

    Returns:
        copies, by their full names
    """
    own:set[str] = {struct.name for struct in structs}
    ret:dict[str, ASTClass] = {}

    for struct in structs:
        made:ASTClass = copy.copy(struct)
        made.name = _full_name(module, struct.name)

        if (struct.parent in own):
            made.parent = _full_name(module, struct.parent)

        made.bases = [
            _full_name(module, base) if (base in own) else base
            for base in struct.bases
        ]

        made.fields = []

        for field in struct.fields:
            held:ASTField = copy.copy(field)

            if (field.type in own):
                held.type = _full_name(module, field.type)

            made.fields.append(held)

        ret[made.name] = made

    return ret


def _typed(value:int, type_:str|None) -> ASTNumber:
    """
    Make the number a constant stands for, noting its type if it has one.

    Args:
        value: the number
        type_: its type, or None for one that takes the type of where it
               is used

    Returns:
        the number's node
    """
    ret:ASTNumber = ASTNumber(value)

    if (type_ is not None):
        ret.annotations[CONSTANT_TYPE] = type_

    return ret


def _type_of(node:ASTNumber) -> str|None:
    """
    Say which type a number has from a constant, if any.

    Args:
        node: the number

    Returns:
        the type, or None
    """
    ret:str|None = node.annotations.get(CONSTANT_TYPE)

    return ret


def _wider(first:str|None, second:str|None) -> str|None:
    """
    Choose the type arithmetic on two typed numbers has: the wider.

    Args:
        first: one number's type, or None
        second: the other's, or None

    Returns:
        the wider, or the one there is, or None
    """
    ret:str|None = first

    if (first is None):
        ret = second
    elif (second is not None):
        if (integers.bits(second) > integers.bits(first)):
            ret = second

    return ret


class _Known:
    """
    Every module's constants, worked out.
    """

    def __init__(
        self,
        trees:Mapping[str, AST],
        places:Mapping[str, Mapping[str, tuple[int, ...]]],
        instances:Mapping[str, tuple[str, int, str]]|None=None,
    ) -> None:
        """
        Work out every constant, in an order where each comes after what it
        is worked out of.

        Args:
            trees: each module's text, read, by its full name
            places: for each instruction set, the operand kinds that name
                    places and which of their values do
            instances: the map's variables that are instances of a struct
                       (see `fold`)

        Raises:
            ValueError: when one is defined twice, refers to itself, names
                        what is no constant, or does not fit its type; or
                        an instance is of what is no struct or is not as
                        long as its struct
        """
        self._instances:dict[str, str] = {}
        self._taken:list[str] = []
        self._pointer_names:set[str] = set()
        self._defined:dict[str, ASTConstant] = {}
        self._derived:set[str] = set()
        self._values:dict[str, ASTNumber|ASTText] = {}
        self._tables:dict[
            str, tuple[tuple[int, ...], tuple[int|ASTNode, ...], str]
        ] = {}
        self._shapes:dict[str, tuple[int|str, tuple[int, ...]]] = {}
        self._map_arrays:dict[str, tuple[int|str, tuple[int, ...]]] = {}
        self._map_types:dict[str, str] = {}
        self._shape_types:dict[str, str] = {}
        self._field_types:dict[str, str] = {}
        self._holders:dict[str, str] = {}
        self._exact:dict[str, Fraction] = {}
        self._working_out:bool = False
        self._charsets:dict[str, dict[str, int]] = {}
        # Which charset each array field that had one was declared with, by
        # its struct's own name and its own, by its path, and each map
        # array's.
        self._charset_fields:dict[tuple[str, str], str] = {}
        self._charset_paths:dict[str, str] = {}
        self._charset_arrays:dict[str, str] = {}
        # The module's arrays that each function names as places, so they
        # have to be somewhere when it runs.
        self.table_uses:dict[str, set[str]] = {}
        self._user:str = ""
        self._places:Mapping[str, Mapping[str, tuple[int, ...]]] = places
        self.function:str = ""
        self.warnings:list[Diagnostic] = []
        self._used:set[str] = set()

        for module, tree in trees.items():
            for constant in tree.constants:
                name:str = _full_name(module, constant.name)

                if (name in self._defined):
                    raise ValueError(f"{name} is defined twice")

                self._defined[name] = constant

            for struct in tree.structs:
                for static in struct.statics:
                    name = _full_name(
                        module,
                        f"{struct.name}.{static.name}",
                    )

                    if (name in self._defined):
                        raise ValueError(f"{name} is defined twice")

                    self._defined[name] = static

        self._struct_names:set[str] = {
            _full_name(module, struct.name)
            for module, tree in trees.items()
            for struct in tree.structs
        }
        # Those an instance of which has bytes of its own.
        self._fielded:set[str] = {
            _full_name(module, struct.name)
            for module, tree in trees.items()
            for struct in tree.structs
            if ((len(struct.fields) > 0) or (struct.parent is not None))
        }

        self._spell_declarations(trees)
        self._work_out_all()
        self._fields_of:dict[str, tuple] = {}
        self._add_structs(trees)
        self._add_instances(instances or {})

    def is_constant(self, name:str) -> bool:
        """
        Say whether a full name is a constant: written as one, or made from
        a struct (a field's offset, the struct's `SIZE`).

        Args:
            name: the name

        Returns:
            True when it is
        """
        ret:bool = ((name in self._defined) or (name in self._derived))

        return ret

    def _add_instances(
        self,
        instances:Mapping[str, tuple[str, int, str]],
    ) -> None:
        """
        Note which of the map's variables are instances of a struct, once
        every struct's size is known.

        Args:
            instances: each, by its full name in source: its struct as the
                       map wrote it, its length and where it was written

        Raises:
            ValueError: when a struct is not one, or is not as long as the
                        variable
        """
        for symbol, (written, length, where) in instances.items():
            counted:tuple[str, tuple[int|None, ...]]|None = array_parts(
                written,
            )

            if (counted is not None):
                self._add_map_array(symbol, counted, length, where)

                continue

            struct:str = written.replace(NAMESPACE_MARK, ".")
            size:ASTNumber|ASTText|None = self._values.get(
                _full_name(struct, SIZE_NAME)
            )

            if ((struct not in self._struct_names) or (size is None)):
                raise ValueError(
                    f"{where}: the type {written} is no struct: write the " +
                    "module, two colons and the struct's name"
                )

            if (size.value != length):
                raise ValueError(
                    f"{where}: {written} is {size.value} bytes and the " +
                    f"variable is {length}"
                )

            self._instances[symbol] = struct

    def declare(
        self,
        trees:Mapping[str, AST],
    ) -> dict[str, DeclaredVariable]:
        """
        Size every variable declared in source, and note each that is an
        array or a struct as one of the map's would be.

        Args:
            trees: each module's text, read, by its full name

        Returns:
            each variable by its full name

        Raises:
            ValueError: when a type is none a variable may be, a length
                        cannot be told, or a struct is given a value
        """
        ret:dict[str, DeclaredVariable] = {}

        for module, tree in trees.items():
            for variable in tree.variables:
                name:str = _full_name(module, variable.name)
                ret[name] = self._declare_one(module, name, variable)
                self._write_bits(tree, name, variable)

        return ret

    def _write_bits(
        self,
        tree:AST,
        name:str,
        variable:ASTVariable,
    ) -> None:
        """
        Where a variable is of a fixed-point type or Char, write what it
        starts with as the integers it is held in, in what sets it.

        Args:
            tree: its module
            name: its full name
            variable: its declaration

        Raises:
            ValueError: when a value does not fit the type
        """
        counted:tuple[str, tuple[int|None, ...]]|None = array_parts(
            variable.type,
        )
        type_:str = variable.type

        if (counted is not None):
            type_ = counted[0]

        if (
            (variable.value is None) or
            ((fixed_parts(type_) is None) and (type_ != CHAR_TYPE))
        ):
            return

        value:ASTNode = self._bits_of(name, variable.value, type_)

        for function in tree.body:
            for statement in function.body:
                if (
                    (function.name == START_NAME) and
                    (statement.target.name == name)
                ):
                    statement.value = value

    def _bits_of(self, name:str, value:ASTNode, type_:str) -> ASTNode:
        """
        Work out a fixed-point or Char value, or a list of them, as the
        integers it is held in.

        Args:
            name: the variable's full name
            value: what is written
            type_: the type of it, or of each element

        Returns:
            the number, the list of numbers

        Raises:
            ValueError: when it does not fit the type, or a Char is not
                        ascii
        """
        ret:ASTNode|None = None

        if (isinstance(value, ASTList)):
            ret = ASTList([
                self._bits_of(name, element, type_)
                for element in value.elements
            ])
        elif ((type_ == CHAR_TYPE) and (isinstance(value, ASTText))):
            if (len(value.text) == 1):
                ret = _typed(value.text.encode("ascii")[0], "UInt8")
            else:
                ret = ASTList([
                    _typed(byte, "UInt8")
                    for byte in value.text.encode("ascii")
                ])
        else:
            ret = self._scalar(name, value, type_)

        return ret

    def _declare_one(
        self,
        module:str,
        name:str,
        variable:ASTVariable,
    ) -> DeclaredVariable:
        """
        Size one variable declared in source.

        Args:
            module: the module it is in
            name: its full name
            variable: its declaration

        Returns:
            what has to be placed

        Raises:
            ValueError: as `declare` says
        """
        written:str = variable.type
        counted:tuple[str, tuple[int|None, ...]]|None = array_parts(written)
        type_:str|None = None
        length:int = 0
        align:int = 1
        format_:str = "uint"
        struct:str = written.replace(NAMESPACE_MARK, ".")

        if (counted is not None):
            element, dims = counted
            counts:list[int|None] = list(dims)

            if (counts[0] is None):
                counts[0] = self._declared_count(name, variable.value)

            type_ = element + "".join(
                f"[{'' if (count is None) else count}]" for count in counts
            )
            size:int = self._element_size(name, element)
            length = size * math.prod(count or 0 for count in counts)
            align = 4 if (NAMESPACE_MARK in element) else size
            self._add_map_array(
                name, (element, tuple(counts)), length, name,
            )
        elif (struct in self._struct_names):
            held:ASTNumber|ASTText|None = self._values.get(
                _full_name(struct, SIZE_NAME)
            )

            if ((held is None) or (variable.value is not None)):
                raise ValueError(
                    f"{name} is a struct, which cannot be given a value " +
                    "where it is declared: assign its fields"
                )

            type_ = written
            length = held.value
            align = 4
            self._instances[name] = struct
        elif ((written != PAD_TYPE) and (field_bytes(written) is not None)):
            length = field_bytes(written)
            align = length
            signed:bool = written.startswith(("Int", "Fixed"))
            format_ = "int" if (signed) else "uint"
        else:
            raise ValueError(
                f"{name}: {written!r} is no type of a variable. They are " +
                "the integers, fixed point, Bool, Char, structs and arrays"
            )

        ret:DeclaredVariable = DeclaredVariable(
            module=module,
            name=variable.name,
            type=type_,
            length=length,
            align=align,
            format=format_,
            starts=(variable.value is not None),
            needs=variable.annotated,
        )

        return ret

    def _declared_count(self, name:str, value:ASTNode|None) -> int:
        """
        Say how long an array is that leaves its first length out.

        Args:
            name: the array's full name
            value: what it starts with, or None

        Returns:
            as many elements as its value has

        Raises:
            ValueError: when its value does not say
        """
        ret:int = 0

        if (isinstance(value, ASTList)):
            ret = len(value.elements)
        elif (isinstance(value, ASTText)):
            ret = len(value.text)

        if (ret == 0):
            raise ValueError(
                f"{name} has no length, and no list or text to tell it from"
            )

        return ret

    def _element_size(self, name:str, element:str) -> int:
        """
        Say how many bytes an element of a declared array takes.

        Args:
            name: the array's full name
            element: the element's type

        Returns:
            its bytes

        Raises:
            ValueError: when no element may be of the type
        """
        charset:str|None = self._element_charset(
            element.replace(NAMESPACE_MARK, "."), "",
        )
        ret:int|None = field_bytes(element)

        if (charset is not None):
            ret = 1
        elif (NAMESPACE_MARK in element):
            held:ASTNumber|ASTText|None = self._values.get(_full_name(
                element.replace(NAMESPACE_MARK, "."), SIZE_NAME,
            ))

            if (held is not None):
                ret = held.value

        if (ret is None):
            raise ValueError(
                f"{name}: {element!r} is no type of an array's element"
            )

        return ret

    def _add_map_array(
        self,
        symbol:str,
        counted:tuple[str, tuple[int|None, ...]],
        length:int,
        where:str,
    ) -> None:
        """
        Note that one of the map's variables is an array, as `type: UInt8[7]`.

        Args:
            symbol: the variable's full name in source
            counted: its element's type, and each length (a first one may
                     be left out, and is worked out from the variable's
                     length)
            length: how many bytes the variable is
            where: where it was written, for an error

        Raises:
            ValueError: when the element is not one a field may be or a
                        struct, or the lengths do not make the variable's
                        length
        """
        element, dims = counted
        fixed:tuple[str, int]|None = fixed_parts(element)

        # A fixed-point number is the bits it is held in, and a Char a byte.
        if (fixed is not None):
            element = fixed[0]
        elif (element == CHAR_TYPE):
            element = BYTE_TYPE

        charset:str|None = self._element_charset(
            element.replace(NAMESPACE_MARK, "."), "",
        )

        if (charset is not None):
            self._charset_arrays[symbol] = charset
            element = BYTE_TYPE

        size:int|None = field_bytes(element)
        kept:int|str = 0

        if (NAMESPACE_MARK in element):
            struct:str = element.replace(NAMESPACE_MARK, ".")
            held:ASTNumber|ASTText|None = self._values.get(
                _full_name(struct, SIZE_NAME)
            )

            if ((struct not in self._struct_names) or (held is None)):
                raise ValueError(
                    f"{where}: the element {element} is no struct: write " +
                    "the module, two colons and the struct's name"
                )

            size = held.value
            kept = struct
        elif ((size is None) or (element == PAD_TYPE)):
            raise ValueError(
                f"{where}: {element!r} is no type of an array's element"
            )
        else:
            kept = size

        counts:list[int|None] = list(dims)

        if (any(count is None for count in counts[1:])):
            raise ValueError(
                f"{where}: only the first length may be left out"
            )

        if (any((count is not None) and (count < 1) for count in counts)):
            raise ValueError(f"{where}: an array has at least one element")

        row:int = size * math.prod(count or 0 for count in counts[1:])

        if (counts[0] is None):
            if (length % row != 0):
                raise ValueError(
                    f"{where}: the variable is {length} bytes, which is no " +
                    f"whole number of rows of {row}"
                )

            counts[0] = length // row

        whole:int = row * (counts[0] or 0)

        if (whole != length):
            raise ValueError(
                f"{where}: {element} with those lengths is {whole} bytes " +
                f"and the variable is {length}"
            )

        self._map_arrays[symbol] = (
            kept,
            tuple(count or 0 for count in counts),
        )
        self._map_types[symbol] = element

    def _instance_field(self, name:str) -> tuple[str, int]|None:
        """
        Say whether a name is a field of an instance, `game.voice.duty`.

        Args:
            name: the full name

        Returns:
            the instance's own name and where the field is in it, or None
        """
        ret:tuple[str, int]|None = None

        for instance, field in self._splits(name):
            key:str = _full_name(self._instances[instance], field)

            if (key in self._derived):
                found:ASTNumber|ASTText = self._values[key]
                ret = (instance, found.value)

        return ret

    def _splits(self, name:str) -> list[tuple[str, str]]:
        """
        Split a name where its front is a map variable that is an instance
        of a struct, so the rest is a field of it, or a field of a field.

        Args:
            name: the full name

        Returns:
            each instance and the field's path after it, shortest instance
            last; none when no front of it is an instance
        """
        ret:list[tuple[str, str]] = []
        parts:list[str] = name.split(".")

        for count in range(len(parts) - 1, 0, -1):
            front:str = ".".join(parts[:count])

            if (front in self._instances):
                ret.append((front, ".".join(parts[count:])))

        return ret

    def _of_a_struct(self, name:str) -> str:
        """
        Say, for an error, that a name is of a struct, which a constant is
        not yet worked out of.

        Args:
            name: the full name

        Returns:
            a sentence to add, or nothing when it is not of a struct
        """
        ret:str = ""

        for struct in self._struct_names:
            if (name.startswith(struct + ".")):
                ret = (
                    f". {name} is where a struct's field is, which a " +
                    "constant cannot be worked out of yet: use it where it " +
                    "is wanted"
                )

        return ret

    def _note_shapes(
        self,
        module:str,
        prefix:str,
        fields:Sequence[Any],
    ) -> None:
        """
        Note each array among a struct's fields, and among the fields of
        each struct it holds once.

        Args:
            module: the module the struct is in
            prefix: the struct's name, and the fields down to these
            fields: the fields (see `structs.Slot`)
        """
        for slot in fields:
            name:str = f"{prefix}.{slot.name}"
            self._field_types[_full_name(module, name)] = slot.type
            charset:str|None = self._charset_fields.get(
                (slot.owner.rpartition(".")[2], slot.name)
            )

            if (charset is not None):
                self._charset_paths[_full_name(module, name)] = charset

            if ((slot.inner is not None) and (len(slot.dims) == 0)):
                self._holders[_full_name(module, name)] = (
                    slot.type if (slot.type in self._struct_names)
                    else _full_name(module, slot.type)
                )

            if (len(slot.dims) > 0):
                element:int|str = slot.size // math.prod(slot.dims)

                if (slot.inner is not None):
                    element = (
                        slot.type if (slot.type in self._struct_names)
                        else _full_name(module, slot.type)
                    )

                self._shapes[_full_name(module, name)] = (element, slot.dims)
                self._shape_types[_full_name(module, name)] = slot.type
            elif (slot.inner is not None):
                self._note_shapes(module, name, slot.inner)

    def _add_structs(self, trees:Mapping[str, AST]) -> None:
        """
        Make a constant of where each field of each struct is, `Channel.duty`,
        and of how big it is, `Channel.SIZE`, once the constants a struct's
        sizes are worked out of have their values.

        Args:
            trees: each module's text, read, by its full name

        Raises:
            ValueError: when a struct is not laid out (see `structs.layouts`)
        """
        import glorp.structs as structs  # noqa: PLC0415

        qualified:dict[str, dict[str, ASTClass]] = {
            module: _qualified(module, tree.structs)
            for module, tree in trees.items()
        }

        for module, tree in trees.items():
            if (len(tree.structs) == 0):
                continue

            tree_names:set[str] = {struct.name for struct in tree.structs}
            given:dict[str, int] = {
                name: value.value for name, value in self._values.items()
                if (isinstance(value, ASTNumber))
            }

            try:
                laid:dict[str, structs.StructLayout] = structs.layouts(
                    tree.structs,
                    given,
                    {
                        name: struct
                        for other, found in qualified.items()
                        if (other != module)
                        for name, struct in found.items()
                    },
                )
            except ValueError as error:
                raise ValueError(f"{module}: {error}") from error

            for layout in laid.values():
                # A struct of another module is that module's to name.
                if (layout.name not in tree_names):
                    continue

                made:dict[str, int] = structs.offsets(layout)
                made[f"{layout.name}.{SIZE_NAME}"] = layout.size

                self._note_shapes(
                    module, f"{layout.name}", layout.fields,
                )
                self._fields_of[_full_name(module, layout.name)] = (
                    layout.fields
                )

                for name, value in made.items():
                    full:str = _full_name(module, name)

                    self._derived.add(full)
                    self._values[full] = _typed(value, None)

    def _work_out_all(self) -> None:
        """
        Work out each constant once what it names is worked out.

        Raises:
            ValueError: when one refers to itself, names what is no
                        constant, or does not fit its type
        """
        waiting_on:dict[str, set[str]] = {}
        needed_by:dict[str, list[str]] = {}

        for name, constant in self._defined.items():
            waiting_on[name] = set()

            for used in _names_in(constant.value, self._defined):
                self._used.add(used)

                if (used not in self._defined):
                    raise ValueError(
                        f"{name} is worked out of {used}, which is no " +
                        "constant: a constant is worked out of numbers " +
                        "and other constants" +
                        self._of_a_struct(used)
                    )

                waiting_on[name].add(used)
                needed_by.setdefault(used, []).append(name)

        # Kahn's order: what waits on nothing is worked out first.
        ready:list[str] = sorted(
            name for name in waiting_on if (len(waiting_on[name]) == 0)
        )

        while (len(ready) > 0):
            name:str = ready.pop()

            if (self._is_table(name)):
                self._tables[name] = self._work_out_table(name)
            else:
                self._values[name] = self._work_out(name)

            for waiting in needed_by.get(name, []):
                waiting_on[waiting].discard(name)

                if (len(waiting_on[waiting]) == 0):
                    ready.append(waiting)

        stuck:list[str] = sorted(
            set(self._defined) - set(self._values) - set(self._tables)
        )

        if (len(stuck) > 0):
            raise ValueError(
                f"{', '.join(stuck)} are worked out of each other, so none " +
                "of them has a value"
            )

    def _work_out(self, name:str) -> ASTNumber|ASTText:
        """
        Work out one constant, whose names are all worked out.

        Args:
            name: its full name

        Returns:
            its number or text, with its type

        Raises:
            ValueError: when it does not fit its type
        """
        constant:ASTConstant = self._defined[name]
        ret:ASTNumber|ASTText = self._scalar(
            name,
            constant.value,
            constant.type,
        )

        return ret

    def _scalar(
        self,
        name:str,
        value:ASTNode,
        type_:str|None,
    ) -> ASTNumber|ASTText:
        """
        Work out one value of a type, whose names are all worked out.

        Args:
            name: what has it, for an error
            value: what it is worked out of
            type_: the type it says, or None

        Returns:
            its number or text, with its type

        Raises:
            ValueError: when it does not fit its type
        """
        # Other constants are their exact values here, not their bits.
        self._working_out = True
        worked:ASTNode = self._arithmetic(value)
        self._working_out = False
        ret:ASTNumber|ASTText|None = None
        fixed:tuple[str, int]|None = None

        if (type_ is not None):
            fixed = fixed_parts(type_)

        # Every name in it is a constant, so it is a number or text.
        if (isinstance(worked, ASTText)):
            ret = _text_of(name, worked.text, type_)
        elif (fixed is not None):
            self._exact[name] = Fraction(worked.value)
            ret = _fixed_of(name, worked.value, type_, fixed)
        elif (isinstance(worked, ASTDecimal)):
            raise ValueError(
                f"{name} is {worked.value}, which has a fraction: give it " +
                "a fixed-point type, as UFixed16F8"
            )
        else:
            ret = _number_of(name, worked.value, type_)

        return ret

    def _is_table(self, name:str) -> bool:
        """
        Say whether a constant is an array.

        Args:
            name: its full name

        Returns:
            True when its type is an array's or its value is a list
        """
        constant:ASTConstant = self._defined[name]
        ret:bool = (
            (isinstance(constant.value, ASTList)) or
            ((constant.type is not None) and
             (array_parts(constant.type) is not None))
        )

        return ret

    def _work_out_table(
        self,
        name:str,
    ) -> tuple[tuple[int, ...], tuple[int|ASTNode, ...], str]:
        """
        Work out an array constant, whose names are all worked out.

        Args:
            name: its full name

        Returns:
            how many elements in each dimension, outermost first, every
            element's number (an address where it is one), the last dimension
            running fastest, and the element's type

        Raises:
            ValueError: when it has no type, a length is wrong, a list is at
                        the wrong depth, a fill has no length, or an element
                        does not fit its type or is text
        """
        constant:ASTConstant = self._defined[name]
        parts:tuple[str, tuple[int|None, ...]]|None = None

        if (constant.type is not None):
            parts = array_parts(constant.type)

        if (parts is None):
            raise ValueError(
                f"{name} is a list or an array, and the type of its elements " +
                "could not be inferred, please declare it, as " +
                f"{name}:UInt8[n] = ..."
            )

        element:str = parts[0]
        counts:list[int|None] = list(parts[1])
        values:list[int|ASTNode] = []

        if (isinstance(constant.value, ASTList)):
            self._flatten(name, constant.value, counts, 0, element, values)
        elif (counts[0] is None):
            raise ValueError(
                f"{name} is a fill with no length: it has to be known in advance"
            )
        else:
            number:ASTNumber|ASTText = self._scalar(
                name, constant.value, element,
            )

            if (isinstance(number, ASTText)):
                raise ValueError(f"{name} is text, which is no array's fill")

            values = [number.value] * math.prod(count or 0 for count in counts)

        shape:tuple[int, ...] = tuple(count or 0 for count in counts)

        return (shape, tuple(values), element)

    def _flatten(
        self,
        name:str,
        node:ASTList,
        counts:list[int|None],
        depth:int,
        element:str,
        into:list[int|ASTNode],
    ) -> None:
        """
        Check a list against the lengths of its type, and add its numbers.

        Args:
            name: the constant, for an error
            node: the list
            counts: each length; a first that is None is set to the list's
            depth: which dimension this list is
            element: the element's type
            into: the numbers so far

        Raises:
            ValueError: as `_work_out_table` says
        """
        wanted:int|None = counts[depth]

        if (wanted is None):
            counts[depth] = len(node.elements)
        elif (wanted != len(node.elements)):
            raise ValueError(
                f"{name} has {len(node.elements)} elements written and a " +
                f"length of {wanted}: there is no padding and no zero fill"
            )

        inner:bool = (depth + 1 < len(counts))

        for place, item in enumerate(node.elements):
            if (inner != isinstance(item, ASTList)):
                raise ValueError(
                    f"{name} is {len(counts)} dimensions, and a list is " +
                    "written to a different depth"
                )

            if (isinstance(item, ASTList)):
                self._flatten(name, item, counts, depth + 1, element, into)
            elif (self._is_address(item)):
                into.append(item)
            else:
                number:ASTNumber|ASTText = self._scalar(
                    f"{name}[{place}]", item, element,
                )

                if (isinstance(number, ASTText)):
                    raise ValueError(f"{name} holds text, which is no element")

                into.append(number.value)

    def _is_address(self, node:ASTNode) -> bool:
        """
        Say whether an element of an array is an address: a part of a name
        (`low(reset)`), which is a place known only when the image is laid
        out.

        Args:
            node: the element

        Returns:
            whether it is

        Raises:
            ValueError: when it is a part of a constant, which is a number
        """
        ret:bool = (
            (isinstance(node, ASTReference)) and
            (not isinstance(node, ASTLabelReference)) and
            (node.part != Part.ALL)
        )

        if ((ret) and (self.is_constant(node.name))):
            raise ValueError(
                f"{node.name} is a constant, which is a number and has no " +
                "part"
            )

        return ret

    def unused(self) -> list[str]:
        """
        List the constants nothing uses.

        Returns:
            their full names, in order
        """
        ret:list[str] = sorted(set(self._defined) - self._used)

        return ret

    def lay_tables(self, block:list[ASTNode], module:str) -> None:
        """
        Write each constant of a body as its label and its bytes.

        Args:
            block: the statements, changed where they stand
            module: the module they are in

        Raises:
            ValueError: when one is no array
        """
        ret:list[ASTNode] = []

        for statement in block:
            for inner in blocks_of(statement):
                self.lay_tables(inner, module)

            if (isinstance(statement, ASTConstant)):
                ret.append(ASTLabel(statement.name))
                ret.append(self._table_data(statement, module))
            else:
                ret.append(statement)

        block[:] = ret

    def _table_data(self, constant:ASTConstant, module:str) -> ASTData:
        """
        Make the data of a constant of a body.

        Args:
            constant: the constant
            module: its module

        Returns:
            the data

        Raises:
            ValueError: when it is no array
        """
        name:str = f"{self.function}.{constant.name}"

        self._spell_constant(constant, module, name)
        self._used.update(_names_in(constant.value))
        self._defined[name] = constant

        if (not self._is_table(name)):
            raise ValueError(
                f"{constant.name} in {self.function} is no array: only an " +
                "array is data in a body, and a number belongs to the module"
            )

        shape, values, element = self._work_out_table(name)
        del self._defined[name]

        ret:ASTData = _data_of(values, element)

        return ret

    def table_of(self, name:str) -> tuple[ASTData, int]:
        """
        Make the data of one of the module's arrays, to be put in the image.

        Args:
            name: its full name

        Returns:
            the data, and how many bytes it is
        """
        shape, values, element = self._tables[name]
        ret:ASTData = _data_of(values, element)

        return (ret, ret.length)

    def table_bank(self, name:str) -> str|None:
        """
        Say which bank an array asks to be placed in: its annotation
        `bank(name)` or `bank(number)`.

        Args:
            name: the array's full name

        Returns:
            what is in the brackets, or None when it asks for none

        Raises:
            ValueError: when it has more than one
        """
        found:list[str] = []

        for annotation in self._defined[name].annotated:
            parsed:re.Match[str]|None = BANK_ANNOTATION.fullmatch(annotation)

            if (parsed is not None):
                found.append(parsed.group(1))

        if (len(found) > 1):
            raise ValueError(f"{name} asks for more than one bank")

        ret:str|None = (found[0] if (found) else None)

        return ret

    def _use_table(self, name:str) -> None:
        """
        Note that the function being worked on names an array as a place.

        Args:
            name: the array's full name
        """
        self._used.add(name)
        self.table_uses.setdefault(self._user, set()).add(name)

    def _is_known(self, node:ASTNode) -> bool:
        """
        Say whether an index is worked out when building: numbers,
        constants and arithmetic on them.

        Args:
            node: the index

        Returns:
            True when it is
        """
        ret:bool = isinstance(node, ASTNumber)

        match node:
            case ASTReference():
                ret = self.is_constant(node.name)
            case ASTUnaryOperation():
                ret = self._is_known(node.operand)
            case ASTBinaryOperation():
                ret = (
                    (self._is_known(node.left)) and
                    (self._is_known(node.right))
                )
            case ASTSubscript():
                ret = (
                    (node.name in self._tables) and
                    (self._is_known(node.index))
                )
            case _:
                pass

        return ret

    def _indexes_known(self, node:ASTSubscript) -> bool:
        """
        Say whether every index of an element is worked out when building.

        Args:
            node: the element

        Returns:
            True when each is
        """
        ret:bool = True
        base:ASTNode = node

        while (isinstance(base, ASTSubscript)):
            ret = ((ret) and (self._is_known(base.index)))
            base = base.base

        return ret

    def _table_element(self, node:ASTSubscript) -> None:
        """
        Note where an element of a module's array is, at an index known only
        when running: the array is read from the image, as one of the map's
        is read.

        Args:
            node: the element, changed where it stands
        """
        name:str = node.name
        shape, _, element = self._tables[name]

        self._use_table(name)

        # It is an array of the map's for as long as this takes.
        self._map_arrays[name] = (field_bytes(element), shape)
        self._map_types[name] = element
        self._place_path(node)
        del self._map_arrays[name]
        del self._map_types[name]

    def put_in(self, block:list[ASTNode]) -> None:
        """
        Put constants in where a block of statements names them, and work
        out arithmetic in its operands and data.

        Args:
            block: the statements, changed where they stand

        Raises:
            ValueError: when a constant is assigned to or called, or
                        arithmetic is on a place
        """
        for statement in block:
            match statement:
                case ASTInstruction():
                    statement.operands = [
                        self._machine(value, statement.isa)
                        for value in statement.operands
                    ]
                case ASTData() if (self._charset(statement.format) is not None):
                    statement.values = self._encoded(
                        statement.format,
                        statement.values,
                    )
                    statement.format = CHARSET_DATA_FORMAT
                case ASTData():
                    statement.values = [
                        self._datum(value, statement.format)
                        for value in statement.values
                    ]
                case ASTAssignment():
                    self._refuse_target(statement.target)

                    if (
                        (self._is_place(statement.target)) or
                        (
                            (isinstance(statement.target, ASTReference)) and
                            (self._portable_array(statement.target.name)
                             is not None)
                        ) or
                        (isinstance(statement.target, ASTFunctionCall))
                    ):
                        statement.target = self._portable(statement.target)

                    statement.value = self._portable(statement.value)
                case ASTCompareBranch() | ASTRegisterOperation():
                    # It has no instruction set of its own: that only says
                    # which values are places, for a warning.
                    statement.operand = self._machine(statement.operand, "")
                case ASTLoop():
                    self.put_in([statement.test])
                    self.put_in(statement.body)
                case ASTReturn() if (statement.value is not None):
                    statement.value = self._portable(statement.value)
                case ASTFunctionCall():
                    self._portable(statement)
                case ASTIf():
                    statement.condition = self._portable(statement.condition)
                    self.put_in(statement.body)
                    self.put_in(statement.otherwise)
                case ASTWhile():
                    statement.condition = self._portable(statement.condition)
                    self.put_in(statement.body)
                case _:
                    pass

    def _refuse_target(self, target:ASTReference) -> None:
        """
        Refuse an assignment or call to a constant.

        Args:
            target: what is assigned to or called

        Raises:
            ValueError: when it is a constant
        """
        if (self.is_constant(target.name)):
            raise ValueError(
                f"{target.name} is a constant, so it cannot be assigned to " +
                "or called"
            )

    def _machine(self, node:ASTNode, isa:str) -> ASTNode:
        """
        Put constants into an instruction's operand, and work out its
        arithmetic.

        Args:
            node: the operand
            isa: the instruction set it is of

        Returns:
            the operand, worked out

        Raises:
            ValueError: when arithmetic is on a place
        """
        ret:ASTNode = _as_number(self._arithmetic(node))

        # An operand's kind says which of its values are places.
        if (isinstance(node, ASTOperand)):
            taken:tuple[int, ...] = self._places.get(isa, {}).get(
                node.kind,
                (),
            )
            worked:list[ASTNode] = []

            for index, value in enumerate(node.values):
                worked.append(_as_number(self._arithmetic(value)))

                if (index in taken):
                    self._warn_of_place(node.kind, value, worked[-1])

            node.values = worked
            ret = node

        return ret

    def _charset(self, name:str) -> dict[str, int]|None:
        """
        Find a charset: a struct or class whose statics `CHARS` (text) and,
        when the codes are not the characters' places, `CODES` (a list of
        numbers, as many as the characters) say each character's byte.

        Args:
            name: the class's name, as written

        Returns:
            each character and its code, or None when the name is no
            charset

        Raises:
            ValueError: when two classes of that name are charsets, or the
                        statics are not written plainly or do not agree
        """
        chars:str|None = self._chars_name(name)
        ret:dict[str, int]|None = None

        if (chars is not None):
            if (chars not in self._charsets):
                self._charsets[chars] = self._charset_of(chars)

            ret = self._charsets[chars]

        return ret

    def _chars_name(self, name:str) -> str|None:
        """
        Find the `CHARS` of a charset by the class's name as written.

        Args:
            name: the class's name

        Returns:
            the full name of its `CHARS`, or None when the name is no charset

        Raises:
            ValueError: when two classes of that name are charsets
        """
        found:list[str] = sorted(
            full for full in self._defined
            if (
                (
                    (full == f"{name}.{CHARS_STATIC}") or
                    (full.endswith(f".{name}.{CHARS_STATIC}"))
                ) and
                (isinstance(self._defined[full].value, ASTText))
            )
        )
        here:str = self.function.rpartition(".")[0]
        near:list[str] = [
            full for full in found if (full == f"{here}.{name}.{CHARS_STATIC}")
        ]
        ret:str|None = None

        if ((len(near) == 0) and (len(found) > 1)):
            raise ValueError(
                f"{name} is a charset in more than one module: " +
                f"{', '.join(found)}"
            )

        if (len(found) > 0):
            ret = (near or found)[0]

        return ret

    def _element_charset(self, element:str, module:str) -> str|None:
        """
        Say which charset an array's element type is: a class that is a
        charset and has no fields, so that an element is a byte of it.

        Args:
            element: the element's type, as written
            module: the module that wrote it, whose own class comes first

        Returns:
            the charset's name, or None when the element is no charset
        """
        ret:str|None = None
        before:str = self.function
        self.function = f"{module}."
        chars:str|None = self._chars_name(element)
        self.function = before

        if (
            (chars is not None) and
            (chars[:-len(CHARS_STATIC) - 1] not in self._fielded)
        ):
            ret = element

        return ret

    def _bytes_type(
        self,
        type_:str,
        module:str,
    ) -> tuple[str, str|None]:
        """
        Write a type that is an array of a charset as the array of bytes it
        is.

        Args:
            type_: a type, which may be a reference
            module: the module that wrote it

        Returns:
            the type, and the charset it named; the type unchanged and None
            when it named none
        """
        inner:str = type_.removeprefix(REFERENCE_MARK)
        parts:tuple[str, tuple[int|None, ...]]|None = array_parts(inner)
        ret:tuple[str, str|None] = (type_, None)

        if (parts is not None):
            charset:str|None = self._element_charset(parts[0], module)

            if (charset is not None):
                mark:str = type_[:len(type_) - len(inner)]
                ret = (mark + BYTE_TYPE + inner[len(parts[0]):], charset)

        return ret

    def _spelled(self, value:ASTNode, charset:str, module:str) -> ASTNode:
        """
        Write each text of a value as the list of its characters' bytes.

        Args:
            value: a value of an array of a charset
            charset: the charset's name
            module: the module that wrote it

        Returns:
            the value with no text in it

        Raises:
            ValueError: when a text is empty or has a character the charset
                        lacks
        """
        ret:ASTNode = value

        match value:
            case ASTFunctionCall() if (
                (value.name == charset) and
                (len(value.arguments) == 1) and
                (isinstance(value.arguments[0], ASTText))
            ):
                ret = self._spelled(value.arguments[0], charset, module)
            case ASTText():
                if (value.text == ""):
                    raise ValueError(
                        f"Text of no characters is no array of {charset}"
                    )

                before:str = self.function
                self.function = f"{module}."
                ret = ASTList([
                    _typed(self._code(charset, character), BYTE_TYPE)
                    for character in value.text
                ])
                self.function = before
            case ASTList():
                # Text among numbers runs on with them, as in data, which is
                # how a terminator is written. Texts alone are rows.
                is_run:bool = any(
                    isinstance(element, (ASTNumber, ASTReference))
                    for element in value.elements
                )
                elements:list[ASTNode] = []

                for element in value.elements:
                    spelled:ASTNode = self._spelled(element, charset, module)

                    if ((is_run) and (isinstance(element, ASTText))):
                        elements.extend(spelled.elements)
                    else:
                        elements.append(spelled)

                ret = ASTList(elements)
            case _:
                pass

        return ret

    def _spell_value(
        self,
        value:ASTNode,
        charset:str|None,
        module:str,
        what:str,
    ) -> ASTNode:
        """
        Spell a value that is given to a charset's array, and refuse text
        given to anything else that is an array.

        Args:
            value: the value
            charset: the charset of what it is given to, or None
            module: the module that wrote it
            what: what it is given to, for an error

        Returns:
            the value, with no text where a charset spelled it

        Raises:
            ValueError: when there is text and no charset
        """
        ret:ASTNode = value

        if (charset is not None):
            ret = self._spelled(value, charset, module)
        elif (_holds_text(value)):
            raise ValueError(
                f"{what} is given text, and no charset says what its bytes " +
                "are: declare it as an array of one, as Name[] with a class " +
                "that is a charset"
            )

        return ret

    def _spell_constant(
        self,
        constant:ASTConstant,
        module:str,
        name:str,
    ) -> None:
        """
        Spell a constant or static that is an array of a charset.

        Args:
            constant: the constant, changed where it stands
            module: its module
            name: its full name

        Raises:
            ValueError: when its type is an array of a class that is no
                        charset, or it is given text with no charset
        """
        parts:tuple[str, tuple[int|None, ...]]|None = None
        charset:str|None = None

        if (constant.type is not None):
            constant.type, charset = self._bytes_type(constant.type, module)
            parts = array_parts(constant.type)

        # Text with no array for a type is a constant of text, as it was.
        if ((parts is not None) or (isinstance(constant.value, ASTList))):
            constant.value = self._spell_value(
                constant.value, charset, module, name,
            )

        if ((parts is not None) and (is_struct_type(parts[0]))):
            raise ValueError(
                f"{name}: {parts[0]} is no type of a constant's elements"
            )

    def _spell_fields(self, struct:ASTClass, module:str) -> None:
        """
        Spell each array field of a struct that is of a charset.

        Args:
            struct: the struct, changed where it stands
            module: its module

        Raises:
            ValueError: when a field of a struct has a value of its own, or
                        text is given to what is no charset
        """
        for field in struct.fields:
            if (len(field.dims) == 0):
                continue

            charset:str|None = self._element_charset(field.type, module)
            what:str = f"{struct.name}.{field.name}"

            if (charset is not None):
                field.type = BYTE_TYPE
                self._charset_fields[(struct.name, field.name)] = charset

            if (field.default is not None):
                if ((is_struct_type(field.type)) and (charset is None)):
                    raise ValueError(
                        f"{what} is a {field.type}, which takes no value of " +
                        "its own: its fields have theirs"
                    )

                field.default = self._spell_value(
                    field.default, charset, module, what,
                )

    def _spell_function(self, function:ASTFunctionDef, module:str) -> None:
        """
        Spell a function's declarations of charset arrays, and what is
        assigned to them and to the map's.

        Args:
            function: the function, changed where it stands
            module: its module

        Raises:
            ValueError: when text is given to what is no array of a charset
        """
        locals_:dict[str, str] = {}

        for parameter in function.parameters:
            if (parameter.type is not None):
                parameter.type = self._bytes_type(parameter.type, module)[0]

        if (function.result is not None):
            function.result = self._bytes_type(function.result, module)[0]

        singles:dict[str, str] = {}

        # Every declaration first, as a name is one for all of the body.
        for node in statements_in(function.body):
            if ((isinstance(node, ASTAssignment)) and (node.type)):
                if (self._element_charset(node.type, module) is not None):
                    singles[node.target.name] = node.type
                    node.type = BYTE_TYPE

                node.type, charset = self._bytes_type(node.type, module)

                if (charset is not None):
                    locals_[node.target.name] = charset

        for node in statements_in(function.body):
            if (not isinstance(node, ASTAssignment)):
                continue

            charset:str|None = None

            if (isinstance(node.target, ASTReference)):
                charset = self._target_charset(node.target.name, locals_)

            if (
                (isinstance(node.target, ASTReference)) and
                (node.target.name in singles) and
                (isinstance(node.value, ASTText))
            ):
                node.value = ASTFunctionCall(
                    ASTReference(singles[node.target.name]), [node.value],
                )

            node.value = self._spell_value(
                node.value, charset, module, node.target.name,
            )

    def _target_charset(
        self,
        name:str,
        locals_:Mapping[str, str],
    ) -> str|None:
        """
        Say which charset a whole array that is assigned to is of.

        Args:
            name: what is assigned to
            locals_: each local array of a charset, and the charset

        Returns:
            the charset, or None
        """
        ret:str|None = locals_.get(name, self._charset_arrays.get(name))

        if (ret is None):
            for instance, field in self._splits(name):
                key:str = _full_name(self._instances[instance], field)

                if (key in self._charset_paths):
                    ret = self._charset_paths[key]

        return ret

    def _spell_declarations(self, trees:Mapping[str, AST]) -> None:
        """
        Spell every constant, static and field that is an array of a charset,
        before anything is worked out of them.

        Args:
            trees: each module's text, read, by its full name
        """
        for module, tree in trees.items():
            for constant in tree.constants:
                self._spell_constant(
                    constant, module, _full_name(module, constant.name),
                )

            for struct in tree.structs:
                for static in struct.statics:
                    # The statics that make a charset are not one's arrays.
                    if (static.name not in (CHARS_STATIC, CODES_STATIC)):
                        self._spell_constant(
                            static,
                            module,
                            _full_name(module, f"{struct.name}.{static.name}"),
                        )

                self._spell_fields(struct, module)

    def _charset_of(self, chars_name:str) -> dict[str, int]:
        """
        Read a charset's statics.

        Args:
            chars_name: the full name of its `CHARS`

        Returns:
            each character and its code

        Raises:
            ValueError: when the codes are not a list of as many bytes as
                        there are characters, or a character is twice
        """
        chars:str = self._defined[chars_name].value.text
        codes_name:str = chars_name[:-len(CHARS_STATIC)] + CODES_STATIC
        codes:list[int] = list(range(len(chars)))

        if (codes_name in self._defined):
            value:ASTNode = self._defined[codes_name].value

            if (
                (not isinstance(value, ASTList)) or
                (not all(
                    isinstance(element, ASTNumber)
                    for element in value.elements
                ))
            ):
                raise ValueError(
                    f"{codes_name} is written as a list of numbers"
                )

            codes = [element.value for element in value.elements]

        if (len(codes) != len(chars)):
            raise ValueError(
                f"{codes_name} has {len(codes)} codes for {len(chars)} " +
                "characters"
            )

        if (len(set(chars)) != len(chars)):
            raise ValueError(f"{chars_name} has a character twice")

        for code in codes:
            if (not integers.fits(code, BYTE_TYPE)):
                raise ValueError(f"{codes_name} has {code}, which is no byte")

        ret:dict[str, int] = dict(zip(chars, codes))

        return ret

    def _character(self, name:str, text:str) -> ASTNumber:
        """
        Make the code of one character in a charset.

        Args:
            name: the charset's name
            text: the character

        Returns:
            its code, a byte

        Raises:
            ValueError: when it is not one character, or is not in the
                        charset
        """
        if (len(text) != 1):
            raise ValueError(
                f"{name}(\"{text}\") is {len(text)} characters: one is a " +
                "number, and text of more is written as data"
            )

        ret:ASTNumber = _typed(self._code(name, text), BYTE_TYPE)

        return ret

    def _characters(self, name:str, text:str) -> ASTNode:
        """
        Make what a charset call on a text gives: the code of one character,
        or the list of the codes of several, in a portable body.

        Args:
            name: the charset's name
            text: the text

        Returns:
            a byte for one character, a list of bytes for more

        Raises:
            ValueError: when the text is empty or has a character the
                        charset lacks
        """
        ret:ASTNode

        if (len(text) > 1):
            ret = ASTList([self._character(name, one) for one in text])
        else:
            ret = self._character(name, text)

        return ret

    def _code(self, name:str, character:str) -> int:
        """
        Look a character up in a charset.

        Args:
            name: the charset's name
            character: the character

        Returns:
            its code

        Raises:
            ValueError: when the charset has none
        """
        codes:dict[str, int] = self._charset(name)

        if (character not in codes):
            raise ValueError(
                f"\"{character}\" is not in the charset {name}: it cannot " +
                "be resolved"
            )

        return codes[character]

    def _encoded(self, name:str, values:list[ASTNode]) -> list[ASTNode]:
        """
        Write data of a charset as its bytes.

        Args:
            name: the charset's name, which is the data's format
            values: text and numbers

        Returns:
            a byte for each character, the numbers as they were

        Raises:
            ValueError: when a character is not in the charset
        """
        ret:list[ASTNode] = []

        for value in values:
            worked:ASTNode = self._arithmetic(value)

            if (isinstance(worked, ASTText)):
                ret.extend(
                    _typed(self._code(name, character), BYTE_TYPE)
                    for character in worked.text
                )
            else:
                ret.append(_as_number(worked))

        return ret

    def _datum(self, node:ASTNode, format_:str) -> ASTNode:
        """
        Put constants into one value of data, and work out its arithmetic.

        Args:
            node: the value
            format_: the data's format

        Returns:
            the value, worked out: text stays text in a format of text

        Raises:
            ValueError: when it is text where text cannot go, or arithmetic
                        is on a place
        """
        ret:ASTNode = self._arithmetic(node)

        # Text stays text only where the format is text's.
        if ((format_ not in TEXT_FORMATS) or (not isinstance(ret, ASTText))):
            ret = _as_number(ret)

        return ret

    def _warn_of_place(
        self,
        kind:str,
        written:ASTNode,
        worked:ASTNode,
    ) -> None:
        """
        Warn of a place that is worked out of constants alone, as a
        constant is a number and a place belongs in the map.

        Args:
            kind: the operand's kind
            written: the value as it was written
            worked: the value worked out
        """
        named:list[str] = [
            name for name in _names_in(written) if (self.is_constant(name))
        ]

        if ((len(named) > 0) and (isinstance(worked, ASTNumber))):
            self.warnings.append(Diagnostic(
                f"{self.function}: {kind}() is a place, and {named[0]} is " +
                "a constant, which is a number: name the place in the map",
                Level.ALWAYS,
                Level.ALL,
            ))

    def _portable(self, node:ASTNode) -> ASTNode:
        """
        Put constants into a portable expression. Its arithmetic is left as
        it is, as the portable level's integers wrap.

        Args:
            node: the expression

        Returns:
            the expression, with each constant a typed number

        Raises:
            ValueError: when a constant is called
        """
        ret:ASTNode = node

        match node:
            case ASTSubscript() if (
                (node.name in self._tables) and
                (self._indexes_known(node))
            ):
                ret = _as_number(self._subscripted(node))
            case ASTSubscript() if (node.name in self._tables):
                self._table_element(node)
            case ASTFunctionCall() if (
                (node.name in (REFERENCE_WORD, STAR_WORD)) and
                (isinstance(node.arguments[0], ASTSubscript)) and
                (node.arguments[0].name in self._tables)
            ):
                raise ValueError(
                    f"{node.arguments[0].name} is a constant, in the image: " +
                    "it cannot be given by reference"
                )
            case ASTReference() if (
                self._portable_array(node.name) is not None
            ):
                start, element, dims, type_ = self._portable_array(node.name)

                if (isinstance(element, str)):
                    raise ValueError(
                        f"{node.name}: portable code cannot read a struct " +
                        "as an element, only a number"
                    )

                self._used.add(start.name)
                node.annotations[ARRAY_WHOLE] = (start, type_, dims)
            case ASTReference() | ASTSubscript() | ASTMember() if (
                self._is_place(node)
            ):
                self._place_path(node)
            case ASTSubscript():
                node.index = self._portable(node.index)
            case ASTMember():
                pass
            case ASTList():
                node.elements = [
                    self._portable(element) for element in node.elements
                ]
            case ASTReference() if (self._instance_field(node.name)):
                raise ValueError(
                    f"{node.name} is a field of a struct's instance, which " +
                    "portable code cannot read yet: the machine level can"
                )
            case ASTReference() if (self.is_constant(node.name)):
                ret = _as_number(self._constant(node))
            case ASTFunctionCall() if (
                (len(node.arguments) == 1) and
                (isinstance(node.arguments[0], ASTText)) and
                (self._charset(node.name) is not None)
            ):
                ret = self._characters(node.name, node.arguments[0].text)
            case ASTUnaryOperation():
                node.operand = self._portable(node.operand)
            case ASTBinaryOperation():
                node.left = self._portable(node.left)
                node.right = self._portable(node.right)
            case ASTFunctionCall() if (
                (node.name in (REFERENCE_WORD, STAR_WORD)) and
                (self._is_given_place(node.arguments[0]))
            ):
                self._place_path(node.arguments[0], True)
            case ASTFunctionCall():
                self._refuse_target(node.reference)
                node.arguments = [
                    self._portable(argument) for argument in node.arguments
                ]
            case _:
                pass

        return ret

    def write_values(self, block:list[ASTNode]) -> None:
        """
        Write each copy of a class value, and each new one's start values,
        out field by field.

        Args:
            block: a function's body or one in it, changed where it stands

        Raises:
            ValueError: when a field cannot be copied
        """
        written:list[ASTNode] = []

        for node in block:
            if (CLASS_COPY in node.annotations):
                class_:str = node.annotations[CLASS_COPY]
                source:str = node.value.name

                if (self._instances.get(source) != class_):
                    raise ValueError(
                        f"{source} is no {class_}, and only one of those " +
                        "can be copied to another"
                    )

                written.extend(self._copied(
                    node.target.name, source, self._fields_of[class_],
                ))
            elif (CLASS_NEW in node.annotations):
                written.extend(_started(
                    node.target.name,
                    self._fields_of[node.annotations[CLASS_NEW]],
                ))
            else:
                if (isinstance(node, (ASTIf, ASTWhile))):
                    self.write_values(node.body)

                if (isinstance(node, ASTIf)):
                    self.write_values(node.otherwise)

                written.append(node)

        block[:] = written

    def _copied(
        self,
        target:str,
        source:str,
        fields_:tuple,
    ) -> list[ASTNode]:
        """
        Write the copy of each field of one class value onto another's.

        Args:
            target: the name of the one written
            source: the name of the one read
            fields_: their fields (see `structs.Slot`)

        Returns:
            the assignments

        Raises:
            ValueError: when a field is an array of classes
        """
        ret:list[ASTNode] = []

        for slot in fields_:
            if (slot.type == PAD_TYPE):
                continue

            to:str = f"{target}.{slot.name}"
            from_:str = f"{source}.{slot.name}"

            if ((slot.inner is not None) and (len(slot.dims) > 0)):
                raise ValueError(
                    f"{slot.name} is an array of classes, which cannot be " +
                    "copied yet"
                )

            if (slot.inner is not None):
                ret.extend(self._copied(to, from_, slot.inner))
            elif (len(slot.dims) > 0):
                for place in itertools.product(*map(range, slot.dims)):
                    ret.append(ASTAssignment(
                        _element(to, place), _element(from_, place),
                    ))
            else:
                ret.append(ASTAssignment(
                    ASTReference(to), ASTReference(from_),
                ))

        return ret

    def size_stores(self, body:list[ASTNode]) -> None:
        """
        Make the space of each class held by value as long as its class, in
        whole words, so that every field is aligned.

        Args:
            body: a function's body, changed where it stands
        """
        for node in statements_in(body):
            if (CLASS_STORE in node.annotations):
                class_:str = node.annotations[CLASS_STORE]
                size:int = self._values[_full_name(class_, SIZE_NAME)].value
                node.type = f"UInt32[{max(1, (size + 3) // 4)}]"

    def take(
        self,
        taken:Mapping[str, str],
        pointed:Mapping[str, str]|None=None,
    ) -> None:
        """
        Set which parameters of the function being worked on are structs
        taken by reference, and which names are pointers to a struct.

        Args:
            taken: each one's name and its struct's full name
            pointed: each pointer's name and the struct's full name; its
                     fields are places, and the pointer is no struct
        """
        for name in self._taken:
            del self._instances[name]

        self._taken = [*taken, *(pointed or {})]
        self._pointer_names = set(pointed or {})
        self._instances.update(taken)
        self._instances.update(pointed or {})

    def _is_given_place(self, node:ASTNode) -> bool:
        """
        Say whether what `&` is written before is a place in the map, or a
        struct that is passed in: an element or field, or a struct itself.

        Args:
            node: what follows `&`

        Returns:
            whether it is
        """
        ret:bool = self._is_place(node)

        if ((not ret) and (isinstance(node, ASTReference))):
            start:tuple|None = self._path_start(node.name)
            ret = ((start is not None) and (start[1][0] == "struct"))

        return ret

    def _portable_array(
        self,
        name:str,
    ) -> tuple[ASTReference, int|str, tuple[int, ...], str]|None:
        """
        Say whether a name is an array that portable code reads and writes
        in place: one of the map's, or an array field of an instance of a
        struct in the map (`game.voice.table`).

        Args:
            name: the full name

        Returns:
            where it starts (the map variable and how far past it), what an
            element is (its bytes, or a struct's name), its lengths and its
            element's type; or None
        """
        ret:tuple[ASTReference, int|str, tuple[int, ...], str]|None = None

        if (name in self._map_arrays):
            element, dims = self._map_arrays[name]
            ret = (
                ASTReference(name, 0),
                element,
                dims,
                self._map_types[name],
            )
        else:
            for instance, field in self._splits(name):
                key:str = _full_name(self._instances[instance], field)

                if (key in self._shapes):
                    element, dims = self._shapes[key]
                    ret = (
                        ASTReference(instance, self._values[key].value),
                        element,
                        dims,
                        self._shape_types.get(key, ""),
                    )

        return ret

    def _path_start(self, name:str) -> tuple[ASTReference, tuple]|None:
        """
        Say whether a name starts a place that portable code reads and
        writes in place, and where, and what is there.

        Args:
            name: the full name

        Returns:
            where it starts (the map variable and how far past it) and its
            shape: ("array", element, lengths, type), ("struct", name) or
            ("leaf", type); or None
        """
        ret:tuple[ASTReference, tuple]|None = None
        array:tuple|None = self._portable_array(name)

        if ((name in self._instances) and (name not in self._pointer_names)):
            ret = (ASTReference(name, 0), ("struct", self._instances[name]))
        elif (array is not None):
            origin, element, dims, type_ = array
            ret = (origin, ("array", element, dims, type_))
        else:
            for instance, field in self._splits(name):
                key:str = _full_name(self._instances[instance], field)

                if (key in self._derived):
                    origin = ASTReference(instance, self._values[key].value)

                    if (key in self._holders):
                        ret = (origin, ("struct", self._holders[key]))
                    else:
                        ret = (
                            origin,
                            ("leaf", self._field_types.get(key, "")),
                        )

        return ret

    def _is_place(self, node:ASTNode) -> bool:
        """
        Say whether a node is a place in the map for portable code: a
        field of an instance, an element of an array of the map or of a
        struct, a field of an element, or a row of an array.

        Args:
            node: the node

        Returns:
            whether it is
        """
        ret:bool = False
        base:ASTNode = node

        while (isinstance(base, (ASTSubscript, ASTMember))):
            base = base.base

        if (isinstance(base, ASTReference)):
            start:tuple|None = self._path_start(base.name)

            ret = (
                (start is not None) and
                ((base is not node) or (start[1][0] == "leaf"))
            )

        return ret

    def _place_path(self, node:ASTNode, struct_ok:bool=False) -> None:
        """
        Note where a place in the map is, for the portable level to load or
        store it: the variable it is in, moved on by each index and field
        known when building, and each index that is not with its step in
        bytes. An index known when building is checked here. A place that is
        an array (a row, or a struct's array field) is marked as one, with
        the lengths that are left.

        Args:
            node: the place, changed where it stands
            struct_ok: whether the place may be a struct, which is then
                       marked, as it is when it is given by reference

        Raises:
            ArrayIndexError: when an index known now is past the end
            ValueError: when an index is where no array is, a field where
                        no struct is, or the place is a struct or an array
                        of structs
        """
        steps:list[ASTNode] = []
        base:ASTNode = node

        while (isinstance(base, (ASTSubscript, ASTMember))):
            steps.insert(0, base)
            base = base.base

        name:str = base.name
        origin, shape = self._path_start(name)
        delta:int = origin.addend
        terms:list[tuple[ASTNode, int]] = []

        for step in steps:
            if (isinstance(step, ASTSubscript)):
                if (shape[0] != "array"):
                    raise ValueError(f"{name}: an index is where no array is")

                _, element, dims, type_ = shape
                step.index = self._portable(step.index)
                stride:int = self._size_of(element) * math.prod(dims[1:])

                if (isinstance(step.index, ASTNumber)):
                    _check_index(name, step.index.value, dims[0])
                    delta += step.index.value * stride
                else:
                    terms.append((step.index, stride))

                if (len(dims) > 1):
                    shape = ("array", element, dims[1:], type_)
                elif (isinstance(element, str)):
                    shape = ("struct", element)
                else:
                    shape = ("leaf", type_)
            else:
                if (shape[0] != "struct"):
                    raise ValueError(
                        f"{name}: .{step.member} is where no struct is"
                    )

                key:str = _full_name(shape[1], step.member)

                if (key not in self._derived):
                    raise ValueError(f"{shape[1]} has no field {step.member}")

                delta += self._values[key].value

                if (key in self._shapes):
                    shape = (
                        "array",
                        *self._shapes[key],
                        self._shape_types.get(key, ""),
                    )
                elif (key in self._holders):
                    shape = ("struct", self._holders[key])
                else:
                    shape = ("leaf", self._field_types.get(key, ""))

        if ((shape[0] == "struct") and (struct_ok)):
            node.annotations[PLACE_STRUCT] = shape[1]
            shape = ("leaf", "UInt8")

        if (shape[0] == "struct"):
            raise ValueError(
                f"{name} here is a struct, which portable code cannot " +
                "read as a whole: name a field of it, or give it by " +
                f"reference with {REFERENCE_MARK}"
            )

        if ((shape[0] == "array") and (isinstance(shape[1], str))):
            raise ValueError(
                f"{name}: portable code cannot read a struct as an " +
                "element, only a number"
            )

        node.annotations[ARRAY_PLACE] = (
            ASTReference(origin.name, delta),
            integers.integer_holding(shape[-1]),
            terms,
        )

        if (shape[0] == "array"):
            node.annotations[ARRAY_ROW] = tuple(shape[2])

    def _constant(self, node:ASTReference) -> ASTNumber|ASTText:
        """
        Make the number or text a reference to a constant stands for.

        Args:
            node: the reference

        Returns:
            a new node of it, with the constant's type

        Raises:
            ValueError: when it is of a part of the constant, or has an
                        addend and is text
        """
        if (node.part != Part.ALL):
            raise ValueError(
                f"{node.part.value}({node.name}) is of a constant, which " +
                "is a number with no parts: work it out with & and >>"
            )

        self._used.add(node.name)

        if (node.name in self._tables):
            raise ValueError(
                f"{node.name} is an array, so it is no number: write which " +
                f"element, as {node.name}[0]"
            )

        found:ASTNumber|ASTText = self._values[node.name]
        ret:ASTNumber|ASTText|None = None

        if ((self._working_out) and (node.name in self._exact)):
            ret = ASTDecimal(self._exact[node.name] + node.addend)
        elif (isinstance(found, ASTText)):
            if (node.addend != 0):
                _refuse_text(Operator.ADD, found)

            ret = ASTText(found.text)
            ret.annotations[CONSTANT_TYPE] = found.annotations[CONSTANT_TYPE]
        else:
            ret = _typed(found.value + node.addend, _type_of(found))

        return ret

    def _subscripted(self, node:ASTNode) -> ASTNode:
        """
        Work out an element of an array that is known when building, or a
        field of one: of an array constant, a number; of an array in the
        map or a field of a struct, a name and how far past it.

        Args:
            node: the subscript or member, of a name, indexes and fields
                  worked out when building

        Returns:
            a number, or a name with its addend

        Raises:
            ArrayIndexError: when an index is past the end, or below zero
            ValueError: when an index is not worked out when building, the
                        name is no array known when building, there are more
                        indexes than lengths, or a field is not the struct's
        """
        steps:list[tuple[str, ASTNode|str]] = []
        base:ASTNode = node

        while (isinstance(base, (ASTSubscript, ASTMember))):
            if (isinstance(base, ASTSubscript)):
                steps.insert(0, ("index", base.index))
            else:
                steps.insert(0, ("member", base.member))

            base = base.base

        name:str = base.name

        if (name in self._tables):
            self._used.add(name)
            ret:ASTNode = self._element_of(
                name,
                [self._index_of(name, item) for kind, item in steps
                 if (kind == "index")],
                any(kind == "member" for kind, _ in steps),
            )
        else:
            found:tuple[ASTNode, tuple] | None = self._start(name)

            if (found is None):
                raise ValueError(
                    f"{name} is no array known when building: only an array " +
                    "constant, an array in the map and an array field of a " +
                    "struct are"
                )

            ret = self._follow(name, found, steps)

        return ret

    def _index_of(self, name:str, index:ASTNode|str) -> int:
        """
        Work out an index.

        Args:
            name: the array, for an error
            index: the index, worked out when building

        Returns:
            the number

        Raises:
            ValueError: when it is not a number when building
        """
        worked:ASTNode = self._arithmetic(index)

        if (not isinstance(worked, ASTNumber)):
            raise ValueError(
                f"An index of {name} is not worked out when building: " +
                "write a number, or a constant"
            )

        return worked.value

    def _start(self, name:str) -> tuple[ASTNode, tuple]|None:
        """
        Say where an array that is not a constant starts, and what it is.

        Args:
            name: the full name

        Returns:
            its place (a name with an addend, or a number) and its shape,
            ("array", element, lengths) with an element that is its bytes or
            a struct's name; or None when it is not one known when building
        """
        ret:tuple[ASTNode, tuple]|None = None

        if (name in self._map_arrays):
            element, dims = self._map_arrays[name]
            ret = (ASTReference(name, 0), ("array", element, dims))
        else:
            field:tuple[ASTNode, int, tuple[int, ...]]|None = (
                self._array_field(name)
            )

            if (field is not None):
                ret = (field[0], ("array", field[1], field[2]))

        return ret

    def _size_of(self, element:int|str) -> int:
        """
        Say how many bytes an element is.

        Args:
            element: its bytes, or the name of its struct

        Returns:
            the bytes
        """
        ret:int = 0

        if (isinstance(element, int)):
            ret = element
        else:
            ret = self._values[_full_name(element, SIZE_NAME)].value

        return ret

    def _follow(
        self,
        name:str,
        start:tuple[ASTNode, tuple],
        steps:list[tuple[str, ASTNode|str]],
    ) -> ASTNode:
        """
        Go along indexes and fields from where an array starts.

        Args:
            name: the array's name, for an error
            start: where it is and its shape (see `_start`)
            steps: each index, or field's name, in the order written

        Returns:
            where the last one is: a name with an addend, or a number

        Raises:
            ArrayIndexError: when an index is past the end
            ValueError: when an index is where there is no array, or a field
                        where there is no struct, or the struct has none
                        of that name
        """
        place, shape = start
        delta:int = 0

        for kind, item in steps:
            if (kind == "index"):
                if (shape[0] != "array"):
                    raise ValueError(f"{name}: an index is where no array is")

                _, element, dims = shape
                number:int = self._index_of(name, item)

                _check_index(name, number, dims[0])
                stride:int = self._size_of(element) * math.prod(dims[1:])
                delta += number * stride

                if (len(dims) > 1):
                    shape = ("array", element, dims[1:])
                elif (isinstance(element, str)):
                    shape = ("struct", element)
                else:
                    shape = ("leaf",)
            else:
                if (shape[0] != "struct"):
                    raise ValueError(
                        f"{name}: .{item} is where no struct is"
                    )

                key:str = _full_name(shape[1], item)

                if (key not in self._derived):
                    raise ValueError(f"{shape[1]} has no field {item}")

                delta += self._values[key].value

                if (key in self._shapes):
                    size, dims = self._shapes[key]
                    shape = ("array", size, dims)
                else:
                    shape = ("leaf",)

        if (isinstance(place, ASTReference)):
            ret:ASTNode = ASTReference(place.name, place.addend + delta)
        else:
            ret = _typed(place.value + delta, _type_of(place))

        return ret

    def _element_of(
        self,
        name:str,
        numbers:list[int],
        has_fields:bool=False,
    ) -> ASTNumber:
        """
        Say which number an array constant has at an index.

        Args:
            name: the constant's full name
            numbers: an index for each dimension
            has_fields: whether a field was asked for as well

        Returns:
            the element, with its type

        Raises:
            ArrayIndexError: when an index is past the end
            ValueError: when there are not as many indexes as lengths, or a
                        field is asked of a number
        """
        shape, values, element = self._tables[name]

        if (has_fields):
            raise ValueError(f"{name} is an array of numbers, with no fields")

        if (len(numbers) != len(shape)):
            raise ValueError(
                f"{name} has {len(shape)} dimensions and is given " +
                f"{len(numbers)} indexes: an element is one number"
            )

        place:int = 0

        for index, length in zip(numbers, shape):
            _check_index(name, index, length)
            place = (place * length) + index

        held:str = element
        parts:tuple[str, int]|None = fixed_parts(element)

        if (parts is not None):
            held = parts[0]
        elif (element == BOOL_TYPE):
            held = BYTE_TYPE

        if (not isinstance(values[place], int)):
            raise ValueError(
                f"{name} has an address at that element, which is known " +
                "only when the image is laid out: it cannot be read when " +
                "building"
            )

        ret:ASTNumber = _typed(values[place], held)

        return ret

    def _array_field(
        self,
        name:str,
    ) -> tuple[ASTNode, int|str, tuple[int, ...]]|None:
        """
        Say whether a name is an array field of a struct: of an instance,
        `game.voice.table` (or of a struct it holds, `game.voice.main.table`),
        or of the struct, `Voice.table`.

        Args:
            name: the full name

        Returns:
            where its first element is (a name and how far past it, or a
            number), what an element is (its bytes, or the full name of its
            struct), and its lengths; or None
        """
        ret:tuple[ASTNode, int|str, tuple[int, ...]]|None = None

        for instance, field in self._splits(name):
            key:str = _full_name(self._instances[instance], field)

            if (key in self._shapes):
                element, dims = self._shapes[key]
                at:int = self._values[key].value
                ret = (ASTReference(instance, at), element, dims)

        if ((ret is None) and (name in self._shapes)):
            element, dims = self._shapes[name]
            ret = (_typed(self._values[name].value, None), element, dims)

        return ret

    def _arithmetic(self, node:ASTNode) -> ASTNode:
        """
        Work out arithmetic: into a number, or a name and how far past it.

        Args:
            node: a number, name, register or arithmetic

        Returns:
            a number, or a name with its addend, or the node as it was

        Raises:
            ValueError: when arithmetic is on a place, other than adding or
                        taking away a number
        """
        ret:ASTNode = node

        match node:
            case ASTSubscript() | ASTMember():
                ret = self._subscripted(node)
            case ASTReference() if (self._instance_field(node.name)):
                instance, offset = self._instance_field(node.name)
                node.name = instance
                node.addend += offset
                ret = node
            case ASTReference() if (
                (node.name in self._tables) and
                (not self._working_out)
            ):
                # Its name alone is where it is.
                self._use_table(node.name)
            case ASTReference() if (self.is_constant(node.name)):
                ret = self._constant(node)
            case ASTOperand() if (
                (len(node.values) == 1) and
                (isinstance(node.values[0], ASTText)) and
                (self._charset(node.kind) is not None)
            ):
                ret = self._character(node.kind, node.values[0].text)
            case ASTUnaryOperation():
                operand:ASTNode = self._arithmetic(node.operand)

                if (isinstance(operand, ASTText)):
                    _refuse_text(node.operator, operand)

                if (isinstance(operand, ASTDecimal)):
                    ret = _fraction_between(
                        node.operator,
                        ASTDecimal(Fraction(0)),
                        operand,
                        node.operator,
                    )
                elif (isinstance(operand, ASTNumber)):
                    ret = _typed(
                        _unary(node.operator, operand.value),
                        _type_of(operand),
                    )
                else:
                    _refuse_place(node.operator, operand)
            case ASTBinaryOperation():
                ret = _between(
                    node.operator,
                    self._arithmetic(node.left),
                    self._arithmetic(node.right),
                )
            case _:
                pass

        return ret


def _unary(operator_:Operator, value:int) -> int:
    """
    Work out an operator before a number.

    Args:
        operator_: the operator
        value: the number

    Returns:
        the result

    Raises:
        ValueError: when it is not ~ or -
    """
    ret:int = 0

    if (operator_ == Operator.INVERT):
        ret = ~value
    elif (operator_ == Operator.SUBTRACT):
        ret = -value
    else:
        raise ValueError(
            f"{operator_.value} is no arithmetic of an operand: it is " +
            "worked out with + - % | ^ & << >> and ~"
        )

    return ret


def _between(
    operator_:Operator,
    left:ASTNode,
    right:ASTNode,
) -> ASTNode:
    """
    Work out an operator between two values already worked out.

    Args:
        operator_: the operator
        left: the value before it
        right: the value after it

    Returns:
        a number, or a name with its addend

    Raises:
        ValueError: when it is on a place, other than adding or taking away
                    a number
    """
    ret:ASTNode|None = None
    both:bool = (
        (isinstance(left, ASTNumber)) and (isinstance(right, ASTNumber))
    )

    has_fraction:bool = False

    for value in (left, right):
        if (isinstance(value, ASTText)):
            _refuse_text(operator_, value)

        if (isinstance(value, ASTDecimal)):
            has_fraction = True

    if (operator_ not in WORKED_OUT):
        raise ValueError(
            f"{operator_.value} is no arithmetic of an operand: it is " +
            "worked out with + - % | ^ & << >> and ~"
        )

    if (has_fraction):
        ret = _fraction_between(operator_, left, right, operator_)
    elif (both):
        if (
            (operator_ == Operator.SHIFT_LEFT) and
            (right.value > WIDEST_SHIFT)
        ):
            raise ValueError(
                f"A shift of {right.value} is further than {WIDEST_SHIFT}"
            )

        if (
            (operator_ in (Operator.SHIFT_LEFT, Operator.SHIFT_RIGHT)) and
            (right.value < 0)
        ):
            raise ValueError(f"A shift of {right.value} is backwards")

        ret = _typed(
            WORKED_OUT[operator_](left.value, right.value),
            _wider(_type_of(left), _type_of(right)),
        )
    elif ((operator_ == Operator.ADD) and (isinstance(left, ASTNumber))):
        ret = _moved(right, left.value, operator_)
    elif (
        (operator_ in (Operator.ADD, Operator.SUBTRACT)) and
        (isinstance(right, ASTNumber))
    ):
        distance:int = right.value

        if (operator_ == Operator.SUBTRACT):
            distance = -distance

        ret = _moved(left, distance, operator_)
    else:
        _refuse_place(operator_, left)

    return ret


def _moved(place:ASTNode, distance:int, operator_:Operator) -> ASTReference:
    """
    Make a reference further along than another.

    Args:
        place: the reference
        distance: how much further
        operator_: the operator, for the message

    Returns:
        a new reference, with the distance in its addend

    Raises:
        ValueError: when it is not a whole reference
    """
    if (not isinstance(place, ASTReference)):
        _refuse_place(operator_, place)

    if (place.part != Part.ALL):
        raise ValueError(
            f"{place.part.value}({place.name}) {operator_.value} a number " +
            f"is not {place.part.value}({place.name} {operator_.value} a " +
            "number): write the part around the sum"
        )

    ret:ASTReference = type(place)(
        place.name,
        place.addend + distance,
        place.part,
    )

    return ret


def _fraction_between(
    operator_:Operator,
    left:ASTNode,
    right:ASTNode,
    written:Operator,
) -> ASTDecimal:
    """
    Add or take away numbers when one has a fraction.

    Args:
        operator_: + or -
        left: the value before it
        right: the value after it
        written: the operator as written, for the message

    Returns:
        the number with its fraction

    Raises:
        ValueError: when the operator is another, or a value is no number
    """
    for value in (left, right):
        if (not isinstance(value, (ASTNumber, ASTDecimal))):
            _refuse_place(written, value)

    if (operator_ not in (Operator.ADD, Operator.SUBTRACT)):
        raise ValueError(
            f"{written.value} is on a number with a fraction, which has " +
            "only + and -"
        )

    ret:ASTDecimal = ASTDecimal(
        WORKED_OUT[operator_](Fraction(left.value), Fraction(right.value))
    )

    return ret


def _fixed_of(
    name:str,
    value:int|Fraction,
    type_:str,
    fixed:tuple[str, int],
) -> ASTNumber:
    """
    Make a fixed-point constant's bits, checked exact and in range.

    Args:
        name: the constant's full name, for the message
        value: its value, exactly
        type_: its type, for the message
        fixed: the integer type it is held in and its fraction bits

    Returns:
        its bits, as a number of the type it is held in

    Raises:
        ValueError: when it is not exact in the type, or does not fit
    """
    held, fraction = fixed
    scaled:Fraction = Fraction(value) * (1 << fraction)

    if (scaled.denominator != 1):
        raise ValueError(
            f"{name} is {value}, which is not exact in {type_}: it is a " +
            f"multiple of 1/{1 << fraction}"
        )

    if (not integers.fits(scaled.numerator, held)):
        raise ValueError(f"{name} is {value}, which is no {type_}")

    ret:ASTNumber = _typed(scaled.numerator, held)

    return ret


def _text_of(name:str, text:str, type_:str|None) -> ASTText:
    """
    Make a constant's text, checked against its type.

    Args:
        name: the constant's full name, for the message
        text: its text
        type_: the type it says, or None for str

    Returns:
        the text, noting its type

    Raises:
        ValueError: when the type is a number's, or a char is not one
                    character
    """
    kept:str = STR_TYPE

    if (type_ is not None):
        kept = type_

    if (kept not in (STR_TYPE, CHAR_TYPE)):
        raise ValueError(f"{name} is text, which is no {kept}")

    if ((kept == CHAR_TYPE) and (len(text) != 1)):
        raise ValueError(
            f"{name} is a char, so it is one character, not {len(text)}"
        )

    ret:ASTText = ASTText(text)
    ret.annotations[CONSTANT_TYPE] = kept

    return ret


def _number_of(name:str, value:int, type_:str|None) -> ASTNumber:
    """
    Make a constant's number, checked against its type.

    Args:
        name: the constant's full name, for the message
        value: its number
        type_: the type it says, or None for none

    Returns:
        the number, noting its type: a bool is one byte

    Raises:
        ValueError: when the type is text's, or the number does not fit
    """
    kept:str|None = type_

    if (type_ in (STR_TYPE, CHAR_TYPE)):
        raise ValueError(f"{name} is a number, which is no {type_}")

    if (type_ == BOOL_TYPE):
        kept = BYTE_TYPE

        if (value not in (0, 1)):
            raise ValueError(f"{name} is {value}, which is no Bool")

    if ((kept is not None) and (not integers.fits(value, kept))):
        raise ValueError(f"{name} is {value}, which is no {kept}")

    ret:ASTNumber = _typed(value, kept)

    return ret


def _as_number(node:ASTNode) -> ASTNode:
    """
    Make a char a number where a number goes, and refuse other text.

    Args:
        node: a value, worked out

    Returns:
        it, or a char's byte, which is a UInt8

    Raises:
        ValueError: when it is text of more than one character, a char that
                    is not ASCII, or a number with a fraction
    """
    ret:ASTNode = node

    if (isinstance(node, ASTDecimal)):
        raise ValueError(
            f"{node.value} has a fraction, so it is written as a constant " +
            "of a fixed-point type, as UFixed16F8"
        )

    if (isinstance(node, ASTText)):
        if (node.annotations.get(CONSTANT_TYPE) != CHAR_TYPE):
            raise ValueError(
                f"\"{node.text}\" is text, which goes in data of a text " +
                f"format ({', '.join(TEXT_FORMATS)}), not where a number goes"
            )

        if (ord(node.text) >= 0x80):
            raise ValueError(f"\"{node.text}\" is no ASCII character")

        ret = _typed(ord(node.text), BYTE_TYPE)

    return ret


def _refuse_text(operator_:Operator, value:ASTText) -> None:
    """
    Refuse arithmetic on text.

    Args:
        operator_: the operator
        value: the text

    Raises:
        ValueError: always
    """
    raise ValueError(
        f"{operator_.value} is on \"{value.text}\", which is text: there " +
        "is no arithmetic on text"
    )


def _refuse_place(operator_:Operator, value:ASTNode) -> None:
    """
    Refuse arithmetic on what is not known until it is placed.

    Args:
        operator_: the operator
        value: one of what it is on

    Raises:
        ValueError: always
    """
    what:str = type(value).__name__

    # A lookup is left as it was written only when no charset has its name.
    if (
        (isinstance(value, ASTOperand)) and
        (len(value.values) == 1) and
        (isinstance(value.values[0], ASTText))
    ):
        raise ValueError(
            f"{value.kind} is no charset, so " +
            f"{value.kind}(\"{value.values[0].text}\") is no number"
        )

    if (isinstance(value, ASTReference)):
        what = value.name

    raise ValueError(
        f"{operator_.value} is on {what}, which is no number when building: " +
        "arithmetic on a name that is not a constant is only adding or " +
        "taking away a number"
    )


def _names_in(
    node:ASTNode,
    defined:Mapping[str, ASTConstant]|None=None,
) -> list[str]:
    """
    List the names a constant's value is worked out of.

    Args:
        node: the value, or a part of it
        defined: each constant; where it is given, an element of a list that
                 is a part of a name that is none of them is an address,
                 which nothing is worked out of

    Returns:
        each name, in order
    """
    ret:list[str] = []

    match node:
        case ASTList():
            for element in node.elements:
                is_address:bool = (
                    (defined is not None) and
                    (isinstance(element, ASTReference)) and
                    (element.part != Part.ALL) and
                    (element.name not in defined)
                )

                if (not is_address):
                    ret.extend(_names_in(element, defined))
        case ASTSubscript():
            ret.extend(_names_in(node.base))
            ret.extend(_names_in(node.index))
        case ASTMember():
            ret.extend(_names_in(node.base))
        case ASTReference():
            ret.append(node.name)
        case ASTUnaryOperation():
            ret.extend(_names_in(node.operand))
        case ASTBinaryOperation():
            ret.extend(_names_in(node.left))
            ret.extend(_names_in(node.right))
        case _:
            pass

    return ret
