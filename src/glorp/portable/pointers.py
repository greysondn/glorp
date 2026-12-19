"""
Pointers in a portable body: a type of their own, `Pointer[UInt8]`, that holds
an address and what it points at. See docs/language-todo.md, "Four things,
not one".

A pointer costs what its address does. Checking works it out first: a
pointer's type is written as the address's, and what it points at is kept
here by name, so that `*p` can be a load or a store of the right type, and a
pointer is never taken for a number nor a number for a pointer without a
word that says so.
"""

import copy
from collections.abc import Callable

from glorp.lexparse.ast import (
    ASTAssignment,
    ASTBinaryOperation,
    ASTFunctionCall,
    ASTFunctionDef,
    ASTIf,
    ASTList,
    ASTMember,
    ASTNode,
    ASTReference,
    ASTReturn,
    ASTSubscript,
    ASTUnaryOperation,
    ASTWhile,
    ARRAY_PLACE,
    COMPARISONS,
    INTEGER_TYPES,
    LOAD_WORD,
    Operator,
    PLACE_STRUCT,
    POINTER_WORD,
    REFERENCE_WORD,
    STAR_MARK,
    STAR_WORD,
    STORE_WORD,
    UNKNOWN_POINTEE,
    is_struct_type,
    pointer_to,
    statements_in,
)
from glorp.portable import integers

POINTER_MADE:str = "pointer_made"
"""
The annotation that says a call of `reference_of` is where `*x` made a
pointer, so that it is a value and not an argument.
"""

UNKNOWN:str = UNKNOWN_POINTEE
"""
What a pointer points at, where it is a pointer and no more is known.
"""

Rewrite = Callable[[ASTNode], ASTNode]


