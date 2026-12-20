"""
The language's own classes: what a primitive type is, as a class.

Everything is a class (docs/reference/language/everything-is-a-class.md), the
integers included. A primitive is a class whose size and methods the compiler
supplies, with parents as any class has: `UInt8` is a child of `UInt`, which
holds what every unsigned integer shares. This module is the one place that
says which primitives there are, how wide each is, and which methods an
operator means, so that nothing else has to know a type by its spelling.

An operator is written by its operator and is a call of a method with a
reserved name (`a + b` is `a.add(b)`). Which class's method runs is decided
when building, by the class of the left operand.
"""

from dataclasses import dataclass

from glorp.lexparse.ast import Operator, fixed_parts

BYTE_BITS:int = 8
"""
How many bits a byte has.
"""

UNSIGNED_ROOT:str = "UInt"
"""
The class every unsigned integer inherits from.
"""

SIGNED_ROOT:str = "Int"
"""
The class every signed integer inherits from.
"""

UNSIGNED_FIXED_ROOT:str = "UFixed"
"""
The class every unsigned fixed point number inherits from: an unsigned
integer with some of its bits a fraction.
"""

SIGNED_FIXED_ROOT:str = "Fixed"
"""
The class every signed fixed point number inherits from.
"""

FLOAT_ROOT:str = "Float"
"""
The class every floating point number inherits from.
"""

FLOAT_WIDTHS:tuple[int, ...] = (32, 64)
"""
The widths a floating point class is made in.
"""

INTEGER_METHODS:tuple[str, ...] = (
    "add",
    "sub",
    "mult",
    "div",
    "mod",
    "neg",
    "bit_and",
    "bit_or",
    "bit_xor",
    "invert",
    "bit_lshift",
    "bit_rshift",
    "less",
    "is_eq",
)
"""
The methods the compiler supplies to an integer. `**` is not an operator
yet, so `pow` is not here.
"""

FLOAT_METHODS:tuple[str, ...] = (
    "add",
    "sub",
    "mult",
    "div",
    "neg",
    "less",
    "is_eq",
)
"""
The methods the compiler supplies to a floating point number: the
arithmetic and the comparisons, and none of the bit operations or `%`.
"""


@dataclass(frozen=True)
class Primitive:
    """
    One primitive class.
    """

    name:str
    """
    The class's name, a capital first.
    """

    bases:tuple[str, ...]
    """
    The classes it inherits from, in order.
    """

    size:int|None
    """
    How many bytes an instance takes in memory, or None for a class that is
    only a parent of others and has no instances of its own.
    """

    methods:tuple[str, ...]
    """
    The methods the compiler supplies to it, besides what it inherits.
    """

    fraction:int|None=None
    """
    How many of its bits are fraction, for a fixed point class; None for
    any other.
    """


@dataclass(frozen=True)
class OperatorMethod:
    """
    How an operator is a call of a method.
    """

    name:str
    """
    The method's reserved name.
    """

    swapped:bool
    """
    Whether the operands are given the other way round: `a > b` is `b < a`.
    """

    negated:bool
    """
    Whether the method's answer is negated: `a != b` is `not (a == b)`.
    """


OPERATOR_METHODS:dict[Operator, OperatorMethod] = {
    Operator.ADD:         OperatorMethod("add", False, False),
    Operator.SUBTRACT:    OperatorMethod("sub", False, False),
    Operator.MULTIPLY:    OperatorMethod("mult", False, False),
    Operator.DIVIDE:      OperatorMethod("div", False, False),
    Operator.MODULO:      OperatorMethod("mod", False, False),
    Operator.BIT_AND:     OperatorMethod("bit_and", False, False),
    Operator.BIT_OR:      OperatorMethod("bit_or", False, False),
    Operator.BIT_XOR:     OperatorMethod("bit_xor", False, False),
    Operator.SHIFT_LEFT:  OperatorMethod("bit_lshift", False, False),
    Operator.SHIFT_RIGHT: OperatorMethod("bit_rshift", False, False),
    Operator.EQUAL:       OperatorMethod("is_eq", False, False),
    Operator.LESS:        OperatorMethod("less", False, False),
    Operator.NOT_EQUAL:   OperatorMethod("is_eq", False, True),
    Operator.GREATER:     OperatorMethod("less", True, False),
    Operator.LESS_EQUAL:  OperatorMethod("less", True, True),
    Operator.GREATER_EQUAL: OperatorMethod("less", False, True),
}
"""
The binary operators' methods. A class defines `is_eq` and `less` and the
other four comparisons are made of them.
"""

