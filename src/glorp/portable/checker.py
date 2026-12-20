"""
The check of a portable body: types, names, and the ways through it.

It knows no processor. What it finds is kept beside the tree, which it
leaves as it was, so that each back end lowers without asking again. See
docs/reference/language/portable.md.
"""

import copy
import math
from enum import Enum
from typing import NotRequired, TypedDict

from glorp import (
    condition,
    names,
    primitives,
    values,
)
from glorp.address import Address
from glorp.lexparse.ast import (
    ARRAY_PLACE,
    PLACE_STRUCT,
    POINTER_WORD,
    STAR_WORD,
    UNTRACEABLE,
    is_struct_type,
    ARRAY_ROW,
    ARRAY_WHOLE,
    PASSED_AS,
    REFERENCE_MARK,
    REFERENCE_WORD,
    ASTAssignment,
    ASTBinaryOperation,
    ASTData,
    ASTDecimal,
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
    ASTText,
    ASTUnaryOperation,
    ASTWhile,
    COMPARISONS,
    INTEGER_TYPES,
    LINE,
    LOAD_WORD,
    Operator,
    PULL_WORD,
    PUSH_WORD,
    STORE_WORD,
    blocks_of,
    check_index,
    expression_nodes,
    array_parts,
    expressions_of,
    reference_to,
    spelled_before,
    statements_in,
    CLASS_STORE,
    CLASS_VALUE,
)
from glorp.portable import (
    folding,
    integers,
)
from glorp.portable.pointers import (
    POINTER_MADE,
    PointerMixin,
)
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
    (
        ADDRESS_OF, LOAD_WORD, STORE_WORD, REFERENCE_WORD, POINTER_WORD,
        PUSH_WORD, PULL_WORD,
    ) + INTEGER_TYPES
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
    PUSH = "a push on the stack"
    PULL = "a pull off the stack"


class Callee(TypedDict):
    """
    What one call means.

    Keys:
        kind: which kind it is
        type: the type given back, converted to, loaded or stored
        parameters: the types of what it is given
        convention: the callee's convention, or None for the usual one
        registers: the register each argument goes in, or None
        answer: the register the result comes back in, or None
        references: which arguments are passed as addresses
        address: where the callee is, or None where it is no call
    """

    kind:Kind
    type:str|None
    parameters:list[str]
    convention:str|None
    address:Address|None
    registers:NotRequired[list[str|None]|None]
    answer:NotRequired[str|None]
    references:NotRequired[list[bool]]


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
        self.methods:dict[ASTNode, str] = {}
        """
        The method each operator calls, as `Class.method`, by the operator's
        node: the class that supplies it, which may be the operand's parent.
        """
        self.falls_through:bool = True
        # Where its entry says what it is given and gives are.
        self.registers:list[str|None]|None = None
        self.answer:str|None = None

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

    def place(self, node:ASTNode) -> str:
        """
        Say where a statement is, for an error.

        Args:
            node: the statement

        Returns:
            the body's name, and the line where that is known
        """
        ret:str = f"{self.name}: "

        if (LINE in node.annotations):
            ret = f"{self.name}, line {node.annotations[LINE]}: "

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