class PointerMixin:
    """
    What checking does for pointers, for the checker that has it.
    """

    def _typed_pointers(self, function:ASTFunctionDef) -> ASTFunctionDef:
        """
        Write each pointer's type as the address's, and keep what it
        points at.

        Args:
            function: the body

        Returns:
            the body, or a copy where there are pointers

        Raises:
            ValueError: when a name is a pointer to two things
        """
        ret:ASTFunctionDef = function
        is_there:bool = (
            (function.result is not None) and
            (pointer_to(function.result) is not None)
        )

        for parameter in function.parameters:
            if (pointer_to(parameter.type or "") is not None):
                is_there = True

        for node in statements_in(function.body):
            if (
                (isinstance(node, ASTAssignment)) and
                (node.type is not None) and
                (pointer_to(node.type) is not None)
            ):
                is_there = True

        if (is_there):
            ret = copy.deepcopy(function)

            for parameter in ret.parameters:
                inner:str|None = pointer_to(parameter.type or "")

                if (inner is not None):
                    self._take_pointer(parameter.name, inner)
                    parameter.type = self._pointer

            if (ret.result is not None):
                inner = pointer_to(ret.result)

                if (inner is not None):
                    self._result_pointee = inner
                    ret.result = self._pointer

            for node in statements_in(ret.body):
                if (
                    (isinstance(node, ASTAssignment)) and
                    (node.type is not None)
                ):
                    inner = pointer_to(node.type)

                    if (inner is not None):
                        self._take_pointer(node.target.name, inner)
                        node.type = self._pointer
                    else:
                        self._declared_types[node.target.name] = node.type

        return ret

    def _take_pointer(self, name:str, inner:str) -> None:
        """
        Note that a name is a pointer.

        Args:
            name: the name
            inner: what it points at

        Raises:
            ValueError: when it is a pointer to another thing already
        """
        was:str = self._pointees.setdefault(name, inner)

        if (was != inner):
            raise ValueError(
                f"{name} is a pointer to {was} already, and cannot point at " +
                f"{inner} as well"
            )

        if (is_struct_type(inner)):
            self._struct_refs[name] = inner

    def _pointee_of(self, node:ASTNode) -> str|None:
        """
        Say what an expression points at, when it is a pointer.

        Args:
            node: the expression

        Returns:
            the type it points at (UNKNOWN where it is a pointer and no
            more is known), or None when it is no pointer
        """
        ret:str|None = None

        match node:
            case ASTReference():
                ret = self._pointees.get(node.name)
            case ASTFunctionCall() if (node.name == STAR_WORD):
                outer:str|None = self._pointee_of(node.arguments[0])

                if (outer is None):
                    ret = self._place_type(node.arguments[0])
                else:
                    # What a pointer to a pointer points at is a pointer.
                    ret = pointer_to(outer)
            case ASTFunctionCall() if (
                (node.name == REFERENCE_WORD) and
                (POINTER_MADE in node.annotations)
            ):
                ret = self._place_type(node.arguments[0])
            case ASTFunctionCall() if (node.name == POINTER_WORD):
                ret = node.type
            case ASTFunctionCall():
                ret = self._pointer_result(node)
            case ASTBinaryOperation() if (
                node.operator in (Operator.ADD, Operator.SUBTRACT)
            ):
                ret = self._pointee_of(node.left)

                if ((ret is None) and (node.operator == Operator.ADD)):
                    ret = self._pointee_of(node.right)
            case _:
                pass

        return ret

    def _pointer_result(self, node:ASTFunctionCall) -> str|None:
        """
        Say what a call of a function gives a pointer to, if it does.

        Args:
            node: the call

        Returns:
            what it points at, or None when it gives no pointer
        """
        ret:str|None = None
        found:str|None = self._scope.resolve(
            self._function.namespace,
            node.name,
        )

        if (found is not None):
            declared = self._scope.functions.get(found)

            if ((declared is not None) and (declared["body"] is not None)):
                result:str|None = declared["body"].result

                if (result is not None):
                    ret = pointer_to(result)

        return ret

    def _place_type(self, node:ASTNode) -> str:
        """
        Say what type a place has, where it is known.

        Args:
            node: a name, or an element or a field

        Returns:
            the type, a struct's full name for a struct, or UNKNOWN
        """
        ret:str = UNKNOWN

        if (PLACE_STRUCT in node.annotations):
            ret = node.annotations[PLACE_STRUCT]
        elif (ARRAY_PLACE in node.annotations):
            ret = node.annotations[ARRAY_PLACE][1]
        elif (isinstance(node, ASTReference)):
            if (node.name in self._declared_types):
                ret = self._declared_types[node.name]
            elif (node.name in self._parameter_types):
                ret = self._parameter_types[node.name].removeprefix("&")
            else:
                found:str|None = self._scope.resolve(
                    self._function.namespace,
                    node.name,
                )

                if ((found is not None) and (found in self._scope.variables)):
                    ret = self._scope.type_of_variable(
                        self._scope.variables[found],
                    )

        return ret

    def _touches_pointers(self, function:ASTFunctionDef) -> bool:
        """
        Say whether a body calls a function that takes or gives a pointer.

        Args:
            function: the body

        Returns:
            whether it does
        """
        ret:bool = False

        for node in statements_in(function.body):
            for part in _expressions_in(node):
                if (
                    (isinstance(part, ASTFunctionCall)) and
                    (self._pointer_result(part) is not None)
                ):
                    ret = True
                elif (isinstance(part, ASTFunctionCall)):
                    found:str|None = self._scope.resolve(
                        function.namespace,
                        part.name,
                    )
                    declared = self._scope.functions.get(found or "")

                    if ((declared is not None) and (declared["body"])):
                        for parameter in declared["body"].parameters:
                            if (pointer_to(parameter.type or "") is not None):
                                ret = True

        return ret

    def _stars_made(self, body:list[ASTNode]) -> None:
        """
        Write `*x`, where x is no pointer, as the address it is, marked, so
        that a local that is pointed at is put in memory as one that is
        given by reference is.

        Args:
            body: the body, changed where it stands
        """
        def made(node:ASTNode) -> ASTNode:
            ret:ASTNode = node

            if (
                (isinstance(node, ASTFunctionCall)) and
                (node.name == STAR_WORD) and
                (self._pointee_of(node.arguments[0]) is None)
            ):
                ret = ASTFunctionCall(
                    ASTReference(REFERENCE_WORD),
                    node.arguments,
                )
                ret.annotations[POINTER_MADE] = True

            return ret

        _rewrite_all(body, made)

    def _check_pointers(self, body:list[ASTNode]) -> None:
        """
        Refuse a pointer taken for a number or a number for a pointer, and
        a pointer to one thing taken for a pointer to another.

        Args:
            body: the body

        Raises:
            ValueError: when one is
        """
        for node in statements_in(body):
            self._current = node

            match node:
                case ASTAssignment():
                    self._check_assigned(node)
                case ASTReturn() if (node.value is not None):
                    self._check_given(
                        node.value,
                        self._result_pointee,
                        "what it gives back",
                    )

            for part in _expressions_in(node):
                self._check_part(part)

    def _check_assigned(self, node:ASTAssignment) -> None:
        """
        Check what is put in a pointer, or in what is no pointer.

        Args:
            node: the assignment

        Raises:
            ValueError: when a pointer and a number are mixed
        """
        target:ASTNode = node.target

        if (
            (isinstance(target, ASTFunctionCall)) and
            (target.name == STAR_WORD)
        ):
            if (self._pointee_of(target.arguments[0]) is None):
                raise ValueError(
                    f"{STAR_MARK} is written before a pointer to put " +
                    "something where it points"
                )

            held:str = self._pointee_of(target.arguments[0]) or UNKNOWN

            self._check_given(
                node.value,
                pointer_to(held),
                "what it points at",
            )
        elif (isinstance(target, ASTReference)):
            self._check_given(
                node.value,
                self._pointees.get(target.name),
                target.name,
            )
        else:
            self._check_given(node.value, None, "an element")

    def _check_given(
        self,
        value:ASTNode,
        wanted:str|None,
        what:str,
    ) -> None:
        """
        Check that a pointer is given where one is wanted, to what is
        wanted, and no pointer where none is.

        Args:
            value: what is given
            wanted: what a pointer there has to point at, or None where it
                    is no pointer
            what: where it is given, for an error

        Raises:
            ValueError: when it is not
        """
        found:str|None = self._pointee_of(value)

        if ((wanted is None) and (found is not None)):
            raise ValueError(
                f"A pointer is given as {what}, which is no pointer: " +
                f"write {self._pointer}(...) to say it is a number"
            )

        if ((wanted is not None) and (found is None)):
            raise ValueError(
                f"{what} is a pointer, and a number is given: make a " +
                f"pointer with {STAR_MARK}name, or {POINTER_WORD}" +
                f"({wanted}, address)"
            )

        if (
            (wanted is not None) and
            (found is not None) and
            (not _is_same_pointee(wanted, found))
        ):
            raise ValueError(
                f"{what} is a pointer to {wanted}, and a pointer to " +
                f"{found} is given"
            )

    def _check_part(self, part:ASTNode) -> None:
        """
        Check one part of an expression: arithmetic on a pointer, the
        arguments of a call, and a comparison.

        Args:
            part: the part

        Raises:
            ValueError: when a pointer is used as no pointer is
        """
        match part:
            case ASTBinaryOperation():
                self._check_operation(part)
            case ASTUnaryOperation():
                if (self._pointee_of(part.operand) is not None):
                    raise ValueError(
                        f"{part.operator.value} is not of a pointer: write " +
                        f"{self._pointer}(...) to use it as a number"
                    )
            case ASTFunctionCall():
                self._check_call(part)
            case _:
                pass

    def _check_operation(self, node:ASTBinaryOperation) -> None:
        """
        Check arithmetic with a pointer: a pointer moved by a number, and
        pointers compared.

        Args:
            node: the operation

        Raises:
            ValueError: when it is neither
        """
        left:str|None = self._pointee_of(node.left)
        right:str|None = self._pointee_of(node.right)

        if ((left is None) and (right is None)):
            return

        if (node.operator in COMPARISONS):
            if ((left is None) or (right is None)):
                raise ValueError(
                    "A pointer is compared with a pointer: write " +
                    f"{self._pointer}(...) to compare it as a number"
                )

            if (not _is_same_pointee(left, right)):
                raise ValueError(
                    f"A pointer to {left} is compared with a pointer to " +
                    right
                )
        elif (node.operator in (Operator.ADD, Operator.SUBTRACT)):
            if ((left is not None) and (right is not None)):
                raise ValueError(
                    "A pointer is moved by a number, not by a pointer: " +
                    "the difference of two is not in the language yet"
                )

            if ((left is None) and (node.operator == Operator.SUBTRACT)):
                raise ValueError("A number cannot have a pointer taken away")

            self._step_of(left or right or UNKNOWN)
        else:
            raise ValueError(
                f"{node.operator.value} is not of a pointer: write " +
                f"{self._pointer}(...) to use it as a number"
            )

    def _check_call(self, node:ASTFunctionCall) -> None:
        """
        Check what is given to a function that takes a pointer, and that a
        pointer is not given to one that takes none.

        Args:
            node: the call

        Raises:
            ValueError: when one is
        """
        if (node.name in (STAR_WORD, REFERENCE_WORD, POINTER_WORD)):
            if (node.name == POINTER_WORD):
                if (self._pointee_of(node.arguments[0]) is not None):
                    raise ValueError(
                        f"{POINTER_WORD} makes a pointer of an address, " +
                        "and what is given is one already"
                    )

            return

        if (node.name in INTEGER_TYPES):
            return

        found:str|None = self._scope.resolve(
            self._function.namespace,
            node.name,
        )

        if (found is None):
            return

        declared = self._scope.functions.get(found)

        if ((declared is None) or (declared["body"] is None)):
            for argument in node.arguments:
                self._check_given(argument, None, f"an argument of {found}")

            return

        parameters = declared["body"].parameters

        for place, argument in enumerate(node.arguments):
            wanted:str|None = None

            if (place < len(parameters)):
                wanted = pointer_to(parameters[place].type or "")

                if ((parameters[place].type or "").startswith("&")):
                    continue

            self._check_given(
                argument,
                wanted,
                f"argument {place + 1} of {found}",
            )

    def _step_of(self, pointee:str) -> int:
        """
        Say how many bytes a pointer steps: the size of what it points at.

        Args:
            pointee: what it points at

        Returns:
            the bytes

        Raises:
            ValueError: when it is not known, or no integer
        """
        if (pointee == UNKNOWN):
            raise ValueError(
                "What this pointer points at is not known, so how far it " +
                "steps is not: declare a pointer, as p:Pointer[UInt8] = ..."
            )

        held:str = self._held_pointee(pointee)

        if (held not in INTEGER_TYPES):
            raise ValueError(
                f"A pointer to {pointee} does not step: only a pointer to " +
                "an integer, a bool, a char, a fixed point number or a " +
                "pointer does"
            )

        ret:int = integers.bits(held) // 8

        return ret

    def _held_pointee(self, pointee:str) -> str:
        """
        Say what integer holds what a pointer points at: a pointer is held as
        an address.

        Args:
            pointee: what it points at

        Returns:
            the integer's type, or what the type is where it has no integer
        """
        ret:str = self._pointer

        if (pointer_to(pointee) is None):
            ret = integers.integer_holding(pointee)

        return ret

    def _pointer_loaded(self, node:ASTFunctionCall) -> ASTNode:
        """
        Write `*p` as the load it is, and `to_pointer(T, a)` as the address.

        Args:
            node: the call

        Returns:
            the load, or the address

        Raises:
            ValueError: when it is none of those
        """
        ret:ASTNode|None = None

        if (node.name == POINTER_WORD):
            ret = self._elements_loaded(node.arguments[0])
        else:
            pointee:str|None = self._pointee_of(node.arguments[0])

            if (pointee is None):
                raise ValueError(
                    f"{STAR_MARK} is written before a name that is no " +
                    "pointer, to point at it, and what follows is no place"
                )

            if (is_struct_type(pointee)):
                raise ValueError(
                    f"{STAR_MARK} of a pointer to {pointee} is the struct " +
                    "as a whole, which portable code cannot read: name a " +
                    "field, as p.field"
                )

            self._step_of(pointee)
            ret = ASTFunctionCall(
                ASTReference(LOAD_WORD),
                [self._elements_loaded(node.arguments[0])],
                self._held_pointee(pointee),
            )

        return ret

    def _pointer_stored(self, node:ASTAssignment) -> ASTNode:
        """
        Write an assignment to what a pointer points at as the store.

        Args:
            node: the assignment

        Returns:
            the store

        Raises:
            ValueError: when it points at no integer
        """
        pointer:ASTNode = node.target.arguments[0]
        pointee:str = self._pointee_of(pointer) or UNKNOWN

        if (is_struct_type(pointee)):
            raise ValueError(
                f"{STAR_MARK} of a pointer to {pointee} is the struct as a " +
                "whole, which portable code cannot write: name a field, as " +
                "p.field"
            )

        self._step_of(pointee)
        ret:ASTNode = ASTFunctionCall(
            ASTReference(STORE_WORD),
            [
                self._elements_loaded(pointer),
                self._elements_loaded(node.value),
            ],
            self._held_pointee(pointee),
        )

        return ret

    def _pointer_moved(self, node:ASTBinaryOperation) -> ASTNode|None:
        """
        Write a pointer moved by a number as the address moved by that many
        steps.

        Args:
            node: the arithmetic

        Returns:
            the address arithmetic, or None when it is no pointer's
        """
        left:str|None = self._pointee_of(node.left)
        right:str|None = self._pointee_of(node.right)
        ret:ASTNode|None = None

        if (
            (node.operator in (Operator.ADD, Operator.SUBTRACT)) and
            ((left is None) != (right is None))
        ):
            pointer:ASTNode = node.left if (left is not None) else node.right
            number:ASTNode = node.right if (left is not None) else node.left
            step:int = self._step_of(left or right or UNKNOWN)
            ret = ASTBinaryOperation(
                node.operator,
                self._elements_loaded(pointer),
                self._scaled(number, step),
            )

        return ret



