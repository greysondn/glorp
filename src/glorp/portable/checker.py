"""
The check of a portable body: types, names, and the ways through it.

It knows no processor. What it finds is kept beside the tree, which it
leaves as it was, so that each back end lowers without asking again. See
docs/intermediate-language.md, "The portable level, first version".
"""

import copy
import math
from enum import Enum
from typing import TypedDict

from glorp import (
    condition,
    names,
    values,
)
from glorp.address import Address
from glorp.lexparse.ast import (
    ARRAY_PLACE,
    ARRAY_SHAPE,
    ARRAY_WHOLE,
    COPY_WORD,
    ASTAssignment,
    ASTBinaryOperation,
    ASTData,
    ASTFunctionCall,
    ASTFunctionDef,
    ASTIf,
    ASTInstruction,
    ASTGoto,
    ASTLabel,
    ASTLabelReference,
    ASTNode,
    ASTList,
    ASTMember,
    ASTNumber,
    ASTOperand,
    ASTReference,
    ASTReturn,
    ASTSubscript,
    ASTUnaryOperation,
    ASTWhile,
    COMPARISONS,
    INTEGER_TYPES,
    LINE,
    LOAD_WORD,
    Operator,
    STORE_WORD,
    blocks_of,
    check_index,
    expression_nodes,
    array_parts,
    expressions_of,
    spelled_before,
    statements_in,
)
from glorp.portable import integers
from glorp.portable.scope import (
    Declared,
    Scope,
    Signature,
)

LOCAL_ADDRESS:str = "local_address"
"""
The call that checking writes for where a local array is on the stack. It is
no word of source: a name of one is no array unless checking wrote it.
"""

MOST_UNROLLED:int = 16
"""
The most elements that a fill is written out as stores for, and not a loop.
"""

ADDRESS_OF:str = "address_of"
"""
The named call that gives where something is.
"""

OWN_WORDS:frozenset[str] = frozenset(
    (ADDRESS_OF, LOAD_WORD, STORE_WORD, COPY_WORD) + INTEGER_TYPES
)
"""
The level's own words, which a module may not take as a name of its own.
"""

CONDITION_OPERATORS:frozenset[Operator] = frozenset((
    Operator.AND,
    Operator.OR,
    Operator.NOT,
    *COMPARISONS,
))
"""
The operators that make a condition and not a value.
"""

SHIFTS:frozenset[Operator] = frozenset((
    Operator.SHIFT_LEFT,
    Operator.SHIFT_RIGHT,
))
"""
The operators whose right is a count and has a type of its own.
"""


class Kind(Enum):
    """
    What a call in a portable body is.
    """

    CALL = "a call"
    CONVERT = "a conversion"
    LOAD = "a load"
    STORE = "a store"
    ADDRESS_OF = "an address"
    LOCAL_ADDRESS = "the address of a local array"


class Callee(TypedDict):
    """
    What one call means.

    Keys:
        kind: which kind it is
        type: the type given back, converted to, loaded or stored
        parameters: the types of what it is given
        convention: the callee's convention, or None for the usual one
        address: where the callee is, or None where it is no call
    """

    kind:Kind
    type:str|None
    parameters:list[str]
    convention:str|None
    address:Address|None


class Checked:
    """
    A body with all that was found out about it.
    """

    def __init__(
        self,
        function:ASTFunctionDef,
        signature:Signature,
        convention:str|None,
    ) -> None:
        """
        Make one with only its signature known.

        Args:
            function: the body, which is never changed
            signature: its signature
            convention: its convention, or None for the usual one
        """
        self.function:ASTFunctionDef = function
        self.convention:str|None = convention
        self.parameters:list[tuple[str, str]] = []
        self.result:str|None = signature["result"]
        self.locals:dict[str, str] = {}
        self.arrays:dict[str, tuple[str, tuple[int, ...]]] = {}
        self.types:dict[ASTNode, str] = {}
        self.variables:dict[ASTNode, values.Variable] = {}
        self.calls:dict[ASTNode, Callee] = {}
        self.falls_through:bool = True

        for place, parameter in enumerate(function.parameters):
            type_:str = signature["parameters"][place]

            self.parameters.append((parameter.name, type_))
            self.locals[parameter.name] = type_

    @property
    def name(self) -> str:
        """
        The body's full name in source.

        Returns:
            its namespace and name, with dots
        """
        ret:str = names.qualified(self.function.namespace, self.function.name)

        return ret

    def called(self) -> list[Address]:
        """
        List where it calls.

        Returns:
            each address, once for each call
        """
        ret:list[Address] = []

        for callee in self.calls.values():
            if (callee["address"] is not None):
                ret.append(callee["address"])

        return ret

    def labels(self) -> set[str]:
        """
        List the labels the body names itself.

        Returns:
            their names
        """
        ret:set[str] = set()

        for node in statements_in(self.function.body):
            if (isinstance(node, ASTLabel)):
                ret.add(node.name)

        return ret

    def has_call(self, node:ASTNode) -> bool:
        """
        Say whether working an expression out calls a function.

        Args:
            node: the expression

        Returns:
            True when it does
        """
        ret:bool = False

        for inner in expression_nodes(node):
            if (inner in self.calls):
                if (self.calls[inner]["kind"] == Kind.CALL):
                    ret = True

        return ret


