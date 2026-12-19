"""
Classes by value: as a local, a parameter or a result.

Each is written here as what the compiler already has. A local is stack
space of the class's size, reached through a pointer of its name. A
parameter is given the address of what is passed, and copies it into a local
of its own. A result is written into space the caller names, which is passed
last. Copying is field by field.

This runs after methods and inline functions are made plain calls, and
before constants are put in, which is when each class's size is known. See
docs/intermediate-language.md, "Classes by value".
"""

import dataclasses
from collections.abc import Mapping

from glorp import names
from glorp.lexparse.ast import (
    AST,
    ASTAssignment,
    ASTClass,
    ASTFunctionCall,
    ASTFunctionDef,
    ASTIf,
    ASTNode,
    ASTNumber,
    ASTParameter,
    ASTReference,
    ASTReturn,
    ASTSubscript,
    ASTWhile,
    CLASS_COPY,
    CLASS_NEW,
    CLASS_STORE,
    CLASS_VALUE,
    REFERENCE_MARK,
    REFERENCE_WORD,
    expression_nodes,
    expressions_of,
    statements_in,
)
from glorp.portable.checker import LOCAL_ADDRESS

STORE_SUFFIX:str = "__at"
"""
What the name of a local's space ends with.
"""

GIVEN_SUFFIX:str = "__in"
"""
What the name of a parameter that is copied from ends with.
"""

RESULT_NAME:str = "result__out"
"""
The parameter that a class result is written into.
"""


@dataclasses.dataclass(frozen=True)
class Signature:
    """
    What of a function's signature is classes by value.

    Attributes:
        parameters: each one's class, or None where it is none by value
        result: the result's class, or None likewise
    """

    parameters:tuple[str|None, ...]
    result:str|None


def expand(trees:Mapping[str, AST], pointer_type:str) -> None:
    """
    Write every class by value as space, pointers and copies.

    Args:
        trees: each module's text, read, by its full name; changed where
               they stand
        pointer_type: the type of an address on the processor

    Raises:
        ValueError: when a class value is used where one cannot be
    """
    values:_Values = _Values(trees, pointer_type)

    for tree in trees.values():
        for function in tree.body:
            try:
                values.function(function)
            except ValueError as error:
                raise ValueError(
                    f"{names.qualified(function.namespace, function.name)}: " +
                    f"{error}"
                ) from error