def _is_same_pointee(left:str, right:str) -> bool:
    """
    Say whether two pointers may point at the same thing: the same type, or
    where one is not said, or pointers to pointers of the same.

    Args:
        left: what one points at
        right: what the other does

    Returns:
        whether they may
    """
    ret:bool = (UNKNOWN in (left, right)) or (left == right)
    inner_left:str|None = pointer_to(left)
    inner_right:str|None = pointer_to(right)

    if ((not ret) and (None not in (inner_left, inner_right))):
        ret = _is_same_pointee(inner_left, inner_right)

    return ret


def _rewritten(node:ASTNode, change:Rewrite) -> ASTNode:
    """
    Change each node of an expression, the innermost first.

    Args:
        node: the expression
        change: what to make of a node, given it with its parts changed

    Returns:
        the changed expression
    """
    match node:
        case ASTUnaryOperation():
            node.operand = _rewritten(node.operand, change)
        case ASTBinaryOperation():
            node.left = _rewritten(node.left, change)
            node.right = _rewritten(node.right, change)
        case ASTFunctionCall():
            node.arguments = [
                _rewritten(each, change) for each in node.arguments
            ]
        case ASTSubscript():
            node.base = _rewritten(node.base, change)
            node.index = _rewritten(node.index, change)
        case ASTMember():
            node.base = _rewritten(node.base, change)
        case ASTList():
            node.elements = [
                _rewritten(each, change) for each in node.elements
            ]
        case _:
            pass

    return change(node)