class Checker:
    """
    Checks one body for one place it is to go, once.
    """

    def __init__(
        self,
        function:ASTFunctionDef,
        scope:Scope,
        pointer_type:str,
        declared:Declared|None=None,
    ) -> None:
        """
        Get ready to check a body.

        Args:
            function: the body
            scope: what it can see
            pointer_type: the type of an address on its processor
            declared: what is said of the function it stands for, or None

        Raises:
            ValueError: when its signature does not hold up
        """
        self._scope:Scope = scope
        self._pointer:str = pointer_type
        self._arrays:dict[str, tuple[str, tuple[int|None, ...]]] = {}
        self._references:dict[str, tuple[str, tuple[int|None, ...]]] = {}
        self._wanted:dict[ASTNode, list[tuple[str, tuple[int|None, ...]]|None]] = {}
        self._hoisted:list[ASTNode] = []
        self._copies:int = 0
        signature:Signature = scope.signature_of_body(function, declared)

        for place, parameter in enumerate(function.parameters):
            shape:tuple[str, tuple[int|None, ...]]|None = _shape_of(
                signature["parameters"][place],
                parameter.name,
            )

            if (shape is not None):
                self._references[parameter.name] = shape

        self._function:ASTFunctionDef = function
        self._function = self._with_elements_loaded(function)
        function = self._function
        self._natural_types:dict[ASTNode, str|None] = {}

        convention:str|None = None

        if (declared is not None):
            convention = declared["convention"]

        self._label_state:dict[str, set[str]] = {}
        self._checked:Checked = Checked(
            function,
            signature,
            convention,
        )
        self._checked.arrays.update(self._arrays)

        # An array that is passed in is where it is, and the body has the
        # address.
        for place, (name, _) in enumerate(self._checked.parameters):
            if (name in self._references):
                self._checked.parameters[place] = (name, self._pointer)
                self._checked.locals[name] = self._pointer

    def check(self) -> Checked:
        """
        Check the body.

        Returns:
            what was found

        Raises:
            LookupError: when a name is not bound
            NotImplementedError: when it needs what is not built
            ValueError: when it breaks one of the portable level's rules
        """
        self._refuse_arrays()
        self._declare_locals()
        self._check_labels()

        assigned:set[str] = set()

        for name, _ in self._checked.parameters:
            assigned.add(name)

        self._flow(assigned)

        after:set[str]|None = self._block(self._function.body, assigned)
        self._checked.falls_through = (after is not None)

        if (
            (self._checked.falls_through) and
            (self._checked.result is not None)
        ):
            raise ValueError(
                f"{self._checked.name} gives back a " +
                f"{self._checked.result}, and can end without a return"
            )

        ret:Checked = self._checked

        return ret

    def _with_elements_loaded(
        self,
        function:ASTFunctionDef,
    ) -> ASTFunctionDef:
        """
        Write each element of an array as the load or store at its address
        that it means, and each local array's start as stack space, in a
        copy of the body, as the address type is the processor's.

        Args:
            function: the body

        Returns:
            the body, or when it has such an element or a local array a copy
            with them written out

        Raises:
            ArrayIndexError: when an index known when building is past the end
            NotImplementedError: when a local array is of what is not built
            ValueError: when a local array is used as a whole, or is
                        declared as two shapes
        """
        ret:ASTFunctionDef = function
        found:bool = (len(self._references) > 0) or any(
            (_is_local_array(node)) or
            any(
                (ARRAY_PLACE in part.annotations) or
                (ARRAY_WHOLE in part.annotations) or
                (
                    (isinstance(part, ASTFunctionCall)) and
                    (part.name == COPY_WORD)
                )
                for part in _parts_of(node)
            )
            for node in statements_in(function.body)
        )

        if (found):
            ret = copy.deepcopy(function)
            self._find_local_arrays(ret.body)
            self._refuse_whole_arrays(ret.body)
            self._load_in_block(ret.body)

        return ret

    def _find_local_arrays(self, body:list[ASTNode]) -> None:
        """
        Take note of every local array that is declared.

        Args:
            body: the body

        Raises:
            NotImplementedError: when its elements are not integers
            ValueError: when one is declared twice as different shapes, or
                        its length is not known
        """
        for node in statements_in(body):
            if (not _is_local_array(node)):
                continue

            parts:tuple[str, tuple[int|None, ...]] = array_parts(node.type)
            element, counts = parts
            name:str = node.target.name

            if (element not in INTEGER_TYPES):
                raise NotImplementedError(
                    f"{name} is {node.type}: only an array of integers can " +
                    "be a local for now"
                )

            dims:list[int|None] = list(counts)

            if (dims[0] is None):
                if (isinstance(node.value, ASTList)):
                    dims[0] = len(node.value.elements)
                else:
                    raise ValueError(
                        f"{name} is a fill with no length: it has to be " +
                        "known in advance"
                    )

            known:tuple[str, tuple[int, ...]] = (element, tuple(dims))
            was:tuple[str, tuple[int, ...]] = self._arrays.setdefault(
                name,
                known,
            )

            if (was != known):
                raise ValueError(f"{name} is {was[0]}{list(was[1])} " +
                                 "already, and cannot be another as well")


    def _refuse_whole_arrays(self, body:list[ASTNode]) -> None:
        """
        Refuse an array named as a whole where only an element, or the
        argument of a call, can be.

        Args:
            body: the body

        Raises:
            ValueError: when one is
        """
        kept:set[int] = set()

        for node in statements_in(body):
            parts:list[ASTNode] = _parts_of(node)

            if (
                (isinstance(node, ASTAssignment)) and
                (node.target.name in self._arrays) and
                (isinstance(node.target, ASTReference))
            ):
                kept.add(id(node.target))

            for part in parts:
                base:ASTNode = part

                while (isinstance(base, ASTSubscript)):
                    base = base.base

                    if (isinstance(base, ASTReference)):
                        kept.add(id(base))

                if (
                    (isinstance(part, ASTFunctionCall)) and
                    (part.name not in NO_ARRAY_WORDS)
                ):
                    for argument in part.arguments:
                        kept.add(id(argument))

            for part in parts:
                is_whole:bool = (
                    (isinstance(part, ASTReference)) and
                    (
                        (part.name in self._arrays) or
                        (part.name in self._references) or
                        (ARRAY_WHOLE in part.annotations)
                    )
                )

                if ((is_whole) and (id(part) not in kept)):
                    raise ValueError(
                        f"{part.name} is an array, so it is no value: " +
                        "write which element, as " +
                        f"{part.name}[0], or pass it to a function, or " +
                        f"{COPY_WORD}(...) it to pass"
                    )

    def _load_in_block(self, block:list[ASTNode]) -> None:
        """
        Write elements out in a block and the blocks in it, in place.

        Args:
            block: the statements
        """
        place:int = 0

        while (place < len(block)):
            node:ASTNode = block[place]
            made:list[ASTNode]|None = None

            match node:
                case ASTAssignment() if (self._is_whole_array(node.target)):
                    made = self._initialised(node)
                case ASTAssignment() if (self._is_element(node.target)):
                    made = [ASTFunctionCall(
                        ASTReference(STORE_WORD),
                        [
                            self._address_of_element(node.target),
                            self._elements_loaded(node.value),
                        ],
                        self._element_type(node.target),
                    )]
                case ASTAssignment() | ASTReturn():
                    if (node.value is not None):
                        node.value = self._elements_loaded(node.value)
                case ASTIf() | ASTWhile():
                    node.condition = self._elements_loaded(node.condition)
                case ASTFunctionCall():
                    block[place] = self._elements_loaded(node)
                case _:
                    pass

            # What a statement needs made first is its own, not its blocks'.
            pending:list[ASTNode] = self._hoisted
            self._hoisted = []

            for inner in blocks_of(node):
                self._load_in_block(inner)

            if (len(pending) > 0):
                if (isinstance(node, (ASTIf, ASTWhile))):
                    raise ValueError(
                        f"{COPY_WORD}(...) is not allowed in a condition: " +
                        "it would be made once, and not as often as the " +
                        "condition is worked out"
                    )

                made = [*pending, *(made or [node])]

            if (made is not None):
                block[place:place + 1] = made
                place += len(made)
            else:
                place += 1

    def _is_whole_array(self, target:ASTNode) -> bool:
        """
        Say whether an assignment's target is a local array as a whole.

        Args:
            target: the target

        Returns:
            whether it is
        """
        ret:bool = (
            (isinstance(target, ASTReference)) and
            (target.name in self._arrays)
        )

        return ret

    def _is_element(self, node:ASTNode) -> bool:
        """
        Say whether a node is an element of an array, the map's, a local or
        one passed in.

        Args:
            node: the node

        Returns:
            whether it is
        """
        ret:bool = (
            (isinstance(node, ASTSubscript)) and
            ((ARRAY_PLACE in node.annotations) or
             (self._root_of(node).name in self._arrays) or
             (self._root_of(node).name in self._references))
        )

        return ret

    @staticmethod
    def _root_of(node:ASTSubscript) -> ASTReference:
        """
        Find the name under a subscript's indexes.

        Args:
            node: the subscript

        Returns:
            the name
        """
        base:ASTNode = node

        while (isinstance(base, ASTSubscript)):
            base = base.base

        return base

    def _element_type(self, node:ASTSubscript) -> str:
        """
        Say what an element's type is.

        Args:
            node: the element

        Returns:
            the type
        """
        ret:str = ""

        if (ARRAY_PLACE in node.annotations):
            ret = node.annotations[ARRAY_PLACE][1]
        else:
            name:str = self._root_of(node).name
            ret = (self._arrays.get(name) or self._references[name])[0]

        return ret

    def _initialised(self, node:ASTAssignment) -> list[ASTNode]:
        """
        Write a local array's start values or fill as stores.

        Args:
            node: the assignment of a list or a number to the whole array

        Returns:
            the statements: a store for each element, or for a long fill a
            loop

        Raises:
            ValueError: when a list is not the array's shape
        """
        name:str = node.target.name
        element, dims = self._arrays[name]
        size:int = integers.bits(element) // 8
        ret:list[ASTNode] = []
        start:ASTNode = ASTFunctionCall(
            ASTReference(LOCAL_ADDRESS),
            [ASTReference(name)],
        )

        if (isinstance(node.value, ASTList)):
            values:list[ASTNode] = _flattened(name, node.value, dims)

            for place, value in enumerate(values):
                ret.append(ASTFunctionCall(
                    ASTReference(STORE_WORD),
                    [
                        self._offset(start, place * size),
                        self._elements_loaded(value),
                    ],
                    element,
                ))
        elif (math.prod(dims) <= MOST_UNROLLED):
            for place in range(math.prod(dims)):
                ret.append(ASTFunctionCall(
                    ASTReference(STORE_WORD),
                    [
                        self._offset(start, place * size),
                        self._elements_loaded(copy.deepcopy(node.value)),
                    ],
                    element,
                ))
        else:
            ret = self._filled(name, node.value, element, math.prod(dims))

        return ret

    def _filled(
        self,
        name:str,
        value:ASTNode,
        element:str,
        count:int,
    ) -> list[ASTNode]:
        """
        Write a fill of many elements as a loop.

        Args:
            name: the array
            value: what each is set to
            element: their type
            count: how many

        Returns:
            the statements
        """
        counter:ASTReference = ASTReference(f"fill_{name}")
        size:int = integers.bits(element) // 8
        step:ASTNode = ASTFunctionCall(ASTReference(self._pointer), [counter])
        address:ASTNode = ASTBinaryOperation(
            Operator.ADD,
            ASTFunctionCall(
                ASTReference(LOCAL_ADDRESS),
                [ASTReference(name)],
            ),
            self._shifted(step, size),
        )
        loop:ASTWhile = ASTWhile(
            ASTBinaryOperation(
                Operator.LESS,
                ASTReference(counter.name),
                ASTNumber(count),
            ),
        )
        loop.body = [
            ASTFunctionCall(
                ASTReference(STORE_WORD),
                [address, self._elements_loaded(value)],
                element,
            ),
            ASTAssignment(
                ASTReference(counter.name),
                ASTBinaryOperation(
                    Operator.ADD,
                    ASTReference(counter.name),
                    ASTNumber(1),
                ),
            ),
        ]
        ret:list[ASTNode] = [
            ASTAssignment(
                ASTReference(counter.name),
                ASTNumber(0),
                self._pointer,
            ),
            loop,
        ]

        return ret

    def _shifted(self, step:ASTNode, size:int) -> ASTNode:
        """
        Multiply by a power of two, as a shift.

        Args:
            step: what is multiplied
            size: the power of two

        Returns:
            the expression
        """
        ret:ASTNode = step

        if (size > 1):
            ret = ASTBinaryOperation(
                Operator.SHIFT_LEFT,
                step,
                ASTNumber(size.bit_length() - 1),
            )

        return ret

    @staticmethod
    def _offset(start:ASTNode, number:int) -> ASTNode:
        """
        Write an address and a number of bytes on.

        Args:
            start: the address
            number: the bytes

        Returns:
            the expression
        """
        ret:ASTNode = start

        if (number != 0):
            ret = ASTBinaryOperation(Operator.ADD, start, ASTNumber(number))

        return ret

    def _elements_loaded(self, node:ASTNode) -> ASTNode:
        """
        Write out the elements in an expression.

        Args:
            node: the expression

        Returns:
            it, or for an element the load that it is
        """
        ret:ASTNode = node

        match node:
            case ASTSubscript() if (self._is_element(node)):
                ret = ASTFunctionCall(
                    ASTReference(LOAD_WORD),
                    [self._address_of_element(node)],
                    self._element_type(node),
                )
            case ASTUnaryOperation():
                node.operand = self._elements_loaded(node.operand)
            case ASTBinaryOperation():
                node.left = self._elements_loaded(node.left)
                node.right = self._elements_loaded(node.right)
            case ASTFunctionCall() if (node.name == COPY_WORD):
                raise ValueError(
                    f"{COPY_WORD}(...) is only passed as an argument, to " +
                    "make a value of an array"
                )
            case ASTFunctionCall():
                node.arguments = [
                    self._argument_loaded(node, argument)
                    for argument in node.arguments
                ]
            case _:
                pass

        return ret

    def _argument_loaded(self, call:ASTFunctionCall, node:ASTNode) -> ASTNode:
        """
        Write out an argument: an element, or a whole array as its address,
        or a copy of one.

        Args:
            call: the call it is given to
            node: the argument

        Returns:
            it as it is to be lowered
        """
        ret:ASTNode = node
        whole:tuple[str, tuple[int|None, ...]]|None = None

        if (
            (isinstance(node, ASTFunctionCall)) and
            (node.name == COPY_WORD) and
            (call.name not in NO_ARRAY_WORDS)
        ):
            ret = self._copied(node)
        elif (
            (isinstance(node, ASTReference)) and
            (call.name not in NO_ARRAY_WORDS)
        ):
            if (node.name in self._arrays):
                ret = self._array_start(node.name)
                whole = self._arrays[node.name]
            elif (node.name in self._references):
                whole = self._references[node.name]
            elif (ARRAY_WHOLE in node.annotations):
                start, element, dims = node.annotations[ARRAY_WHOLE]
                ret = ASTFunctionCall(
                    ASTReference(ADDRESS_OF),
                    [ASTReference(start.name)],
                )
                whole = (element, dims)

            if (whole is not None):
                ret.annotations[ARRAY_SHAPE] = whole
        else:
            ret = self._elements_loaded(node)

        return ret

    def _copied(self, node:ASTFunctionCall) -> ASTNode:
        """
        Make a value of an array: a new local array, copied into before the
        statement, and its address.

        Args:
            node: the call of copy

        Returns:
            the new array's address, with its shape

        Raises:
            ValueError: when it is not given one array whose length is known
        """
        self._check_not_mapped(COPY_WORD)

        if (
            (len(node.arguments) != 1) or
            (not isinstance(node.arguments[0], ASTReference))
        ):
            raise ValueError(f"{COPY_WORD} takes the name of one array")

        source:ASTNode = self._argument_loaded(
            ASTFunctionCall(ASTReference("copying")),
            node.arguments[0],
        )

        if (ARRAY_SHAPE not in source.annotations):
            raise ValueError(
                f"{node.arguments[0].name} is no array, so it cannot be " +
                f"given to {COPY_WORD}"
            )

        element, dims = source.annotations[ARRAY_SHAPE]

        if (any(count is None for count in dims)):
            raise ValueError(
                f"{node.arguments[0].name} has no length known here, so " +
                f"{COPY_WORD} does not know how much to make"
            )

        self._copies += 1
        name:str = f"copy_{self._copies}"
        self._arrays[name] = (element, dims)
        count:int = math.prod(dims)
        size:int = integers.bits(element) // 8
        self._hoisted.extend(self._copy_statements(
            name,
            source,
            element,
            count,
            size,
        ))
        ret:ASTNode = self._array_start(name)
        ret.annotations[ARRAY_SHAPE] = (element, dims)

        return ret

    def _copy_statements(
        self,
        name:str,
        source:ASTNode,
        element:str,
        count:int,
        size:int,
    ) -> list[ASTNode]:
        """
        Write the stores that copy an array's elements: one for each when
        there are few, and otherwise a loop.

        Args:
            name: the new array
            source: where the old one starts
            element: the elements' type
            count: how many
            size: the bytes of one

        Returns:
            the statements
        """
        ret:list[ASTNode] = []

        # What is read is no array to pass on, only where one starts.
        source.annotations.pop(ARRAY_SHAPE, None)

        if (count <= MOST_UNROLLED):
            for place in range(count):
                ret.append(ASTFunctionCall(
                    ASTReference(STORE_WORD),
                    [
                        self._offset(self._array_start(name), place * size),
                        ASTFunctionCall(
                            ASTReference(LOAD_WORD),
                            [self._offset(
                                copy.deepcopy(source),
                                place * size,
                            )],
                            element,
                        ),
                    ],
                    element,
                ))
        else:
            counter:str = f"fill_{name}"
            step:ASTNode = self._shifted(
                ASTFunctionCall(
                    ASTReference(self._pointer),
                    [ASTReference(counter)],
                ),
                size,
            )
            loop:ASTWhile = ASTWhile(
                ASTBinaryOperation(
                    Operator.LESS,
                    ASTReference(counter),
                    ASTNumber(count),
                ),
            )
            loop.body = [
                ASTFunctionCall(
                    ASTReference(STORE_WORD),
                    [
                        ASTBinaryOperation(
                            Operator.ADD,
                            self._array_start(name),
                            copy.deepcopy(step),
                        ),
                        ASTFunctionCall(
                            ASTReference(LOAD_WORD),
                            [ASTBinaryOperation(
                                Operator.ADD,
                                copy.deepcopy(source),
                                copy.deepcopy(step),
                            )],
                            element,
                        ),
                    ],
                    element,
                ),
                ASTAssignment(
                    ASTReference(counter),
                    ASTBinaryOperation(
                        Operator.ADD,
                        ASTReference(counter),
                        ASTNumber(1),
                    ),
                ),
            ]
            ret = [
                ASTAssignment(
                    ASTReference(counter),
                    ASTNumber(0),
                    self._pointer,
                ),
                loop,
            ]

        return ret

    def _address_of_element(self, node:ASTSubscript) -> ASTNode:
        """
        Write where an element is: its array's address, and for each index
        known only at run time, the index as an address times the bytes of
        a step.

        Args:
            node: the element

        Returns:
            the expression

        Raises:
            ArrayIndexError: when an index known now is past the end
            ValueError: when a local array has fewer indexes than lengths
        """
        ret:ASTNode|None = None
        terms:list[tuple[ASTNode, int]] = []

        if (ARRAY_PLACE in node.annotations):
            start, _, terms = node.annotations[ARRAY_PLACE]
            ret = ASTFunctionCall(
                ASTReference(ADDRESS_OF),
                [ASTReference(start.name)],
            )
            ret = self._offset(ret, start.addend)
        else:
            ret, terms = self._place_in_local(node)

        for index, stride in terms:
            ret = ASTBinaryOperation(
                Operator.ADD,
                ret,
                self._scaled(index, stride),
            )

        return ret

    def _place_in_local(
        self,
        node:ASTSubscript,
    ) -> tuple[ASTNode, list[tuple[ASTNode, int]]]:
        """
        Find where an element of a local array, or of one passed in, is.

        Args:
            node: the element

        Returns:
            the array's address moved on by each index known when building,
            and each index that is not with its step in bytes

        Raises:
            ArrayIndexError: when an index known now is past the end
            ValueError: when there are not as many indexes as lengths
        """
        indexes:list[ASTSubscript] = []
        base:ASTNode = node

        while (isinstance(base, ASTSubscript)):
            indexes.insert(0, base)
            base = base.base

        name:str = base.name
        element, dims = self._arrays.get(name) or self._references[name]
        size:int = integers.bits(element) // 8

        if (len(indexes) != len(dims)):
            raise ValueError(
                f"{name} has {len(dims)} lengths and is given " +
                f"{len(indexes)} indexes: an element is one number"
            )

        delta:int = 0
        terms:list[tuple[ASTNode, int]] = []

        for place, each in enumerate(indexes):
            stride:int = size * math.prod(dims[place + 1:])
            each.index = self._elements_loaded(each.index)

            if (isinstance(each.index, ASTNumber)):
                if (dims[place] is not None):
                    check_index(name, each.index.value, dims[place])

                delta += each.index.value * stride
            else:
                terms.append((each.index, stride))

        ret:ASTNode = self._offset(self._array_start(name), delta)

        return ret, terms

    def _array_start(self, name:str) -> ASTNode:
        """
        Write where a local array or one passed in starts.

        Args:
            name: the array

        Returns:
            the expression: the address of a local's stack space, or the
            address that a parameter is
        """
        ret:ASTNode|None = None

        if (name in self._arrays):
            ret = ASTFunctionCall(
                ASTReference(LOCAL_ADDRESS),
                [ASTReference(name)],
            )
        else:
            ret = ASTReference(name)

        return ret

    def _scaled(self, index:ASTNode, stride:int) -> ASTNode:
        """
        Write an index times a number of bytes, as the level has no
        multiplication: a shift for each bit that is set, added.

        Args:
            index: the index
            stride: the bytes

        Returns:
            the expression, in the address type

        Raises:
            ValueError: when more than one shift is needed and the index
                        is not a plain expression, which would be worked
                        out more than once
        """
        shifts:list[int] = [
            bit for bit in range(stride.bit_length())
            if ((stride >> bit) & 1)
        ]

        if (
            (len(shifts) > 1) and
            (not all(_is_repeatable(part) for part in expression_nodes(index)))
        ):
            raise ValueError(
                f"An index with a step of {stride} bytes is worked out " +
                "more than once: write it in a local first"
            )

        ret:ASTNode|None = None

        for bit in shifts:
            step:ASTNode = ASTFunctionCall(
                ASTReference(self._pointer),
                [self._elements_loaded(copy.deepcopy(index))],
            )

            if (bit != 0):
                step = ASTBinaryOperation(
                    Operator.SHIFT_LEFT,
                    step,
                    ASTNumber(bit),
                )

            if (ret is None):
                ret = step
            else:
                ret = ASTBinaryOperation(Operator.ADD, ret, step)

        return ret

    def _refuse_arrays(self) -> None:
        """
        Refuse an array, which the portable level does not lower yet.

        Raises:
            NotImplementedError: when a parameter, the result or a local is
                                 an array or a list is written
        """
        found:str|None = None
        types:list[str|None] = [self._function.result]

        for node in statements_in(self._function.body):
            if (isinstance(node, ASTAssignment)):
                types.append(node.type)

                if (isinstance(node.value, ASTList)):
                    found = node.target.name

                if (isinstance(node.target, (ASTSubscript, ASTMember))):
                    found = f"{node.target.name}[...]"

            for expression in expressions_of(node):
                for part in expression_nodes(expression):
                    if (isinstance(part, (ASTSubscript, ASTMember))):
                        found = f"{part.name}[...]"

        for type_ in types:
            if ((type_ is not None) and (array_parts(type_) is not None)):
                found = type_

        if (found is not None):
            raise NotImplementedError(
                f"{self._function.name} uses an array ({found}): arrays are " +
                "read and printed, but not lowered by either compiler yet " +
                "(docs/language-todo.md, \"Arrays: the meaning\")"
            )

    def _declare_locals(self) -> None:
        """
        Find every local first, as a name is one for all of the body.

        Raises:
            ValueError: when one is declared as two types
        """
        for node in statements_in(self._function.body):
            if (isinstance(node, ASTAssignment)):
                if (node.type is not None):
                    self._declare(node)

    def _declare(self, node:ASTAssignment) -> None:
        """
        Take one declaration.

        Args:
            node: the declaration

        Raises:
            ValueError: when the local is another type already
        """
        name:str = node.target.name
        known:str = self._checked.locals.setdefault(name, node.type)

        if (known != node.type):
            raise ValueError(
                f"{self._place(node)}{name} is {known} already, and " +
                f"cannot be {node.type} as well"
            )

    def _check_labels(self) -> None:
        """
        Check the labels and the gotos that go to them.

        A label is at the top of the body, not in an if or while: what is
        surely assigned on a jump into a block is not worked out.

        Raises:
            NotImplementedError: for a label inside a block
            ValueError: for a label twice, or a goto to none
        """
        top:set[str] = set()

        for node in self._function.body:
            if (isinstance(node, ASTLabel)):
                if (node.name in top):
                    raise ValueError(
                        f"{self._place(node)}the label {node.name} is " +
                        "there twice"
                    )

                top.add(node.name)

        for node in statements_in(self._function.body):
            if ((isinstance(node, ASTLabel)) and (node.name not in top)):
                raise NotImplementedError(
                    f"{self._place(node)}the label {node.name} is inside " +
                    "an if or while, and a jump into a block is not built: " +
                    "put it at the top of the body"
                )

            if ((isinstance(node, ASTGoto)) and (node.target.name not in top)):
                raise ValueError(
                    f"{self._place(node)}goes to {node.target.name}, which " +
                    "the body has not"
                )

    def _flow(self, assigned:set[str]) -> None:
        """
        Work out what is surely assigned at each label.

        A label is reached by falling into it and by each goto to it, so what
        is sure there is what is sure on every one of those ways. A goto back
        changes what is sure at its label, which changes what follows it, so
        this goes round until nothing changes. What is sure only ever
        shrinks, so it ends.

        Args:
            assigned: the locals that surely have values at the start
        """
        jumped:dict[str, set[str]] = {}
        changed:bool = True

        self._label_state = {}

        while (changed):
            before:dict[str, set[str]] = {}

            for name, held in jumped.items():
                before[name] = set(held)

            self._flow_block(self._function.body, assigned, jumped)
            changed = (jumped != before)

    def _flow_block(
        self,
        body:list[ASTNode],
        assigned:set[str]|None,
        jumped:dict[str, set[str]],
    ) -> set[str]|None:
        """
        Follow what is surely assigned down a block, noting each goto.

        Args:
            body: its statements
            assigned: the locals that surely have values on the way in, or
                      None when nothing reaches it
            jumped: what is sure at each goto to a label, which is added to

        Returns:
            what is sure on the way out, or None when there is no way out
        """
        ret:set[str]|None = None

        if (assigned is not None):
            ret = set(assigned)

        for node in body:
            match node:
                case ASTLabel():
                    state:set[str]|None = _joined(
                        ret,
                        jumped.get(node.name),
                    )

                    # What nothing reaches is checked for all but order.
                    if (state is None):
                        state = set(self._checked.locals)

                    self._label_state[node.name] = state
                    ret = set(state)
                case ASTAssignment():
                    if (
                        (ret is not None) and
                        (node.target.name in self._checked.locals)
                    ):
                        ret.add(node.target.name)
                case ASTReturn():
                    ret = None
                case ASTGoto():
                    if (ret is not None):
                        name:str = node.target.name

                        if (name in jumped):
                            jumped[name] = jumped[name] & ret
                        else:
                            jumped[name] = set(ret)

                    ret = None
                case ASTIf():
                    held:set[str]|None = self._flow_block(
                        node.body,
                        ret,
                        jumped,
                    )
                    not_held:set[str]|None = self._flow_block(
                        node.otherwise,
                        ret,
                        jumped,
                    )
                    ret = _joined(held, not_held)
                case ASTWhile():
                    # It may run no times, so what it assigns is not sure.
                    self._flow_block(node.body, ret, jumped)
                case _:
                    pass

        return ret

    def _place(self, node:ASTNode) -> str:
        """
        Say where a statement is, for an error.

        Args:
            node: the statement

        Returns:
            the body's name, and the line where that is known
        """
        ret:str = f"{self._checked.name}: "

        if (LINE in node.annotations):
            ret = f"{self._checked.name}, line {node.annotations[LINE]}: "

        return ret

    def _block(
        self,
        body:list[ASTNode],
        assigned:set[str],
    ) -> set[str]|None:
        """
        Check a block.

        Args:
            body: its statements
            assigned: the locals that surely have values on the way in

        Returns:
            those on the way out, or None when there is no way out
        """
        ret:set[str]|None = set(assigned)

        for node in body:
            reaching:set[str] = set(self._checked.locals)

            # A label is reached by falling in and by every goto to it.
            if (isinstance(node, ASTLabel)):
                ret = set(self._label_state[node.name])

            # What cannot be reached is still checked, for all but order.
            if (ret is not None):
                reaching = ret

            after:set[str]|None = self._statement(node, reaching)

            if (ret is not None):
                ret = after

        return ret

    def _statement(self, node:ASTNode, assigned:set[str]) -> set[str]|None:
        """
        Check one statement and the blocks it has.

        Args:
            node: the statement
            assigned: the locals that surely have values on the way in

        Returns:
            those on the way out, or None when there is no way out

        Raises:
            LookupError: when a name is not bound, saying which line
            NotImplementedError: when it is not built, saying which line
            ValueError: when it breaks a rule, saying which line
        """
        ret:set[str]|None = set(assigned)

        # Only the line's own errors get its line: a block's have theirs.
        try:
            self._check_names(node, assigned)
            self._check_line(node, assigned)
        except LookupError as error:
            raise LookupError(f"{self._place(node)}{error}") from error
        except NotImplementedError as error:
            raise NotImplementedError(
                f"{self._place(node)}{error}"
            ) from error
        except ValueError as error:
            raise ValueError(f"{self._place(node)}{error}") from error

        match node:
            case ASTAssignment():
                if (node.target.name in self._checked.locals):
                    ret.add(node.target.name)
            case ASTReturn() | ASTGoto():
                ret = None
            case ASTIf():
                held:set[str]|None = self._block(node.body, assigned)
                not_held:set[str]|None = self._block(node.otherwise, assigned)
                ret = _joined(held, not_held)
            case ASTWhile():
                # It may run no times, so what it assigns is not sure.
                self._block(node.body, assigned)
            case _:
                # Nothing else assigns or leaves.
                pass

        return ret

    def _check_names(self, node:ASTNode, assigned:set[str]) -> None:
        """
        Refuse a local that is used before it surely has a value.

        Args:
            node: the statement
            assigned: the locals that surely have one

        Raises:
            ValueError: when one is
        """
        for root in expressions_of(node):
            for inner in expression_nodes(root):
                if (
                    (isinstance(inner, ASTReference)) and
                    (inner.name in self._checked.locals) and
                    (inner.name not in assigned)
                ):
                    raise ValueError(
                        f"{inner.name} is a local here and may not " +
                        "have a value yet"
                    )

    def _check_line(self, node:ASTNode, assigned:set[str]) -> None:
        """
        Check what one statement says itself.

        Args:
            node: the statement
            assigned: the locals that surely have values

        Raises:
            NotImplementedError: for a label or data among portable code
            ValueError: when it breaks a rule
        """
        match node:
            case ASTAssignment():
                self._assignment(node, assigned)
            case ASTReturn():
                self._return(node)
            case ASTIf() | ASTWhile():
                self._condition(node.condition)
            case ASTFunctionCall():
                self._call_statement(node)
            case ASTInstruction():
                self._instruction(node)
            case ASTLabel() | ASTGoto():
                # They are checked as a whole, before any statement is.
                pass
            case ASTData():
                raise NotImplementedError(
                    "Data among portable statements is not built: put it " +
                    "in a body that is all asm, and call that"
                )
            case _:
                raise ValueError(f"{type(node).__name__} is not a statement")

    def _assignment(self, node:ASTAssignment, assigned:set[str]) -> None:
        """
        Check an assignment.

        Args:
            node: the assignment
            assigned: the locals that surely have values

        Raises:
            ValueError: when it breaks a rule
        """
        name:str = node.target.name
        type_:str = ""

        if (name in self._checked.locals):
            type_ = self._checked.locals[name]

            if ((node.type is None) and (name not in assigned)):
                raise ValueError(
                    f"{name} states its type where it is first assigned " +
                    f"on every way to here: {name}:{type_} = ..."
                )
        else:
            variable:values.Variable = self._variable(node.target)
            self._check_writable(variable)
            type_ = self._scope.type_of_variable(variable)

        self._checked.types[node] = type_
        self._value(node.value, type_)

    def _check_writable(self, variable:values.Variable) -> None:
        """
        Refuse to write what a guard does not surely allow.

        Args:
            variable: the variable

        Raises:
            NotImplementedError: for a guard that looks at memory
            ValueError: when a guard says it is never written
        """
        for guard in variable["guards"]:
            allowed:bool|None = condition.holds(guard, condition.unknown)

            if (allowed is None):
                raise NotImplementedError(
                    f"{variable['name']}'s guard looks at memory, and " +
                    "code that checks a guard before it writes is not built"
                )

            if (not allowed):
                raise ValueError(
                    f"{variable['name']}'s guard says it is never written"
                )

    def _return(self, node:ASTReturn) -> None:
        """
        Check a return.

        Args:
            node: the return

        Raises:
            ValueError: when it does not agree with the signature
        """
        result:str|None = self._checked.result

        if ((node.value is None) and (result is not None)):
            raise ValueError(f"It has to give back a {result}")

        if (node.value is not None):
            if (result is None):
                raise ValueError(
                    f"{self._function.name} gives nothing back: write " +
                    "-> and the type after its brackets, or returns in " +
                    "its entry"
                )

            self._value(node.value, result)

    def _instruction(self, node:ASTInstruction) -> None:
        """
        Check the names an instruction among portable code uses.

        Args:
            node: the instruction

        Raises:
            NotImplementedError: when it uses a label
            ValueError: when it uses a local by name
        """
        waiting:list[ASTNode] = list(node.operands)

        while (len(waiting) > 0):
            operand:ASTNode = waiting.pop()

            if (isinstance(operand, ASTOperand)):
                waiting.extend(operand.values)
            elif (isinstance(operand, ASTLabelReference)):
                raise NotImplementedError(
                    "asm among portable statements cannot use labels"
                )
            elif (isinstance(operand, ASTReference)):
                # It would bind to whatever else has the name.
                if (operand.name in self._checked.locals):
                    raise ValueError(
                        f"asm cannot use the local {operand.name} by name"
                    )
            else:
                # Numbers and registers name nothing.
                pass

    def _call_statement(self, node:ASTFunctionCall) -> None:
        """
        Check a call that stands by itself.

        Args:
            node: the call

        Raises:
            ValueError: when it would do nothing
        """
        callee:Callee = self._callee(node)

        if (callee["kind"] in (
            Kind.CONVERT,
            Kind.ADDRESS_OF,
            Kind.LOCAL_ADDRESS,
        )):
            raise ValueError(f"{node.name}(...) by itself does nothing")

        # A result that nobody wants is dropped.
        self._arguments(node, callee)

        if (callee["type"] is not None):
            self._checked.types[node] = callee["type"]

    def _condition(self, node:ASTNode) -> None:
        """
        Check a condition.

        Args:
            node: the condition

        Raises:
            ValueError: when it is a value, or breaks a rule
        """
        operator:Operator|None = None

        if (isinstance(node, (ASTBinaryOperation, ASTUnaryOperation))):
            operator = node.operator

        if (operator == Operator.NOT):
            self._condition(node.operand)
        elif (operator in (Operator.AND, Operator.OR)):
            self._condition(node.left)
            self._condition(node.right)
        elif (operator in COMPARISONS):
            type_:str|None = self._natural(node.left)

            if (type_ is None):
                type_ = self._natural(node.right)

            if (type_ is None):
                raise ValueError(
                    "Two bare numbers have no type to compare as: convert " +
                    "one, as in U32(1)"
                )

            self._value(node.left, type_)
            self._value(node.right, type_)
        else:
            raise ValueError(
                "A condition is a comparison, or and, or, not of them: " +
                "write != 0 for a value that is not zero"
            )

    def _value(self, node:ASTNode, wanted:str) -> None:
        """
        Check a value that has to be of a type.

        Args:
            node: the expression
            wanted: the type

        Raises:
            ValueError: when it is not, or breaks a rule
        """
        found:str|None = self._natural(node)

        if ((found is not None) and (found != wanted)):
            raise ValueError(
                f"{found} where {wanted} is wanted: nothing converts by " +
                f"itself, so write {wanted}(...)"
            )

        match node:
            case ASTNumber():
                if (not integers.fits(node.value, wanted)):
                    raise ValueError(
                        f"{node.value:#x} does not fit in {wanted}"
                    )
            case ASTReference():
                # A bare name says its own type, which was compared.
                pass
            case ASTUnaryOperation():
                self._check_not_condition(node.operator)
                self._value(node.operand, wanted)
            case ASTBinaryOperation():
                self._check_not_condition(node.operator)
                self._value(node.left, wanted)

                if (node.operator in SHIFTS):
                    self._count(node.right, wanted)
                else:
                    self._value(node.right, wanted)
            case ASTFunctionCall():
                self._arguments(node, self._callee(node))
            case _:
                raise ValueError(f"{type(node).__name__} is not a value")

        # A tree built by hand can have one node in two places.
        if (self._checked.types.setdefault(node, wanted) != wanted):
            raise ValueError("One node cannot be values of two types")

    def _check_shape(
        self,
        argument:ASTNode,
        wanted:tuple[str, tuple[int|None, ...]]|None,
    ) -> None:
        """
        Check that an array is passed where one is taken, and no other.

        Args:
            argument: what is passed
            wanted: the element and lengths that the callee takes, or None
                    where it takes no array

        Raises:
            ValueError: when an array is passed where none is taken, none
                        where one is, or one of another element or lengths
        """
        given:tuple[str, tuple[int|None, ...]]|None = (
            argument.annotations.get(ARRAY_SHAPE)
        )

        if (wanted is None):
            if (given is not None):
                raise ValueError(
                    f"An array of {given[0]} is passed where an array is " +
                    "not taken"
                )
        elif (given is None):
            raise ValueError(
                f"{wanted[0]}{list(wanted[1])} is taken: pass an array, or " +
                f"{COPY_WORD}(an array)"
            )
        else:
            element, dims = given
            ok:bool = (
                (element == wanted[0]) and
                (len(dims) == len(wanted[1])) and
                all(
                    (want is None) or (want == have)
                    for want, have in zip(wanted[1], dims)
                )
            )

            if (not ok):
                raise ValueError(
                    f"An array of {element}{list(dims)} is passed where " +
                    f"{wanted[0]}{list(wanted[1])} is taken"
                )

    def _check_not_condition(self, operator:Operator) -> None:
        """
        Refuse a condition where a value is wanted.

        Args:
            operator: the operator

        Raises:
            ValueError: when it makes a condition
        """
        if (operator in CONDITION_OPERATORS):
            raise ValueError(
                f"{operator.value} makes a condition, which is no value: " +
                "use if"
            )

    def _count(self, node:ASTNode, shifted:str) -> None:
        """
        Check how far something is shifted.

        Args:
            node: the count
            shifted: the type of what is shifted

        Raises:
            ValueError: when it has a sign, or is a number out of range
        """
        found:str|None = self._natural(node)

        if (isinstance(node, ASTNumber)):
            if ((node.value < 0) or (node.value >= integers.bits(shifted))):
                raise ValueError(
                    f"A {shifted} shifts by 0 to " +
                    f"{integers.bits(shifted) - 1}, not {node.value}"
                )

            self._checked.types[node] = shifted
        elif (found is None):
            raise ValueError("A count of only numbers is written as one")
        elif (integers.is_signed(found)):
            raise ValueError(
                f"A count has no sign, and this is {found}: convert it"
            )
        else:
            self._value(node, found)

    def _natural(self, node:ASTNode) -> str|None:
        """
        Find the type an expression has by itself.

        Args:
            node: the expression

        Returns:
            the type, or None where it is only numbers

        Raises:
            ValueError: when a call in it gives nothing back
        """
        if (node not in self._natural_types):
            self._natural_types[node] = self._found_type(node)

        ret:str|None = self._natural_types[node]

        return ret

    def _found_type(self, node:ASTNode) -> str|None:
        """
        Work out the type an expression has by itself.

        Args:
            node: the expression

        Returns:
            the type, or None where it is only numbers

        Raises:
            ValueError: when a call in it gives nothing back
        """
        ret:str|None = None

        match node:
            case ASTReference():
                if (node.name in self._checked.locals):
                    ret = self._checked.locals[node.name]
                else:
                    ret = self._scope.type_of_variable(self._variable(node))
            case ASTUnaryOperation():
                ret = self._natural(node.operand)
            case ASTBinaryOperation():
                ret = self._natural(node.left)

                if ((ret is None) and (node.operator not in SHIFTS)):
                    ret = self._natural(node.right)
            case ASTFunctionCall():
                callee:Callee = self._callee(node)
                ret = callee["type"]

                if ((callee["kind"] == Kind.STORE) or (ret is None)):
                    raise ValueError(
                        f"{node.name} gives nothing back that is known, " +
                        "so it is no value. A function's result is " +
                        "returns in its entry"
                    )
            case _:
                ret = None

        return ret

    def _variable(self, reference:ASTReference) -> values.Variable:
        """
        Bind a name to one of the map's variables.

        Args:
            reference: the name

        Returns:
            the variable

        Raises:
            LookupError: when it is none
        """
        found:str|None = self._scope.resolve(
            self._function.namespace,
            reference.name,
        )

        if (found is None):
            raise LookupError(
                f"{reference.name!r} is no local and no variable in the " +
                f"map. A local is declared as {reference.name}:U32 = ..."
            )

        if (found not in self._scope.variables):
            raise LookupError(
                f"{found} is not a variable: call it, or use " +
                f"{ADDRESS_OF}({reference.name})"
            )

        ret:values.Variable = self._scope.variables[found]
        self._checked.variables[reference] = ret

        return ret

    def _callee(self, node:ASTFunctionCall) -> Callee:
        """
        Bind a call to what it means.

        Args:
            node: the call

        Returns:
            what it means

        Raises:
            LookupError: when nothing has the name
            ValueError: when what has it cannot be called like that
        """
        if (node not in self._checked.calls):
            self._checked.calls[node] = self._bound_call(node)

        ret:Callee = self._checked.calls[node]

        return ret

    def _bound_call(self, node:ASTFunctionCall) -> Callee:
        """
        Work out what a call means.

        Args:
            node: the call

        Returns:
            what it means

        Raises:
            LookupError: when nothing has the name
            ValueError: when what has it cannot be called like that
        """
        word:str = node.name
        ret:Callee = Callee(
            kind=Kind.CONVERT,
            type=word,
            parameters=[],
            convention=None,
            address=None,
        )
        found:str|None = spelled_before(word)

        if (found is not None):
            raise ValueError(f"{word} is now written {found}")

        if (word in INTEGER_TYPES):
            # What is converted may be of any type, so it states none.
            _check_count(node, 1)
        elif (word == ADDRESS_OF):
            _check_count(node, 1)
            self._check_addressed(node.arguments[0])
            ret["kind"] = Kind.ADDRESS_OF
            ret["type"] = self._pointer
        elif ((word == LOCAL_ADDRESS) and (self._is_written_by_checking(node))):
            ret["kind"] = Kind.LOCAL_ADDRESS
            ret["type"] = self._pointer
        elif (word == LOAD_WORD):
            _check_count(node, 1)
            ret["kind"] = Kind.LOAD
            ret["type"] = node.type
            ret["parameters"] = [self._pointer]
        elif (word == STORE_WORD):
            _check_count(node, 2)
            ret["kind"] = Kind.STORE
            ret["type"] = node.type
            ret["parameters"] = [self._pointer, node.type]
        else:
            ret = self._function_called(node)

        if (ret["kind"] != Kind.CALL):
            self._check_not_mapped(word)

        return ret

    def _is_written_by_checking(self, node:ASTFunctionCall) -> bool:
        """
        Say whether a call of the local address is one that checking wrote,
        which has one argument, a local array's name.

        Args:
            node: the call

        Returns:
            whether it is
        """
        ret:bool = (
            (len(node.arguments) == 1) and
            (isinstance(node.arguments[0], ASTReference)) and
            (node.arguments[0].name in self._arrays)
        )

        return ret

    def _check_not_mapped(self, word:str) -> None:
        """
        Refuse one of the level's own words that is a name in the map too.

        Args:
            word: the word that was called

        Raises:
            ValueError: when the map has it, as the call could mean either
        """
        found:str|None = self._scope.resolve(self._function.namespace, word)

        if (found is not None):
            raise ValueError(
                f"{word} is one of the portable level's own words and " +
                f"is {found} in the map: give that another symbol"
            )

    def _check_addressed(self, node:ASTNode) -> None:
        """
        Refuse what has no address to take.

        Args:
            node: what was in address_of's brackets

        Raises:
            LookupError: when nothing has the name
            ValueError: when it is no name, or is a local
        """
        if (not isinstance(node, ASTReference)):
            raise ValueError(f"{ADDRESS_OF} takes a name and nothing else")

        if (node.name in self._checked.locals):
            raise ValueError(
                f"{node.name} is a local, and may be only in a register"
            )

        if (self._scope.resolve(self._function.namespace, node.name) is None):
            raise LookupError(f"{node.name!r} is not bound to an address")

    def _function_called(self, node:ASTFunctionCall) -> Callee:
        """
        Bind a call to a function.

        Args:
            node: the call

        Returns:
            what it means

        Raises:
            LookupError: when nothing has the name
            ValueError: when it is no function, or is given what it is not
                        known to take
        """
        if (node.name in self._checked.locals):
            raise ValueError(f"{node.name} is a local, and cannot be called")

        found:str|None = self._scope.resolve(
            self._function.namespace,
            node.name,
        )

        if (found is None):
            raise LookupError(f"{node.name!r} is not bound to an address")

        if (found in self._scope.variables):
            raise ValueError(f"{found} is a variable, and cannot be called")

        declared:Declared|None = self._scope.functions.get(found)
        signature:Signature = self._scope.signature_of_callee(declared)
        parameters:list[str]|None = signature["parameters"]
        convention:str|None = None

        if (parameters is None):
            if (len(node.arguments) > 0):
                raise ValueError(
                    f"What {found} takes is not known, so it cannot be " +
                    "given anything: list args in its entry"
                )

            parameters = []

        if (len(node.arguments) != len(parameters)):
            raise ValueError(
                f"{found} takes {len(parameters)} and is given " +
                f"{len(node.arguments)}"
            )

        if (declared is not None):
            convention = declared["convention"]

        shapes:list[tuple[str, tuple[int|None, ...]]|None] = [
            _shape_of(type_, node.name) for type_ in parameters
        ]
        self._wanted[node] = shapes
        parameters = [
            self._pointer if (shape is not None) else type_
            for shape, type_ in zip(shapes, parameters)
        ]

        ret:Callee = Callee(
            kind=Kind.CALL,
            type=signature["result"],
            parameters=parameters,
            convention=convention,
            address=self._scope.symbols[found],
        )

        return ret

    def _arguments(self, node:ASTFunctionCall, callee:Callee) -> None:
        """
        Check what a call is given.

        Args:
            node: the call
            callee: what it means

        Raises:
            ValueError: when one is not the type wanted
        """
        if (callee["kind"] == Kind.CONVERT):
            converted:ASTNode = node.arguments[0]
            found:str|None = self._natural(converted)

            # Only numbers are of the type they are converted to.
            if (found is None):
                found = callee["type"]

            self._value(converted, found)
        else:
            # An address_of states no parameters, as its name is not read.
            shapes:list[tuple[str, tuple[int|None, ...]]|None] = (
                self._wanted.get(node, [])
            )

            for place, wanted in enumerate(callee["parameters"]):
                shape:tuple[str, tuple[int|None, ...]]|None = None

                if (place < len(shapes)):
                    shape = shapes[place]

                self._check_shape(node.arguments[place], shape)
                self._value(node.arguments[place], wanted)