class _Values:
    """
    What is known of the classes and of every function's signature.
    """

    def __init__(self, trees:Mapping[str, AST], pointer_type:str) -> None:
        """
        Gather them, before any function is changed.

        Args:
            trees: each module's text, by its full name
            pointer_type: the type of an address on the processor
        """
        self.pointer_type:str = pointer_type
        self.classes:dict[str, ASTClass] = {
            f"{module}.{each.name}": each
            for module, tree in trees.items()
            for each in tree.structs
            if (not _is_charset(each))
        }
        self.signatures:dict[str, Signature] = {}

        for tree in trees.values():
            for function in tree.body:
                name:str = names.qualified(function.namespace, function.name)
                self.signatures[name] = Signature(
                    tuple(
                        self.class_of(parameter.type, function.namespace)
                        for parameter in function.parameters
                    ),
                    self.class_of(function.result, function.namespace),
                )

    def class_of(self, type_:str|None, namespace:str) -> str|None:
        """
        Say which class a type is, where it is one by value.

        Args:
            type_: the type as written, or None
            namespace: where it is written

        Returns:
            the class's full name, or None where it is no class
        """
        ret:str|None = None

        if (type_ is not None):
            own:str = f"{namespace}.{type_}"

            if (own in self.classes):
                ret = own
            elif (type_ in self.classes):
                ret = type_

        return ret

    def function(self, function:ASTFunctionDef) -> None:
        """
        Do one function.

        Args:
            function: it, changed where it stands

        Raises:
            ValueError: as `expand` says
        """
        name:str = names.qualified(function.namespace, function.name)
        signature:Signature = self.signatures[name]
        held:dict[str, str] = {}
        first:list[ASTNode] = []

        for parameter, class_ in zip(
            list(function.parameters),
            signature.parameters,
        ):
            if (class_ is not None):
                written:str = parameter.name
                parameter.name = written + GIVEN_SUFFIX
                parameter.type = f"{REFERENCE_MARK}{class_}"
                first.append(ASTAssignment(
                    ASTReference(written),
                    ASTReference(parameter.name),
                    class_,
                ))

        if (signature.result is not None):
            function.parameters.append(ASTParameter(
                RESULT_NAME,
                f"{REFERENCE_MARK}{signature.result}",
            ))
            function.result = None

        function.body[:0] = first

        for statement in statements_in(function.body):
            if (
                (isinstance(statement, ASTAssignment)) and
                (isinstance(statement.target, ASTReference))
            ):
                class_:str|None = self.class_of(
                    statement.type, function.namespace,
                )

                if (class_ is not None):
                    was:str = held.setdefault(statement.target.name, class_)

                    if (was != class_):
                        raise ValueError(
                            f"{statement.target.name} is {was} already, and " +
                            f"cannot be {class_} as well"
                        )

        function.body[:] = self._block(
            function, function.body, held, signature.result,
        )

    def _block(
        self,
        function:ASTFunctionDef,
        block:list[ASTNode],
        held:Mapping[str, str],
        result:str|None,
    ) -> list[ASTNode]:
        """
        Do each statement of a block.

        Args:
            function: the function it is in
            block: the block
            held: each class local's class, by name
            result: the class the function gives back, or None

        Returns:
            the statements that stand in its place
        """
        ret:list[ASTNode] = []

        for statement in block:
            match statement:
                case ASTIf():
                    self._calls(function, statement.condition, held)
                    statement.body[:] = self._block(
                        function, statement.body, held, result,
                    )
                    statement.otherwise[:] = self._block(
                        function, statement.otherwise, held, result,
                    )
                    ret.append(statement)
                case ASTWhile():
                    self._calls(function, statement.condition, held)
                    statement.body[:] = self._block(
                        function, statement.body, held, result,
                    )
                    ret.append(statement)
                case ASTAssignment() if (
                    (isinstance(statement.target, ASTReference)) and
                    (statement.target.name in held)
                ):
                    ret.extend(self._assigned(function, statement, held))
                case ASTReturn() if (result is not None):
                    ret.extend(self._returned(
                        function, statement, held, result,
                    ))
                case ASTFunctionCall():
                    if (self._signature(function, statement) is not None):
                        if (self._signature(function, statement).result):
                            raise ValueError(
                                f"{statement.name} gives back a class, " +
                                "which has to be given to a local"
                            )

                    self._calls(function, statement, held)
                    ret.append(statement)
                case _:
                    for expression in expressions_of(statement):
                        self._calls(function, expression, held)

                    ret.append(statement)

        return ret

    def _signature(
        self,
        function:ASTFunctionDef,
        call:ASTFunctionCall,
    ) -> Signature|None:
        """
        Find the signature of what a call calls.

        Args:
            function: the function the call is in
            call: the call

        Returns:
            it, or None where it is no function of the sources
        """
        own:str = names.qualified(function.namespace, call.name)

        if (("." not in call.name) and (own in self.signatures)):
            ret:Signature|None = self.signatures[own]
        else:
            ret = self.signatures.get(call.name)

        return ret

    def _calls(
        self,
        function:ASTFunctionDef,
        expression:ASTNode,
        held:Mapping[str, str],
    ) -> None:
        """
        Give every class value that a call in an expression takes by its
        address.

        Args:
            function: the function it is in
            expression: the expression, changed where it stands
            held: each class local's class, by name

        Raises:
            ValueError: when what is given is no name of one, or a class
                        result is used inside an expression
        """
        for node in expression_nodes(expression):
            if (not isinstance(node, ASTFunctionCall)):
                continue

            signature:Signature|None = self._signature(function, node)

            if (signature is None):
                continue

            if ((signature.result) and (node is not expression)):
                raise ValueError(
                    f"{node.name} gives back a class, which has to be given " +
                    "to a local"
                )

            for place, class_ in enumerate(signature.parameters):
                if ((class_ is not None) and (place < len(node.arguments))):
                    node.arguments[place] = self._address(
                        node.arguments[place],
                    )

    def _address(self, node:ASTNode) -> ASTNode:
        """
        Make what is given by value the address it is copied from.

        Args:
            node: what is given

        Returns:
            its address

        Raises:
            ValueError: when it is nothing with an address
        """
        ret:ASTNode = node

        if (isinstance(node, (ASTReference, ASTSubscript))):
            ret = ASTFunctionCall(ASTReference(REFERENCE_WORD), [node])
        elif (not (
            (isinstance(node, ASTFunctionCall)) and
            (node.name == REFERENCE_WORD)
        )):
            raise ValueError(
                "A class is given by value from a name of one: put it in a " +
                "local first"
            )

        return ret

    def _assigned(
        self,
        function:ASTFunctionDef,
        statement:ASTAssignment,
        held:Mapping[str, str],
    ) -> list[ASTNode]:
        """
        Write what gives a class local its value.

        Args:
            function: the function it is in
            statement: the declaration or assignment
            held: each class local's class, by name

        Returns:
            the statements: its space where it is declared, then the value
            put in it

        Raises:
            ValueError: when the value is none of the class
        """
        name:str = statement.target.name
        class_:str = held[name]
        value:ASTNode = statement.value
        ret:list[ASTNode] = []

        if (statement.type is not None):
            ret.extend(_space(name, class_, self.pointer_type))

        if (
            (isinstance(value, ASTFunctionCall)) and
            (self.class_of(value.name, function.namespace) == class_) and
            (len(value.arguments) == 0)
        ):
            ret.append(_new(name, class_))
        elif (isinstance(value, ASTFunctionCall)):
            signature:Signature|None = self._signature(function, value)

            if ((signature is None) or (signature.result != class_)):
                raise ValueError(f"{value.name} gives back no {class_}")

            self._calls(function, value, held)
            ret.append(ASTFunctionCall(
                value.reference,
                [
                    *value.arguments,
                    ASTFunctionCall(
                        ASTReference(REFERENCE_WORD), [ASTReference(name)],
                    ),
                ],
            ))
        elif (isinstance(value, ASTReference)):
            source:str = value.name
            given:str|None = held.get(source)

            if ((given is not None) and (given != class_)):
                raise ValueError(f"{source} is {given}, which is no {class_}")

            ret.append(_copied(name, source, class_))
        else:
            raise ValueError(
                f"{name} is a {class_}: it takes another one by name, " +
                f"{class_.rpartition('.')[2]}(), or what a function gives back"
            )

        return ret

    def _returned(
        self,
        function:ASTFunctionDef,
        statement:ASTReturn,
        held:Mapping[str, str],
        result:str,
    ) -> list[ASTNode]:
        """
        Write a return of a class.

        Args:
            function: the function it is in
            statement: the return
            held: each class local's class, by name
            result: the class

        Returns:
            the copy into the caller's space, and a bare return

        Raises:
            ValueError: when what is returned is no name of one
        """
        value:ASTNode|None = statement.value

        if (not isinstance(value, ASTReference)):
            raise ValueError(
                "A class is given back from a name of one: put it in a " +
                "local first"
            )

        ret:list[ASTNode] = [
            _copied(RESULT_NAME, value.name, result),
            ASTReturn(),
        ]

        return ret


