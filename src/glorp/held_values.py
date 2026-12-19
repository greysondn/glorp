"""
Scalar locals, parameters and results of portable code that are no integers:
Bool, Char and fixed point. Each is held as the integer of its width, as a
variable or an array element of that type is, so the checker and the
compilers see integers only. What is left to do is here: a value written
where it meets one of these is a value of its type, and is made that type's
bits.

This runs before constants are put in, as a constant is bits already. See
docs/intermediate-language.md, "The portable level, first version".
"""

import dataclasses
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
    ASTReturn,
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
    is_held_type,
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


@dataclasses.dataclass(frozen=True)
class Signature:
    """
    What of a function's signature is of these types.

    Attributes:
        parameters: each one's type, or None where it is of none of them
        result: the result's, or None likewise
    """

    parameters:tuple[str|None, ...]
    result:str|None

    @property
    def holds_any(self) -> bool:
        """
        Say whether any of it is of these types.

        Returns:
            whether it is
        """
        ret:bool = any(
            type_ is not None
            for type_ in (*self.parameters, self.result)
        )

        return ret


@dataclasses.dataclass
class Scope:
    """
    What the names in one function are, as far as these types go.

    Attributes:
        namespace: the function's
        locals: each local's type by its name, parameters' too
        called: each function's signature by its full name, or None where
                the bodies that replace it do not agree
    """

    namespace:str
    locals:Mapping[str, str]
    called:Mapping[str, Signature|None]

    def signature(self, node:ASTFunctionCall) -> Signature|None:
        """
        Find the signature of what a call calls.

        Args:
            node: the call

        Returns:
            it, or None where nothing is known

        Raises:
            ValueError: when the bodies that replace it do not agree
        """
        name:str = node.name
        own:str = names.qualified(self.namespace, name)

        # A name with no dot is in the function's own namespace first.
        if (("." not in name) and (own in self.called)):
            name = own

        if ((name in self.called) and (self.called[name] is None)):
            raise ValueError(
                f"The bodies that replace {name} do not take and give the " +
                "same types: call one of them by its own name"
            )

        ret:Signature|None = self.called.get(name)

        return ret


def give_bits(
    trees:Mapping[str, AST],
    replaced:Mapping[str, set[str]],
) -> None:
    """
    Make every scalar Bool, Char and fixed point local, parameter and result
    the integer that holds it, and each value written to meet one its bits.

    Args:
        trees: each module's text, read, by its full name; changed where
               they stand
        replaced: the bodies that replace each function, by its full name

    Raises:
        ValueError: when a value is none of the type it meets, two types are
                    mixed, or a fixed point number is multiplied or divided
                    by one
    """
    functions:list[ASTFunctionDef] = [
        function for tree in trees.values() for function in tree.body
    ]
    called:dict[str, Signature|None] = _signatures(functions, replaced)

    for function in functions:
        try:
            _give(function, called)
        except ValueError as error:
            raise ValueError(
                f"{names.qualified(function.namespace, function.name)}: " +
                f"{error}"
            ) from error

    # Only now, as a caller reads what a callee says.
    for function in functions:
        for parameter in function.parameters:
            if (_held_type(parameter.type) is not None):
                parameter.type = integers.integer_holding(parameter.type)

        if (_held_type(function.result) is not None):
            function.result = integers.integer_holding(function.result)

def _signatures(
    functions:list[ASTFunctionDef],
    replaced:Mapping[str, set[str]],
) -> dict[str, Signature|None]:
    """
    Gather what a caller has to know of each function.

    Args:
        functions: every body
        replaced: the bodies that replace each function, by its full name

    Returns:
        each signature by every name it is called by, or None where the
        bodies that replace a function do not agree
    """
    ret:dict[str, Signature|None] = {}

    for function in functions:
        name:str = names.qualified(function.namespace, function.name)
        ret[name] = Signature(
            tuple(
                _held_type(parameter.type)
                for parameter in function.parameters
            ),
            _held_type(function.result),
        )

    for name, bodies in replaced.items():
        found:set[Signature] = {
            ret[body] for body in bodies if (ret.get(body) is not None)
        }

        if ((name not in ret) and (len(found) > 0)):
            if (len(found) == 1):
                ret[name] = next(iter(found))
            elif (any(signature.holds_any for signature in found)):
                ret[name] = None

    return ret

def _held_type(type_:str|None) -> str|None:
    """
    Keep a type that is one of these.

    Args:
        type_: a type, or None

    Returns:
        it, or None where it is none of them
    """
    ret:str|None = None

    if ((type_ is not None) and (is_held_type(type_))):
        ret = type_

    return ret