def _rewrite_all(body:list[ASTNode], change:Rewrite) -> None:
    """
    Change each node of each expression of a body.

    Args:
        body: the statements, changed where they stand
        change: what to make of a node
    """
    for node in statements_in(body):
        match node:
            case ASTAssignment():
                if (
                    (isinstance(node.target, ASTFunctionCall)) and
                    (node.target.name == STAR_WORD)
                ):
                    # What it is written to is a pointer, or is refused.
                    node.target.arguments = [
                        _rewritten(each, change)
                        for each in node.target.arguments
                    ]
                else:
                    node.target = _rewritten(node.target, change)

                node.value = _rewritten(node.value, change)
            case ASTReturn() if (node.value is not None):
                node.value = _rewritten(node.value, change)
            case ASTIf() | ASTWhile():
                node.condition = _rewritten(node.condition, change)
            case ASTFunctionCall():
                node.arguments = [
                    _rewritten(each, change) for each in node.arguments
                ]
            case _:
                pass


def _expressions_in(node:ASTNode) -> list[ASTNode]:
    """
    List every part of what a statement says itself.

    Args:
        node:  the statement

    Returns:
        the parts
    """
    ret:list[ASTNode] = []
    roots:list[ASTNode] = []

    match node:
        case ASTAssignment():
            roots = [node.target, node.value]
        case ASTReturn() if (node.value is not None):
            roots = [node.value]
        case ASTIf() | ASTWhile():
            roots = [node.condition]
        case ASTFunctionCall():
            roots = [node]
        case _:
            pass

    for root in roots:
        pending:list[ASTNode] = [root]

        while (len(pending) > 0):
            part:ASTNode = pending.pop()
            ret.append(part)

            match part:
                case ASTUnaryOperation():
                    pending.append(part.operand)
                case ASTBinaryOperation():
                    pending.extend([part.left, part.right])
                case ASTFunctionCall():
                    pending.extend(part.arguments)
                case ASTSubscript():
                    pending.extend([part.base, part.index])
                case ASTMember():
                    pending.append(part.base)
                case _:
                    pass

    return ret