class Checker(PointerMixin):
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
        self._ref_scalars:dict[str, str] = {}
        self._struct_refs:dict[str, str] = {}
        self._pointees:dict[str, str] = {}
        self._declared_types:dict[str, str] = {}
        self._result_pointee:str|None = None
        self._boxed:dict[str, str] = {}
        self._wanted:dict[ASTNode, list[Passing|None]] = {}
        self._hoisted:list[ASTNode] = []
        self._copies:int = 0
        self._owned:set[str] = set()
        self._current:ASTNode = function
        self._function:ASTFunctionDef = function
        function = self._typed_pointers(function)
        signature:Signature = scope.signature_of_body(function, declared)
        self._parameter_types:dict[str, str] = {}

        for place, parameter in enumerate(function.parameters):
            written:str = signature["parameters"][place]
            passing:Passing|None = _passing_of(written, parameter.name)
            self._parameter_types[parameter.name] = written

            if (passing is not None):
                if (passing[1][0] == "array"):
                    self._references[parameter.name] = passing[1][1:]

                    if (passing[0] == "value"):
                        self._owned.add(parameter.name)
                elif (passing[1][0] == "struct"):
                    self._struct_refs[parameter.name] = passing[1][1]
                else:
                    self._ref_scalars[parameter.name] = passing[1][1]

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

        if (declared is not None):
            self._checked.registers = declared.get("registers")
            self._checked.answer = declared.get("answer")

        # What is passed in as an address is the body's to reach through.
        for place, (name, _) in enumerate(self._checked.parameters):
            if (
                (name in self._references) or
                (name in self._ref_scalars) or
                (name in self._struct_refs)
            ):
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

        folding.fold(self._checked)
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
        found:bool = (
            (len(self._pointees) > 0) or
            (self._touches_pointers(function)) or
            (len(self._references) > 0) or
            (len(self._ref_scalars) > 0) or
            any(
                (_is_local_array(node)) or
                (_is_array_literal(node)) or
                any(
                    (ARRAY_PLACE in part.annotations) or
                    (ARRAY_WHOLE in part.annotations) or
                    (
                        (isinstance(part, ASTFunctionCall)) and
                        (part.name in (
                            REFERENCE_WORD,
                            STAR_WORD,
                            POINTER_WORD,
                        ))
                    )
                    for part in _parts_of(node)
                )
                for node in statements_in(function.body)
            )
        )

        if (found):
            ret = copy.deepcopy(function)
            self._infer_arrays(ret.body)
            self._find_local_arrays(ret.body)
            self._function = ret
            self._stars_made(ret.body)
            self._box_taken(ret)
            self._check_pointers(ret.body)
            self._refuse_whole_arrays(ret.body)
            self._load_in_block(ret.body)

        return ret

    def _infer_arrays(self, body:list[ASTNode]) -> None:
        """
        Give a type to each local array that is written as a bare list, from
        the first use that says what its elements are: given to a function
        that takes an array, or read into a variable that is declared.

        Args:
            body: the body, changed where it stands

        Raises:
            ValueError: when no use says
        """
        nodes:list[ASTNode] = list(statements_in(body))
        known:set[str] = set(self._parameter_types)

        for place, node in enumerate(nodes):
            if (not isinstance(node, ASTAssignment)):
                continue

            if (
                (_is_array_literal(node)) and
                (ARRAY_WHOLE not in node.target.annotations) and
                (node.target.name not in known)
            ):
                element:str|None = self._element_by_use(
                    node.target.name,
                    nodes[place + 1:],
                )

                if (element is None):
                    raise ValueError(
                        f"the type of {node.target.name} could not be " +
                        "inferred, please declare it"
                    )

                lengths:str = "".join(
                    f"[{count}]" for count in _list_shape(node.value)
                )
                node.type = f"{element}{lengths}"

            if (isinstance(node.target, ASTReference)):
                known.add(node.target.name)

    def _element_by_use(
        self,
        name:str,
        later:list[ASTNode],
    ) -> str|None:
        """
        Find what an array's elements are from the first thing done with it.

        Args:
            name: the array
            later: the statements after where it is first written

        Returns:
            the element's type, or None when nothing says
        """
        ret:str|None = None

        for node in later:
            if (ret is not None):
                break

            if (
                (isinstance(node, ASTAssignment)) and
                (node.type is not None) and
                (array_parts(node.type) is None) and
                (isinstance(node.value, ASTSubscript)) and
                (self._root_of_any(node.value) == name)
            ):
                ret = node.type

            for part in _parts_of(node):
                if (
                    (ret is None) and
                    (isinstance(part, ASTFunctionCall)) and
                    (part.name not in OWN_WORDS)
                ):
                    ret = self._element_taken(part, name)

        return ret

    def _element_taken(
        self,
        call:ASTFunctionCall,
        name:str,
    ) -> str|None:
        """
        Find what elements a call takes an array as, if it is given one.

        Args:
            call: the call
            name: the array

        Returns:
            the element's type, or None when it is not given the array or
            the callee is not known to take one
        """
        ret:str|None = None

        for number, argument in enumerate(call.arguments):
            inner:ASTNode = argument

            if (
                (isinstance(argument, ASTFunctionCall)) and
                (argument.name == REFERENCE_WORD)
            ):
                inner = argument.arguments[0]

            if (self._root_of_any(inner) == name):
                found:str|None = self._scope.resolve(
                    self._function.namespace,
                    call.name,
                )

                if (found is None):
                    continue

                signature:Signature|None = None

                if (found in self._scope.functions):
                    signature = self._scope.signature_of_callee(
                        self._scope.functions.get(found),
                    )
                types:list[str]|None = (
                    None if (signature is None) else signature["parameters"]
                )

                if ((types is None) or (number >= len(types))):
                    continue

                try:
                    taken:Passing|None = _passing_of(types[number], call.name)
                except (ValueError, NotImplementedError):
                    continue

                if ((taken is not None) and (taken[1][0] == "array")):
                    ret = taken[1][1]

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
            if (CLASS_VALUE in node.annotations):
                self._struct_refs[node.target.name] = (
                    node.annotations[CLASS_VALUE]
                )

            if (not _is_local_array(node)):
                continue

            parts:tuple[str, tuple[int|None, ...]] = array_parts(node.type)
            element, counts = parts
            element = integers.integer_holding(element)
            name:str = node.target.name

            if (element not in INTEGER_TYPES):
                raise NotImplementedError(
                    f"{name} is {node.type}: only an array of integers, " +
                    "bools, chars and fixed point numbers can be a local " +
                    "for now"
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


    def _box_taken(self, function:ASTFunctionDef) -> None:
        """
        Put every local scalar whose reference is given away in memory, as
        an array of one: a register has no address. A parameter that is
        one is taken in under another name, and stored.

        Args:
            function: the body, changed where it stands
        """
        declared:dict[str, str] = {}

        for node in statements_in(function.body):
            if (
                (isinstance(node, ASTAssignment)) and
                (node.type is not None) and
                (array_parts(node.type) is None) and
                (isinstance(node.target, ASTReference))
            ):
                declared[node.target.name] = node.type

        for name, type_ in self._parameter_types.items():
            if (_passing_of(type_, name) is None):
                declared.setdefault(name, type_)

        taken:list[str] = []

        for node in statements_in(function.body):
            for part in _parts_of(node):
                if (
                    (isinstance(part, ASTFunctionCall)) and
                    (part.name == REFERENCE_WORD) and
                    (isinstance(part.arguments[0], ASTReference)) and
                    (part.arguments[0].name in declared) and
                    (part.arguments[0].name not in self._arrays) and
                    # A class is in memory already.
                    (part.arguments[0].name not in self._struct_refs) and
                    (part.arguments[0].name not in taken)
                ):
                    taken.append(part.arguments[0].name)

        for name in taken:
            self._boxed[name] = declared[name]
            self._arrays[name] = (declared[name], (1,))

        for parameter in function.parameters:
            if (parameter.name in self._boxed):
                incoming:str = f"{parameter.name}_in"
                function.body.insert(0, ASTAssignment(
                    ASTReference(parameter.name),
                    ASTReference(incoming),
                ))
                parameter.name = incoming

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
                (isinstance(node.target, ASTReference)) and
                (self._is_whole_array(node.target))
            ):
                kept.add(id(node.target))

            for part in parts:
                base:ASTNode = part

                while (isinstance(base, (ASTSubscript, ASTMember))):
                    base = base.base
                    kept.add(id(base))

                if (
                    (isinstance(part, ASTFunctionCall)) and
                    (
                        (part.name not in NO_ARRAY_WORDS) or
                        (CLASS_STORE in part.annotations)
                    )
                ):
                    for argument in part.arguments:
                        kept.add(id(argument))

            for part in parts:
                is_whole:bool = (
                    (isinstance(part, ASTReference)) and
                    (part.name not in self._boxed) and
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
                        f"{part.name}[0], or pass it to a function"
                    )

                if (
                    (isinstance(part, ASTSubscript)) and
                    (self._is_row(part)) and
                    (id(part) not in kept)
                ):
                    raise ValueError(
                        f"{self._root_of(part).name} has more lengths than " +
                        "indexes here, so this is a row, no value: write an " +
                        "index for each length, or pass the row to a function"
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
            self._current = node

            match node:
                case ASTAssignment() if (
                    (isinstance(node.target, ASTFunctionCall)) and
                    (node.target.name == STAR_WORD)
                ):
                    made = [self._pointer_stored(node)]
                case ASTAssignment() if (self._is_stored_through(node.target)):
                    made = [self._stored_through(node)]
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
                        "An array passed by value is not allowed in a " +
                        "condition: its copy would be made once, and not as " +
                        "often as the condition is worked out"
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
            (
                (ARRAY_WHOLE in target.annotations) or
                (
                    (target.name in self._arrays) and
                    (target.name not in self._boxed)
                )
            )
        )

        return ret

    def _is_stored_through(self, target:ASTNode) -> bool:
        """
        Say whether an assignment's target is a scalar that is in memory:
        one that is taken by reference, or boxed.

        Args:
            target: the target

        Returns:
            whether it is
        """
        ret:bool = (
            (isinstance(target, ASTReference)) and
            ((target.name in self._boxed) or
             (target.name in self._ref_scalars))
        )

        return ret

    def _stored_through(self, node:ASTAssignment) -> ASTNode:
        """
        Write an assignment to a scalar that is in memory as the store.

        Args:
            node: the assignment

        Returns:
            the store
        """
        name:str = node.target.name
        type_:str = self._boxed.get(name) or self._ref_scalars[name]

        ret:ASTNode = ASTFunctionCall(
            ASTReference(STORE_WORD),
            [self._scalar_address(name), self._elements_loaded(node.value)],
            type_,
        )

        return ret

    def _scalar_address(self, name:str) -> ASTNode:
        """
        Write where a scalar that is in memory is.

        Args:
            name: the scalar

        Returns:
            the expression: a boxed one's stack space, or what a reference
            parameter holds
        """
        ret:ASTNode = ASTReference(name)

        if (name in self._boxed):
            ret = ASTFunctionCall(
                ASTReference(LOCAL_ADDRESS),
                [ASTReference(name)],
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
            (ARRAY_ROW not in node.annotations) and
            (
                (ARRAY_PLACE in node.annotations) or
                (
                    (isinstance(node, ASTSubscript)) and
                    ((self._root_of(node).name in self._arrays) or
                     (self._root_of(node).name in self._references))
                )
            )
        )

        return ret

    def _is_row(self, node:ASTNode) -> bool:
        """
        Say whether a node is a row: an array of arrays, or a longer one,
        with fewer indexes than it has lengths.

        Args:
            node: the node

        Returns:
            whether it is
        """
        ret:bool = False

        if (isinstance(node, (ASTSubscript, ASTMember))):
            if (ARRAY_ROW in node.annotations):
                ret = True
            elif (
                (isinstance(node, ASTSubscript)) and
                (ARRAY_PLACE not in node.annotations)
            ):
                root:ASTNode = self._root_of(node)
                shape:tuple|None = None

                if (isinstance(root, ASTReference)):
                    shape = (
                        self._arrays.get(root.name) or
                        self._references.get(root.name)
                    )

                if ((shape is not None) and (root.name not in self._boxed)):
                    count:int = 0
                    base:ASTNode = node

                    while (isinstance(base, ASTSubscript)):
                        count += 1
                        base = base.base

                    ret = (count < len(shape[1]))

        return ret

    @staticmethod
    def _root_of_any(node:ASTNode) -> str|None:
        """
        Find the name a name or a subscript of one is of.

        Args:
            node: the node

        Returns:
            the name, or None when it is of none
        """
        base:ASTNode = node

        while (isinstance(base, (ASTSubscript, ASTMember))):
            base = base.base

        ret:str|None = None

        if (isinstance(base, ASTReference)):
            ret = base.name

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
        start, (element, dims) = self._whole_array_of(node.target)
        size:int = integers.bits(element) // 8
        ret:list[ASTNode] = []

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
            ret = self._filled(
                name,
                start,
                node.value,
                element,
                math.prod(dims),
            )

        return ret

    def _filled(
        self,
        name:str,
        start:ASTNode,
        value:ASTNode,
        element:str,
        count:int,
    ) -> list[ASTNode]:
        """
        Write a fill of many elements as a loop.

        Args:
            name: the array
            start: where it starts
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
            start,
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
            case ASTSubscript() | ASTMember() | ASTReference() if (
                self._is_element(node)
            ):
                ret = ASTFunctionCall(
                    ASTReference(LOAD_WORD),
                    [self._address_of_element(node)],
                    self._element_type(node),
                )
            case ASTUnaryOperation():
                node.operand = self._elements_loaded(node.operand)
            case ASTBinaryOperation():
                moved:ASTNode|None = self._pointer_moved(node)

                if (moved is not None):
                    ret = moved
                else:
                    node.left = self._elements_loaded(node.left)
                    node.right = self._elements_loaded(node.right)
            case ASTReference() if (node.name in self._boxed):
                ret = ASTFunctionCall(
                    ASTReference(LOAD_WORD),
                    [self._scalar_address(node.name)],
                    self._boxed[node.name],
                )
            case ASTReference() if (node.name in self._ref_scalars):
                ret = ASTFunctionCall(
                    ASTReference(LOAD_WORD),
                    [self._scalar_address(node.name)],
                    self._ref_scalars[node.name],
                )
            case ASTFunctionCall() if (node.name in (STAR_WORD, POINTER_WORD)):
                ret = self._pointer_loaded(node)
            case ASTFunctionCall() if (POINTER_MADE in node.annotations):
                ret = self._referenced(node)
                ret.annotations.pop(PASSED_AS, None)
            case ASTFunctionCall() if (node.name == REFERENCE_WORD):
                raise ValueError(
                    f"{REFERENCE_MARK} is written before a name, in the " +
                    "arguments of a call to a function that takes a reference"
                )
            case ASTFunctionCall():
                node.arguments = [
                    self._argument_loaded(node, argument, place)
                    for place, argument in enumerate(node.arguments)
                ]
            case _:
                pass

        return ret

    def _argument_loaded(
        self,
        call:ASTFunctionCall,
        node:ASTNode,
        place:int,
    ) -> ASTNode:
        """
        Write out an argument: an element or a scalar that is in memory
        as the load it is; `&name` as the address of the variable; a whole
        array that is passed by value as the address of a copy of it.

        Args:
            call: the call it is given to
            node: the argument
            place: which of the call's arguments it is

        Returns:
            it as it is to be lowered
        """
        ret:ASTNode = node

        if (call.name in NO_ARRAY_WORDS):
            ret = self._elements_loaded(node)
        elif (
            (isinstance(node, ASTFunctionCall)) and
            (node.name == REFERENCE_WORD) and
            (POINTER_MADE not in node.annotations)
        ):
            ret = self._referenced(node)
        elif (
            (isinstance(node, (ASTReference, ASTSubscript))) and
            (self._whole_array_of(node) is not None)
        ):
            ret = self._copied(node, call, place)
        else:
            ret = self._elements_loaded(node)

        return ret

    def _whole_array_of(
        self,
        node:ASTNode,
    ) -> tuple[ASTNode, tuple[str, tuple[int|None, ...]]]|None:
        """
        Find where a whole array is, and its shape, if the name is one, or
        where a row of an array of arrays is.

        Args:
            node: the name, or a row

        Returns:
            an expression for its address and its element and lengths, or
            None when it is no array

        Raises:
            ValueError: when a row's index is not worked out the same each
                        time it is
        """
        ret:tuple[ASTNode, tuple[str, tuple[int|None, ...]]]|None = None

        if (isinstance(node, (ASTSubscript, ASTMember))):
            if (self._is_row(node)):
                ret = self._row_of(node)
        elif ((node.name in self._arrays) and (node.name not in self._boxed)):
            ret = (self._array_start(node.name), self._arrays[node.name])
        elif (node.name in self._references):
            ret = (ASTReference(node.name), self._references[node.name])
        elif (ARRAY_WHOLE in node.annotations):
            start, element, dims = node.annotations[ARRAY_WHOLE]
            ret = (
                self._offset(
                    ASTFunctionCall(
                        ASTReference(ADDRESS_OF),
                        [ASTReference(start.name)],
                    ),
                    start.addend,
                ),
                (element, dims),
            )

        return ret

    def _row_of(
        self,
        node:ASTSubscript,
    ) -> tuple[ASTNode, tuple[str, tuple[int|None, ...]]]:
        """
        Find where a row is, and its shape.

        Args:
            node: the row

        Returns:
            an expression for its address and its element and the lengths
            that are left

        Raises:
            ValueError: when an index is not worked out the same each time
        """
        base:ASTNode = node
        count:int = 0

        while (isinstance(base, (ASTSubscript, ASTMember))):
            count += 1

            if (
                (isinstance(base, ASTSubscript)) and
                (not isinstance(base.index, ASTNumber)) and
                (not all(
                    _is_repeatable(part)
                    for part in expression_nodes(base.index)
                ))
            ):
                raise ValueError(
                    "A row's index is worked out more than once, as the " +
                    "row is copied by element: write it in a local first"
                )

            base = base.base

        if (ARRAY_PLACE in node.annotations):
            element:str = node.annotations[ARRAY_PLACE][1]
            dims:tuple[int|None, ...] = node.annotations[ARRAY_ROW]
        else:
            name:str = self._root_of(node).name
            shape:tuple = self._arrays.get(name) or self._references[name]
            element = shape[0]
            dims = tuple(shape[1][count:])

        ret:tuple[ASTNode, tuple[str, tuple[int|None, ...]]] = (
            self._address_of_element(node, True),
            (element, dims),
        )

        return ret

    def _referenced(self, node:ASTFunctionCall) -> ASTNode:
        """
        Write `&name` as the address of the variable it names.

        Args:
            node: the call that stands for it

        Returns:
            the address, marked as a reference to an array or a scalar

        Raises:
            ValueError: when it is not a name, or a name that is no variable
        """
        target:ASTNode = node.arguments[0]
        ret:ASTNode|None = None
        info:tuple|None = None

        if (
            (isinstance(target, ASTFunctionCall)) and
            (target.name == STAR_WORD) and
            (self._pointee_of(target.arguments[0]) is not None)
        ):
            # What a pointer points at, given on by reference.
            pointee:str = self._pointee_of(target.arguments[0])
            ret = self._elements_loaded(target.arguments[0])
            info = (
                ("struct", pointee) if (pointee in self._struct_refs.values())
                else ("scalar", pointee)
            )
            ret.annotations[PASSED_AS] = ("reference", info)

            return ret

        if (not isinstance(target, (ASTReference, ASTSubscript, ASTMember))):
            raise ValueError(
                f"{REFERENCE_MARK} is written before a variable's name or " +
                "an element of an array, and nothing else"
            )

        whole:tuple[ASTNode, tuple[str, tuple[int|None, ...]]]|None = (
            self._whole_array_of(target)
        )

        if (PLACE_STRUCT in target.annotations):
            ret = self._address_of_element(target)
            info = ("struct", target.annotations[PLACE_STRUCT])
        elif (whole is not None):
            ret = whole[0]
            info = ("array", *whole[1])
        elif (
            (isinstance(target, (ASTSubscript, ASTMember))) or
            (ARRAY_PLACE in target.annotations)
        ):
            if (not self._is_element(target)):
                raise ValueError(
                    f"{REFERENCE_MARK} is written before an element of an " +
                    "array, or before a row of one, and nothing else"
                )

            ret = self._address_of_element(target)
            info = ("scalar", self._element_type(target))
        elif (target.name in self._boxed):
            ret = self._scalar_address(target.name)
            info = ("scalar", self._boxed[target.name])
        elif (target.name in self._ref_scalars):
            ret = ASTReference(target.name)
            info = ("scalar", self._ref_scalars[target.name])
        else:
            found:str|None = self._scope.resolve(
                self._function.namespace,
                target.name,
            )

            if ((found is None) or (found not in self._scope.variables)):
                raise ValueError(
                    f"{target.name} cannot be passed as a reference: only a " +
                    "variable can (a number or a calculation is a value)"
                )

            ret = ASTFunctionCall(ASTReference(ADDRESS_OF), [target])
            info = ("scalar", self._scope.type_of_variable(
                self._scope.variables[found]
            ))

        ret.annotations[PASSED_AS] = ("reference", info)

        return ret

    def _copied(
        self,
        node:ASTNode,
        call:ASTFunctionCall,
        place:int,
    ) -> ASTNode:
        """
        Make a value of an array that is passed by value: a new local array,
        copied into before the statement, and its address. Where nobody could
        tell, the array's own address is given and nothing is copied.

        Args:
            node: the array's name
            call: the call it is given to
            place: which of its arguments it is

        Returns:
            the address, marked as a value

        Raises:
            ValueError: when its length is not known here
        """
        source, (element, dims) = self._whole_array_of(node)

        if (any(count is None for count in dims)):
            raise ValueError(
                f"{self._root_of_any(node)} has no length known here, so a " +
                "copy of it does not know how much to make: pass &" +
                self._root_of_any(node)
            )

        # Whether it is allowed cannot depend on whether it is skipped.
        if (isinstance(self._current, (ASTIf, ASTWhile))):
            raise ValueError(
                "An array passed by value is not allowed in a condition: " +
                "its copy would be made once, and not as often as the " +
                "condition is worked out"
            )

        if (self._can_share(self._root_of_any(node), call, place)):
            source.annotations[PASSED_AS] = (
                "value",
                ("array", element, dims),
            )

            return source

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
        ret.annotations[PASSED_AS] = ("value", ("array", element, dims))

        return ret

    def _can_share(
        self,
        name:str,
        call:ASTFunctionCall,
        place:int,
    ) -> bool:
        """
        Say whether an array given by value can be given as it is, because
        nobody could tell it from a copy. Only an array that is the body's
        own can be: a local, or one that was given by value, which nothing
        else holds an address of. That is so when also:

        - the callee never writes it, nor gives it by reference to what does
          (a callee whose body is not known is taken to);
        - no `&name` of it is anywhere in the same statement, as that could
          change it between the copy and the call.

        An array in the map, or given by reference, may be changed by what
        else runs (an interrupt, a function that is called), so it is always
        copied.

        Args:
            name: the array
            call: the call it is given to
            place: which of its arguments it is

        Returns:
            whether it need not be copied
        """
        is_own:bool = (
            ((name in self._arrays) and (name not in self._boxed)) or
            (name in self._owned)
        )
        ret:bool = is_own

        if (ret):
            for part in _parts_of(self._current):
                if (
                    (isinstance(part, ASTFunctionCall)) and
                    (part.name == REFERENCE_WORD) and
                    (self._root_of_any(part.arguments[0]) == name)
                ):
                    ret = False

        if (ret):
            found:str|None = self._scope.resolve(
                self._function.namespace,
                call.name,
            )
            declared:Declared|None = self._scope.functions.get(found)
            body:ASTFunctionDef|None = None

            if (declared is not None):
                body = declared["body"]

            ret = (
                (body is not None) and
                (place < len(body.parameters)) and
                (not self._writes(body, body.parameters[place].name, set()))
            )

        return ret

    def _writes(
        self,
        body:ASTFunctionDef,
        name:str,
        seen:set[tuple[int, str]],
    ) -> bool:
        """
        Say whether a body may write an array it was given by value: an
        element or the whole is assigned, it is given by reference to what
        may, or there is asm, which could do anything.

        Args:
            body: the body
            name: the parameter
            seen: the bodies and parameters already looked at (one that comes
                  round again adds nothing)

        Returns:
            whether it may
        """
        ret:bool = False
        key:tuple[int, str] = (id(body), name)

        if (key not in seen):
            seen.add(key)

            for node in statements_in(body.body):
                if (isinstance(node, (ASTInstruction, ASTData))):
                    ret = True
                elif (
                    (isinstance(node, ASTAssignment)) and
                    (isinstance(
                        node.target,
                        (ASTReference, ASTSubscript, ASTMember),
                    )) and
                    (node.target.name == name)
                ):
                    ret = True

                for part in _parts_of(node):
                    if (isinstance(part, ASTFunctionCall)):
                        ret = ret or self._writes_by_call(
                            body,
                            part,
                            name,
                            seen,
                        )

        return ret

    def _writes_by_call(
        self,
        body:ASTFunctionDef,
        call:ASTFunctionCall,
        name:str,
        seen:set[tuple[int, str]],
    ) -> bool:
        """
        Say whether a call gives an array by reference to what may write it.

        Args:
            body: the body the call is in
            call: the call
            name: the array
            seen: what is already looked at

        Returns:
            whether it does
        """
        ret:bool = False
        found:str|None = self._scope.resolve(body.namespace, call.name)

        for number, argument in enumerate(call.arguments):
            if (
                (isinstance(argument, ASTFunctionCall)) and
                (argument.name == REFERENCE_WORD) and
                (self._root_of_any(argument.arguments[0]) == name)
            ):
                declared:Declared|None = self._scope.functions.get(found)
                inner:ASTFunctionDef|None = None

                if (declared is not None):
                    inner = declared["body"]

                if (
                    (inner is None) or
                    (number >= len(inner.parameters)) or
                    (self._writes(
                        inner,
                        inner.parameters[number].name,
                        seen,
                    ))
                ):
                    ret = True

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

    def _address_of_element(
        self,
        node:ASTSubscript,
        partial:bool=False,
    ) -> ASTNode:
        """
        Write where an element is: its array's address, and for each index
        known only at run time, the index as an address times the bytes of
        a step.

        Args:
            node: the element
            partial: whether a row, with fewer indexes than lengths, is
                     allowed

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

            if (start.name in self._struct_refs):
                # What is passed in is the address.
                ret = ASTReference(start.name)
            else:
                ret = ASTFunctionCall(
                    ASTReference(ADDRESS_OF),
                    [ASTReference(start.name)],
                )

            ret = self._offset(ret, start.addend)
        else:
            ret, terms = self._place_in_local(node, partial)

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
        partial:bool=False,
    ) -> tuple[ASTNode, list[tuple[ASTNode, int]]]:
        """
        Find where an element of a local array, or of one passed in, is.

        Args:
            node: the element
            partial: whether a row, with fewer indexes than lengths, is
                     allowed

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

        if (
            (len(indexes) > len(dims)) or
            ((len(indexes) != len(dims)) and (not partial))
        ):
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
                "(docs/reference/language/arrays.md)"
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
                f"{self._checked.place(node)}{name} is {known} already, and " +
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
                        f"{self._checked.place(node)}the label {node.name} is " +
                        "there twice"
                    )

                top.add(node.name)

        for node in statements_in(self._function.body):
            if ((isinstance(node, ASTLabel)) and (node.name not in top)):
                raise NotImplementedError(
                    f"{self._checked.place(node)}the label {node.name} is inside " +
                    "an if or while, and a jump into a block is not built: " +
                    "put it at the top of the body"
                )

            if ((isinstance(node, ASTGoto)) and (node.target.name not in top)):
                raise ValueError(
                    f"{self._checked.place(node)}goes to {node.target.name}, which " +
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
            raise LookupError(f"{self._checked.place(node)}{error}") from error
        except NotImplementedError as error:
            raise NotImplementedError(
                f"{self._checked.place(node)}{error}"
            ) from error
        except ValueError as error:
            raise ValueError(f"{self._checked.place(node)}{error}") from error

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
                    "one, as in UInt32(1)"
                )

            self._operator_called(node, type_)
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
                self._operator_called(node, wanted)
                self._value(node.operand, wanted)
            case ASTBinaryOperation():
                self._check_not_condition(node.operator)
                self._operator_called(node, wanted)
                self._value(node.left, wanted)

                if (node.operator in SHIFTS):
                    self._count(node.right, wanted)
                else:
                    self._value(node.right, wanted)

                if (
                    (node.operator in (Operator.MODULO, Operator.DIVIDE)) and
                    (isinstance(node.right, ASTNumber)) and
                    (node.right.value == 0)
                ):
                    raise ValueError("Nothing divides by zero")
            case ASTFunctionCall():
                self._arguments(node, self._callee(node))
            case ASTDecimal():
                # A fixed point local's are made bits before this.
                raise ValueError(
                    "A number with a fraction is a value only where it " +
                    "meets a fixed point type"
                )
            case ASTText():
                raise ValueError(
                    f"\"{node.text}\" is text, which is a value only " +
                    "where it meets a Char"
                )
            case _:
                raise ValueError(f"{type(node).__name__} is not a value")

        # A tree built by hand can have one node in two places.
        if (self._checked.types.setdefault(node, wanted) != wanted):
            raise ValueError("One node cannot be values of two types")

    def _check_passed(
        self,
        argument:ASTNode,
        wanted:"Passing|None",
    ) -> None:
        """
        Check that what is given is how the callee takes it: a reference
        where one is taken, written `&name`, and a value where one is.

        Args:
            argument: what is passed, as lowering will have it
            wanted: how the callee takes it (by reference or by value, and
                    of what), or None where it takes a scalar value

        Raises:
            ValueError: when the way, or the element and lengths, differ
        """
        given:Passing|None = argument.annotations.get(PASSED_AS)

        if (wanted is None):
            if (given is not None):
                how:str = "an array" if (given[1][0] == "array") else "a name"

                if (given[0] == "reference"):
                    raise ValueError(
                        f"{REFERENCE_MARK} is written where a value is " +
                        "taken: write it without"
                    )

                raise ValueError(f"{how} is given where a number is taken")
        elif (given is None):
            if (wanted[0] == "reference"):
                raise ValueError(
                    f"A reference is taken: write {REFERENCE_MARK}name"
                )

            raise ValueError(
                f"{_described(wanted[1])} is taken: pass an array"
            )
        elif (given[0] != wanted[0]):
            if (wanted[0] == "reference"):
                raise ValueError(
                    f"A reference is taken: write {REFERENCE_MARK}name"
                )

            raise ValueError(
                f"A value is taken, so {REFERENCE_MARK} is not written: " +
                "give it without"
            )
        elif (not (
            _same_passed(wanted[1], given[1]) or
            self._is_ancestor(wanted[1], given[1])
        )):
            raise ValueError(
                f"{_described(given[1])} is passed where " +
                f"{_described(wanted[1])} is taken"
            )

    def _is_ancestor(self, wanted:tuple, given:tuple) -> bool:
        """
        Say whether a class given is a child of the class taken, with the
        parent's fields at its start.

        Args:
            wanted: what is taken
            given: what is passed

        Returns:
            whether it is
        """
        ret:bool = (
            (wanted[0] == "struct") and
            (given[0] == "struct") and
            (wanted[1] in self._scope.ancestors.get(given[1], ()))
        )

        return ret

    def _operator_called(self, node:ASTNode, type_:str) -> None:
        """
        Find the method an operator calls on the class of its left operand,
        and keep it with the node.

        Args:
            node: the operation
            type_: the class of its left operand

        Raises:
            ValueError: when that class has no such method
        """
        found:tuple[str, primitives.OperatorMethod]|None = (
            primitives.resolve_operator(
                type_,
                node.operator,
                isinstance(node, ASTUnaryOperation),
            )
        )

        if (found is not None):
            self._checked.methods[node] = f"{found[0]}.{found[1].name}"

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

                if (
                    (callee["kind"] in (Kind.STORE, Kind.PUSH)) or
                    (ret is None)
                ):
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
                f"map. A local is declared as {reference.name}:UInt32 = ..."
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
        elif (word == PUSH_WORD):
            _check_count(node, 1)
            ret["kind"] = Kind.PUSH
            ret["type"] = node.type
            ret["parameters"] = [node.type]
        elif (word == PULL_WORD):
            _check_count(node, 0)
            ret["kind"] = Kind.PULL
            ret["type"] = node.type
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
            if (UNTRACEABLE in node.annotations):
                raise ValueError(node.annotations[UNTRACEABLE])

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

        registers:list[str|None]|None = None
        answer:str|None = None

        if (declared is not None):
            convention = declared["convention"]
            registers = declared.get("registers")
            answer = declared.get("answer")

        shapes:list[Passing|None] = [
            _passing_of(type_, node.name) for type_ in parameters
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
            registers=registers,
            answer=answer,
            references=[shape is not None for shape in shapes],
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
            shapes:list[Passing|None] = self._wanted.get(node, [])

            for place, wanted in enumerate(callee["parameters"]):
                shape:Passing|None = None

                if (place < len(shapes)):
                    shape = shapes[place]

                self._check_passed(node.arguments[place], shape)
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

NO_ARRAY_WORDS:frozenset[str] = (
    (OWN_WORDS - {REFERENCE_WORD}) | {LOCAL_ADDRESS}
)
"""
The words that are the level's own calls, none of which is given an array.
"""

Passing = tuple[str, tuple]
"""
How a parameter takes what it is given: "reference" or "value", and what: an
array as ("array", element, lengths) or a scalar as ("scalar", type).
"""


def _passing_of(type_:str|None, name:str) -> Passing|None:
    """
    Say how a parameter's type takes what it is given.

    Args:
        type_: the parameter's type as written, or None
        name: whose it is, for an error

    Returns:
        the way and the thing, or None for a scalar that is a value

    Raises:
        NotImplementedError: when the elements are not integers
        ValueError: when a reference is to what is no integer
    """
    ret:Passing|None = None

    if (type_ is not None):
        inner:str|None = reference_to(type_)
        written:str = type_ if (inner is None) else inner
        mode:str = "value" if (inner is None) else "reference"
        parts:tuple[str, tuple[int|None, ...]]|None = array_parts(written)

        if (parts is not None):
            if (integers.integer_holding(parts[0]) not in INTEGER_TYPES):
                raise NotImplementedError(
                    f"{name} is {type_}: only an array of integers, bools, " +
                    "chars and fixed point numbers can be passed for now"
                )

            held:str = integers.integer_holding(parts[0])
            ret = (mode, ("array", held, parts[1]))
        elif ((inner is not None) and (_is_struct(inner))):
            ret = (mode, ("struct", inner))
        elif (_is_struct(written)):
            raise NotImplementedError(
                f"{name} is {type_}: a struct is taken by reference for " +
                f"now, written {REFERENCE_MARK}{written}"
            )
        elif (inner is not None):
            if (inner not in INTEGER_TYPES):
                raise ValueError(f"{name} is {type_}: no reference to that")

            ret = (mode, ("scalar", inner))

    return ret

def _is_struct(name:str) -> bool:
    """
    Say whether a type's name is a struct's: written as one, and no type of
    the portable level.

    Args:
        name: the type's name

    Returns:
        whether it is
    """
    ret:bool = (
        (is_struct_type(name)) and
        (integers.integer_holding(name) not in INTEGER_TYPES)
    )

    return ret

def _described(info:tuple) -> str:
    """
    Say what is passed, for an error.

    Args:
        info: ("array", element, lengths) or ("scalar", type)

    Returns:
        the words
    """
    ret:str = info[1]

    if (info[0] == "array"):
        lengths:str = "".join(
            "[" + ("" if (count is None) else str(count)) + "]"
            for count in info[2]
        )
        ret = f"{info[1]}{lengths}"

    return ret

def _same_passed(wanted:tuple, given:tuple) -> bool:
    """
    Say whether what is given is what a parameter takes.

    Args:
        wanted: what it takes, as ("array", element, lengths) or a scalar
        given: what is passed

    Returns:
        whether it is: the same kind and element, and each length the
        callee states the same (one it leaves out is any)
    """
    ret:bool = (wanted[:2] == given[:2])

    if ((ret) and (wanted[0] == "array")):
        ret = (
            (len(wanted[2]) == len(given[2])) and
            all(
                (want is None) or (want == have)
                for want, have in zip(wanted[2], given[2])
            )
        )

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

def _is_array_literal(node:ASTNode) -> bool:
    """
    Say whether a statement writes a bare list to a name, with no type.

    Args:
        node: the statement

    Returns:
        whether it does
    """
    ret:bool = (
        (isinstance(node, ASTAssignment)) and
        (node.type is None) and
        (isinstance(node.target, ASTReference)) and
        (isinstance(node.value, ASTList))
    )

    return ret

def _list_shape(value:ASTList) -> list[int]:
    """
    Say how long a list is and each list in it, by depth.

    Args:
        value: the list

    Returns:
        each length, outermost first
    """
    ret:list[int] = [len(value.elements)]

    if (
        (len(value.elements) > 0) and
        (isinstance(value.elements[0], ASTList))
    ):
        ret.extend(_list_shape(value.elements[0]))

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
