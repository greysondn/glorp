"""
Scalar locals of portable code that are no integers: Bool, Char and fixed
point. Each is held as the integer of its width, as a variable or an array
element of that type is, so the checker and the compilers see integers only.
What is left to do is here: a value written where it meets such a local is
a value of the local's type, and is made that type's bits.

This runs before constants are put in, as a constant is bits already. See
docs/intermediate-language.md, "The portable level, first version".
"""

from collections.abc import Mapping
from fractions import Fraction

from glorp import names
from glorp.lexparse.ast import (
    AST,
    ASTAssignment,
    ASTBinaryOperation,
    ASTDecimal,
    ASTFunctionCall,
    ASTFunctionDef,
    ASTIf,
    ASTNode,
    ASTNumber,
    ASTReference,
    ASTText,
    ASTUnaryOperation,
    ASTWhile,
    BOOL_TYPE,
    CHAR_TYPE,
    COMPARISONS,
    DIVIDE_WORD,
    MULTIPLY_WORD,
    Operator,
    expression_nodes,
    expressions_of,
    fixed_parts,
    statements_in,
)
from glorp.portable import integers

CARRIED:frozenset[Operator] = frozenset((
    Operator.ADD,
    Operator.SUBTRACT,
    Operator.MODULO,
))
"""
The operators that keep a type: what they are on and what they give are
values of it. A fixed point number's bits come out right under each.
"""


def give_bits(trees:Mapping[str, AST]) -> None:
    """
    Make every scalar Bool, Char and fixed point local the integer that
    holds it, and each value written to meet one its bits.

    Args:
        trees: each module's text, read, by its full name; changed where
               they stand

    Raises:
        ValueError: when a value is none of the local's type, two types are
                    mixed, or a fixed point number is multiplied or divided
                    by one
    """
    for tree in trees.values():
        for function in tree.body:
            try:
                _give(function)
            except ValueError as error:
                raise ValueError(
                    f"{names.qualified(function.namespace, function.name)}: " +
                    f"{error}"
                ) from error

def _give(function:ASTFunctionDef) -> None:
    """
    Do one function.

    Args:
        function: it, changed where it stands

    Raises:
        ValueError: as `give_bits` says
    """
    found:dict[str, str] = _held(function)

    if (len(found) == 0):
        return

    for statement in statements_in(function.body):
        for expression in expressions_of(statement):
            for node in expression_nodes(expression):
                _check_scaled(node, found)

        match statement:
            case ASTAssignment() if (
                (isinstance(statement.target, ASTReference)) and
                (statement.target.name in found)
            ):
                type_:str = found[statement.target.name]
                _agree(type_, _type_in(statement.value, found))
                statement.value = _bits(statement.value, type_)

                if (statement.type is not None):
                    statement.type = integers.integer_holding(type_)
            case ASTIf() | ASTWhile():
                _compared(statement.condition, found)
            case _:
                pass

def _held(function:ASTFunctionDef) -> dict[str, str]:
    """
    Find the locals that are declared as one of these types.

    Args:
        function: the function

    Returns:
        each one's type by its name

    Raises:
        ValueError: when one is declared as two types
    """
    declared:dict[str, str] = {}
    ret:dict[str, str] = {}

    for parameter in function.parameters:
        declared[parameter.name] = parameter.type or ""

    for statement in statements_in(function.body):
        if (
            (isinstance(statement, ASTAssignment)) and
            (statement.type is not None) and
            (isinstance(statement.target, ASTReference))
        ):
            name:str = statement.target.name
            known:str = declared.setdefault(name, statement.type)

            if (known != statement.type):
                raise ValueError(
                    f"{name} is {known} already, and cannot be " +
                    f"{statement.type} as well"
                )

            if (
                (statement.type in (BOOL_TYPE, CHAR_TYPE)) or
                (fixed_parts(statement.type) is not None)
            ):
                ret[name] = statement.type

    return ret

def _type_in(node:ASTNode, found:Mapping[str, str]) -> str|None:
    """
    Say which of these types an expression is of, by the locals in it.

    Args:
        node: the expression
        found: each such local's type

    Returns:
        the type, or None where no such local says

    Raises:
        ValueError: when two of them are mixed
    """
    ret:str|None = None

    match node:
        case ASTReference():
            ret = found.get(node.name)
        case ASTUnaryOperation():
            ret = _type_in(node.operand, found)
        case ASTBinaryOperation() if (node.operator in CARRIED):
            left:str|None = _type_in(node.left, found)
            right:str|None = _type_in(node.right, found)

            if (left is not None):
                _agree(left, right)

            ret = left or right
        case _:
            pass

    return ret