def _check_count(node:ASTFunctionCall, count:int) -> None:
    """
    Refuse the wrong number of arguments.

    Args:
        node: the call
        count: how many it takes

    Raises:
        ValueError: when it is given another number
    """
    if (len(node.arguments) != count):
        raise ValueError(
            f"{node.name} takes {count} and is given {len(node.arguments)}"
        )

NO_ARRAY_WORDS:frozenset[str] = (OWN_WORDS - {COPY_WORD}) | {LOCAL_ADDRESS}
"""
The words that are the level's own calls, none of which is given an array.
"""

def _shape_of(
    type_:str|None,
    name:str,
) -> tuple[str, tuple[int|None, ...]]|None:
    """
    Take the element and lengths of an array that is passed.

    Args:
        type_: the parameter's type, or None
        name: whose it is, for an error

    Returns:
        the element and each length (the first may be left out), or None
        where it is no array

    Raises:
        NotImplementedError: when the elements are not integers
        ValueError: when a length but the first is left out
    """
    ret:tuple[str, tuple[int|None, ...]]|None = None
    parts:tuple[str, tuple[int|None, ...]]|None = None

    if (type_ is not None):
        parts = array_parts(type_)

    if (parts is not None):
        if (parts[0] not in INTEGER_TYPES):
            raise NotImplementedError(
                f"{name} is {type_}: only an array of integers can be " +
                "passed for now"
            )

        ret = parts

    return ret