def _is_charset(class_:ASTClass) -> bool:
    """
    Say whether a class is a charset: no fields and no parent, and a static
    `CHARS`. Its value is a byte, which is not a class's to copy.

    Args:
        class_: the class

    Returns:
        whether it is
    """
    ret:bool = (
        (len(class_.fields) == 0) and
        (class_.parent is None) and
        (any(static.name == "CHARS" for static in class_.statics))
    )

    return ret


def _copied(target:str, source:str, class_:str) -> ASTNode:
    """
    Mark a copy of one class value onto another.

    Args:
        target: the name of the one written
        source: the name of the one read
        class_: their class

    Returns:
        the statement, which is written out field by field where the class's
        fields are known
    """
    ret:ASTAssignment = ASTAssignment(
        ASTReference(target), ASTReference(source),
    )
    ret.annotations[CLASS_COPY] = class_

    return ret

def _new(name:str, class_:str) -> ASTNode:
    """
    Mark the fields of a new one that say what they start with. Its space is
    zero before this.

    Args:
        name: the local
        class_: its class

    Returns:
        the statement, written out likewise
    """
    ret:ASTAssignment = ASTAssignment(ASTReference(name), ASTNumber(0))
    ret.annotations[CLASS_NEW] = class_

    return ret

def _space(name:str, class_:str, pointer_type:str) -> list[ASTNode]:
    """
    Write a class local's stack space and the address it is reached by.

    Args:
        name: the local
        class_: its class
        pointer_type: the type of an address on the processor

    Returns:
        the two declarations
    """
    at:str = name + STORE_SUFFIX
    store:ASTAssignment = ASTAssignment(
        ASTReference(at), ASTNumber(0), "UInt32[1]",
    )
    # How many words is put in where the class's size is known.
    store.annotations[CLASS_STORE] = class_
    start:ASTFunctionCall = ASTFunctionCall(
        ASTReference(LOCAL_ADDRESS), [ASTReference(at)],
    )
    # The space is named as a whole here, which only this may do.
    start.annotations[CLASS_STORE] = class_
    ret:list[ASTNode] = [
        store,
        ASTAssignment(ASTReference(name), start, pointer_type),
    ]
    # Its fields are reached as a class passed by reference has them.
    ret[1].annotations[CLASS_VALUE] = class_

    return ret