def _agree(wanted:str, given:str|None) -> None:
    """
    Refuse two of these types where one is meant.

    Args:
        wanted: the one
        given: the other, or None where nothing says

    Raises:
        ValueError: when they differ
    """
    if ((given is not None) and (given != wanted)):
        raise ValueError(
            f"{given} where {wanted} is wanted: nothing converts by itself"
        )

def _compared(node:ASTNode, found:Mapping[str, str]) -> None:
    """
    Make the values of a condition's comparisons bits.

    Args:
        node: the condition, changed where it stands
        found: each such local's type

    Raises:
        ValueError: as `give_bits` says
    """
    match node:
        case ASTUnaryOperation() if (node.operator == Operator.NOT):
            _compared(node.operand, found)
        case ASTBinaryOperation() if (
            node.operator in (Operator.AND, Operator.OR)
        ):
            _compared(node.left, found)
            _compared(node.right, found)
        case ASTBinaryOperation() if (node.operator in COMPARISONS):
            left:str|None = _type_in(node.left, found)
            right:str|None = _type_in(node.right, found)

            if (left is not None):
                _agree(left, right)

            type_:str|None = left or right

            if (type_ is not None):
                node.left = _bits(node.left, type_)
                node.right = _bits(node.right, type_)
        case _:
            pass

def _bits(node:ASTNode, type_:str) -> ASTNode:
    """
    Make what is written in an expression of a type that type's bits. A
    name, a call and what no operator keeps the type through stay as they
    are: they are bits already.

    Args:
        node: the expression, changed where it stands
        type_: the type it meets

    Returns:
        the expression, or the number that stands for it

    Raises:
        ValueError: when a value written is none of the type
    """
    ret:ASTNode = node

    match node:
        case ASTNumber() | ASTDecimal():
            ret = ASTNumber(_number_bits(Fraction(node.value), type_))
        case ASTText():
            if (type_ != CHAR_TYPE):
                raise ValueError(
                    f"\"{node.text}\" is text, which is no {type_}"
                )

            if ((len(node.text) != 1) or (not node.text.isascii())):
                raise ValueError(
                    f"A Char is one ASCII character, not \"{node.text}\""
                )

            ret = ASTNumber(ord(node.text))
        case ASTUnaryOperation() if (
            (node.operator == Operator.SUBTRACT) and
            (isinstance(node.operand, (ASTNumber, ASTDecimal)))
        ):
            ret = ASTNumber(
                _number_bits(-Fraction(node.operand.value), type_),
            )
        case ASTBinaryOperation() if (
            (node.operator in CARRIED) and
            (fixed_parts(type_) is not None)
        ):
            node.left = _bits(node.left, type_)
            node.right = _bits(node.right, type_)
        case _:
            pass

    return ret

def _number_bits(value:Fraction, type_:str) -> int:
    """
    Say what bits a number written is in a type.

    Args:
        value: the number
        type_: the type

    Returns:
        the number that the integer holding it is

    Raises:
        ValueError: when the type has no such value
    """
    held:str = integers.integer_holding(type_)
    fixed:tuple[str, int]|None = fixed_parts(type_)
    scaled:Fraction = value

    if (type_ == CHAR_TYPE):
        raise ValueError(f"{value} is a number, which is no Char")

    if ((type_ == BOOL_TYPE) and (value not in (0, 1))):
        raise ValueError(f"{value} is no Bool")

    if (fixed is not None):
        scaled = value * (1 << fixed[1])

    if (
        (scaled.denominator != 1) or
        (not integers.fits(scaled.numerator, held))
    ):
        raise ValueError(f"{type_} has no value {float(value)}")

    ret:int = scaled.numerator

    return ret

def _check_scaled(node:ASTNode, found:Mapping[str, str]) -> None:
    """
    Refuse a multiply or divide that the integers would get wrong: a fixed
    point number times one, or anything divided by one.

    Args:
        node: a part of an expression
        found: each such local's type

    Raises:
        ValueError: when it is one
    """
    if (
        (isinstance(node, ASTFunctionCall)) and
        (node.name in (MULTIPLY_WORD, DIVIDE_WORD)) and
        (len(node.arguments) == 2)
    ):
        left:str = _type_in(node.arguments[0], found) or ""
        right:str = _type_in(node.arguments[1], found) or ""
        is_wrong:bool = (fixed_parts(right) is not None)

        if (node.name == MULTIPLY_WORD):
            is_wrong = ((is_wrong) and (fixed_parts(left) is not None))

        if (is_wrong):
            raise ValueError(
                f"{node.name} does not know about fixed point, and would " +
                "give the wrong number here"
            )