def _give(
    function:ASTFunctionDef,
    called:Mapping[str, Signature|None],
) -> None:
    """
    Do one function.

    Args:
        function: it, changed where it stands
        called: each function's signature by its name

    Raises:
        ValueError: as `give_bits` says
    """
    scope:Scope = Scope(function.namespace, _held(function), called)
    result:str|None = _held_type(function.result)

    for statement in statements_in(function.body):
        for expression in expressions_of(statement):
            for node in expression_nodes(expression):
                _check_scaled(node, scope)

                if (isinstance(node, ASTFunctionCall)):
                    _passed(node, scope)

        match statement:
            case ASTAssignment() if (
                (isinstance(statement.target, ASTReference)) and
                (statement.target.name in scope.locals)
            ):
                type_:str = scope.locals[statement.target.name]
                statement.value = _meeting(statement.value, type_, scope)

                if (statement.type is not None):
                    statement.type = integers.integer_holding(type_)
            case ASTReturn() if (
                (result is not None) and (statement.value is not None)
            ):
                statement.value = _meeting(statement.value, result, scope)
            case ASTIf() | ASTWhile():
                _compared(statement.condition, scope)
            case _:
                pass

def _passed(node:ASTFunctionCall, scope:Scope) -> None:
    """
    Make what a call is given bits, where what takes it is of these types.

    Args:
        node: the call, changed where it stands
        scope: what the names are

    Raises:
        ValueError: as `give_bits` says
    """
    signature:Signature|None = scope.signature(node)

    # The wrong number of arguments is the checker's to say.
    if (
        (signature is not None) and
        (len(signature.parameters) == len(node.arguments))
    ):
        for place, type_ in enumerate(signature.parameters):
            if (type_ is not None):
                node.arguments[place] = _meeting(
                    node.arguments[place], type_, scope,
                )

def _meeting(node:ASTNode, type_:str, scope:Scope) -> ASTNode:
    """
    Make a value that goes where a type is wanted that type's bits.

    Args:
        node: the expression, changed where it stands
        type_: the type wanted
        scope: what the names are

    Returns:
        the expression, or the number that stands for it

    Raises:
        ValueError: as `give_bits` says
    """
    _agree(type_, _type_in(node, scope))

    ret:ASTNode = _bits(node, type_)

    return ret

def _held(function:ASTFunctionDef) -> dict[str, str]:
    """
    Find the locals that are declared as one of these types.

    Args:
        function: the function

    Returns:
        each one's type by its name, parameters' too

    Raises:
        ValueError: when one is declared as two types
    """
    declared:dict[str, str] = {}
    ret:dict[str, str] = {}

    for parameter in function.parameters:
        declared[parameter.name] = parameter.type or ""

        if (_held_type(parameter.type) is not None):
            ret[parameter.name] = parameter.type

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

            if (is_held_type(statement.type)):
                ret[name] = statement.type

    return ret

def _type_in(node:ASTNode, scope:Scope) -> str|None:
    """
    Say which of these types an expression is of, by the locals and calls
    in it.

    Args:
        node: the expression
        scope: what the names are

    Returns:
        the type, or None where nothing says

    Raises:
        ValueError: when two of them are mixed
    """
    ret:str|None = None

    match node:
        case ASTReference():
            ret = scope.locals.get(node.name)
        case ASTFunctionCall():
            signature:Signature|None = scope.signature(node)

            if (signature is not None):
                ret = signature.result
        case ASTUnaryOperation():
            ret = _type_in(node.operand, scope)
        case ASTBinaryOperation() if (node.operator in CARRIED):
            left:str|None = _type_in(node.left, scope)
            right:str|None = _type_in(node.right, scope)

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

def _compared(node:ASTNode, scope:Scope) -> None:
    """
    Make the values of a condition's comparisons bits.

    Args:
        node: the condition, changed where it stands
        scope: what the names are

    Raises:
        ValueError: as `give_bits` says
    """
    match node:
        case ASTUnaryOperation() if (node.operator == Operator.NOT):
            _compared(node.operand, scope)
        case ASTBinaryOperation() if (
            node.operator in (Operator.AND, Operator.OR)
        ):
            _compared(node.left, scope)
            _compared(node.right, scope)
        case ASTBinaryOperation() if (node.operator in COMPARISONS):
            left:str|None = _type_in(node.left, scope)
            right:str|None = _type_in(node.right, scope)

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

def _check_scaled(node:ASTNode, scope:Scope) -> None:
    """
    Refuse a multiply or divide that the integers would get wrong: a fixed
    point number times one, or anything divided by one.

    Args:
        node: a part of an expression
        scope: what the names are

    Raises:
        ValueError: when it is one
    """
    if (
        (isinstance(node, ASTFunctionCall)) and
        (node.name in (MULTIPLY_WORD, DIVIDE_WORD)) and
        (len(node.arguments) == 2)
    ):
        left:str = _type_in(node.arguments[0], scope) or ""
        right:str = _type_in(node.arguments[1], scope) or ""
        is_wrong:bool = (fixed_parts(right) is not None)

        if (node.name == MULTIPLY_WORD):
            is_wrong = ((is_wrong) and (fixed_parts(left) is not None))

        if (is_wrong):
            raise ValueError(
                f"{node.name} does not know about fixed point, and would " +
                "give the wrong number here"
            )