COMPARING:frozenset[Operator] = frozenset((
    Operator.EQUAL,
    Operator.NOT_EQUAL,
    Operator.LESS,
    Operator.GREATER,
    Operator.LESS_EQUAL,
    Operator.GREATER_EQUAL,
))
"""
The operators that compare: their methods give back a `Bool`.
"""

UNARY_METHODS:dict[Operator, str] = {
    Operator.SUBTRACT: "neg",
    Operator.INVERT:   "invert",
}
"""
The unary operators' methods.
"""

INTEGER_WIDTHS:tuple[int, ...] = (8, 16, 32)
"""
The widths an integer class is made in.
"""


def _build() -> dict[str, Primitive]:
    """
    Make every primitive class.

    Returns:
        the classes, by name
    """
    ret:dict[str, Primitive] = {}

    ret[UNSIGNED_ROOT] = Primitive(
        UNSIGNED_ROOT, (), None, INTEGER_METHODS
    )
    ret[SIGNED_ROOT] = Primitive(SIGNED_ROOT, (), None, INTEGER_METHODS)

    for root in (SIGNED_ROOT, UNSIGNED_ROOT):
        for width in INTEGER_WIDTHS:
            name:str = f"{root}{width}"
            ret[name] = Primitive(name, (root,), width // BYTE_BITS, ())

    ret["Bool"] = Primitive("Bool", (), 1, ("is_eq",))
    ret["Char"] = Primitive("Char", (), 1, ("is_eq", "less"))
    ret["Str"] = Primitive("Str", (), None, ())
    ret["Pointer"] = Primitive("Pointer", (), None, ())
    ret["Array"] = Primitive("Array", (), None, ())
    ret["Function"] = Primitive("Function", (), None, ())
    ret[FLOAT_ROOT] = Primitive(FLOAT_ROOT, (), None, FLOAT_METHODS)

    for width in FLOAT_WIDTHS:
        name = f"{FLOAT_ROOT}{width}"
        ret[name] = Primitive(
            name, (FLOAT_ROOT,), width // BYTE_BITS, ()
        )

    ret[UNSIGNED_FIXED_ROOT] = Primitive(
        UNSIGNED_FIXED_ROOT, (UNSIGNED_ROOT,), None, ()
    )
    ret[SIGNED_FIXED_ROOT] = Primitive(
        SIGNED_FIXED_ROOT, (SIGNED_ROOT,), None, ()
    )

    return ret


PRIMITIVES:dict[str, Primitive] = _build()
"""
Every primitive class, by name, but for the fixed point classes of one width
and fraction, of which there are too many to list: `lookup` makes them as
they are asked for.
"""

MADE:dict[str, Primitive] = {}
"""
The fixed point classes made so far, by name.
"""


def lookup(name:str) -> Primitive|None:
    """
    Find a primitive class.

    Args:
        name: the class's name

    Returns:
        the class, or None when the name is not a primitive's
    """
    ret:Primitive|None = PRIMITIVES.get(name) or MADE.get(name)
    parts:tuple[str, int]|None = None

    if (ret is None):
        parts = fixed_parts(name)

    if (parts is not None):
        # A fixed point class is the integer of its width, with a fraction.
        root:str = (
            SIGNED_FIXED_ROOT
            if (parts[0].startswith(SIGNED_ROOT))
            else UNSIGNED_FIXED_ROOT
        )

        ret = Primitive(
            name,
            (root,),
            byte_count(parts[0]),
            (),
            parts[1],
        )
        MADE[name] = ret

    return ret


def order(name:str) -> list[str]:
    """
    Say where a class's methods are looked for: itself, then its parents.

    Args:
        name: a primitive class's name

    Returns:
        the names, the class first

    Raises:
        ValueError: when the name is not a primitive's
    """
    found:Primitive|None = lookup(name)

    if (found is None):
        raise ValueError(f"{name!r} is not a primitive class")

    ret:list[str] = [name]

    for base in found.bases:
        for inherited in order(base):
            if (inherited not in ret):
                ret.append(inherited)

    return ret


def is_integer(name:str) -> bool:
    """
    Say whether a class is a sized integer.

    Args:
        name: the class's name

    Returns:
        True when it is one of the signed or unsigned integers, which have
        a width
    """
    found:Primitive|None = lookup(name)
    ret:bool = False

    if (found is not None):
        ret = (
            (found.size is not None) and
            ((SIGNED_ROOT in found.bases) or (UNSIGNED_ROOT in found.bases))
        )

    return ret


def is_signed(name:str) -> bool:
    """
    Say whether an integer class has a sign.

    Args:
        name: the integer class's name

    Returns:
        True when it inherits from `Int`

    Raises:
        ValueError: when it is not a primitive class
    """
    ret:bool = SIGNED_ROOT in order(name)

    return ret


def byte_count(name:str) -> int:
    """
    Say how many bytes an instance of a class takes in memory.

    Args:
        name: the class's name

    Returns:
        its bytes

    Raises:
        ValueError: when it is not a primitive class, or has no size
    """
    found:Primitive|None = lookup(name)

    if ((found is None) or (found.size is None)):
        raise ValueError(f"{name!r} is no primitive class with a size")

    ret:int = found.size

    return ret


def resolve_operator(
    name:str,
    operator:Operator,
    is_unary:bool=False,
) -> tuple[str, OperatorMethod]|None:
    """
    Find the method an operator calls on a class, and which class has it.

    Args:
        name: the class of the left operand (the only operand of a unary one)
        operator: the operator
        is_unary: whether it has one operand, as `-a` has

    Returns:
        the class that supplies the method and how the operator calls it, or
        None when the name is not a primitive class, which this does not
        decide

    Raises:
        ValueError: when the class is a primitive and has no such method
    """
    ret:tuple[str, OperatorMethod]|None = None
    method:OperatorMethod|None = None

    if (is_unary):
        if (operator in UNARY_METHODS):
            method = OperatorMethod(UNARY_METHODS[operator], False, False)
    else:
        method = OPERATOR_METHODS.get(operator)

    if ((method is not None) and (lookup(name) is not None)):
        supplier:str|None = method_of(name, method.name)

        if (supplier is None):
            raise ValueError(
                f"{name} has no method {method.name}, so " +
                f"{operator.value} is not defined on it"
            )

        ret = (supplier, method)

    return ret


def method_of(name:str, method:str) -> str|None:
    """
    Find which class supplies a method to a class.

    Args:
        name: the class that is called on
        method: the method's name

    Returns:
        the name of the class in its order that has it, or None when none
        does

    Raises:
        ValueError: when the class is not a primitive's
    """
    ret:str|None = None

    for candidate in order(name):
        if ((ret is None) and (method in lookup(candidate).methods)):
            ret = candidate

    return ret


def literal_type(value:int) -> str:
    """
    Say which portable type a written number is: the narrowest integer that
    holds it, unsigned when it is not below zero.

    Args:
        value: the number

    Returns:
        the type's name

    Raises:
        ValueError: when no integer type holds it
    """
    ret:str|None = None
    root:str = SIGNED_ROOT if (value < 0) else UNSIGNED_ROOT

    for width in INTEGER_WIDTHS:
        name:str = f"{root}{width}"
        end:int = 1 << width
        lowest:int = 0

        if (value < 0):
            end = end >> 1
            lowest = -end

        if ((ret is None) and (lowest <= value < end)):
            ret = name

    if (ret is None):
        raise ValueError(f"{value} does not fit in any integer type")

    return ret