def _is_local_array(node:ASTNode) -> bool:
    """
    Say whether a statement declares a local array.

    Args:
        node: the statement

    Returns:
        whether it does
    """
    ret:bool = (
        (isinstance(node, ASTAssignment)) and
        (node.type is not None) and
        (array_parts(node.type) is not None) and
        (isinstance(node.target, ASTReference))
    )

    return ret

def _flattened(
    name:str,
    value:ASTList,
    dims:tuple[int, ...],
) -> list[ASTNode]:
    """
    Take the elements of a list in the order they are in memory.

    Args:
        name: the array, for an error
        value: the list
        dims: each length

    Returns:
        the elements

    Raises:
        ValueError: when a list is not as long as its length, or is not
                    as deep
    """
    ret:list[ASTNode] = []

    if (len(value.elements) != dims[0]):
        raise ValueError(
            f"{name}: a list of {len(value.elements)} is given for a " +
            f"length of {dims[0]}: there is no padding and no zero fill"
        )

    for element in value.elements:
        if (len(dims) > 1):
            if (not isinstance(element, ASTList)):
                raise ValueError(f"{name}: a list is needed for each row")

            ret.extend(_flattened(name, element, dims[1:]))
        else:
            if (isinstance(element, ASTList)):
                raise ValueError(f"{name}: a list is deeper than its type")

            ret.append(element)

    return ret

def _parts_of(node:ASTNode) -> list[ASTNode]:
    """
    List every part of what a statement says itself, its target too.

    Args:
        node: the statement

    Returns:
        the parts
    """
    ret:list[ASTNode] = []

    if (isinstance(node, ASTAssignment)):
        ret.extend(expression_nodes(node.target))

    for expression in expressions_of(node):
        ret.extend(expression_nodes(expression))

    return ret

def _is_repeatable(node:ASTNode) -> bool:
    """
    Say whether working a part of an expression out again changes nothing.

    Args:
        node: the part

    Returns:
        whether it does not
    """
    ret:bool = True

    if (isinstance(node, ASTFunctionCall)):
        ret = (node.name in INTEGER_TYPES)
    elif (isinstance(node, ASTSubscript)):
        ret = False

    return ret

def _joined(
    first:set[str]|None,
    second:set[str]|None,
) -> set[str]|None:
    """
    Join what is sure at the end of two ways.

    Args:
        first: one way's, or None if it has no end
        second: the other's

    Returns:
        what is sure after both, or None if neither has an end
    """
    ret:set[str]|None = None

    if (first is None):
        ret = second
    elif (second is None):
        ret = first
    else:
        ret = (first & second)

    return ret
