"""
Choices made when building: functions kept or dropped by the environment,
and inline functions laid out where they are called.

Once every name is written in full, each function's @env_if is worked out
on the build's settings, and a function whose condition does not hold is
dropped. Then each call to an @inline function is replaced by a copy of its
body, with its parameters given the call's arguments and its labels made
its own. Constants are worked out after this, so an argument may be a
constant. See docs/intermediate-language.md, "Constants, types and choices
made when building".
"""

import copy
import operator
from collections.abc import (
    Callable,
    Mapping,
)

from glorp.diagnostic import (
    Diagnostic,
    Level,
)
from glorp.lexparse.ast import (
    AST,
    ENV_ROOT,
    REFERENCE_WORD,
    ASTBinaryOperation,
    ASTFunctionCall,
    ASTFunctionDef,
    ASTIf,
    ASTLabel,
    ASTLabelReference,
    ASTMember,
    ASTNode,
    ASTNumber,
    ASTReference,
    ASTSubscript,
    ASTUnaryOperation,
    ASTWhile,
    Operator,
    quotient_of,
    remainder_of,
    Part,
    is_held_type,
)

SEPARATOR:str = "."
"""
What joins a module's name and a name in it.
"""

EXPANSION_MARK:str = "@"
"""
What joins a label to the number of the expansion it is in, so that each
copy of an inline function's labels is its own.
"""

DEEPEST_EXPANSION:int = 64
"""
How deep inline functions may call one another, so that a mistake cannot
run out of stack.
"""

WORKED_OUT:dict[Operator, Callable[[int, int], int]] = {
    Operator.EQUAL:         lambda left, right: int(left == right),
    Operator.NOT_EQUAL:     lambda left, right: int(left != right),
    Operator.LESS:          lambda left, right: int(left < right),
    Operator.LESS_EQUAL:    lambda left, right: int(left <= right),
    Operator.GREATER:       lambda left, right: int(left > right),
    Operator.GREATER_EQUAL: lambda left, right: int(left >= right),
    Operator.BIT_OR:        operator.or_,
    Operator.BIT_XOR:       operator.xor,
    Operator.BIT_AND:       operator.and_,
    Operator.ADD:           operator.add,
    Operator.SUBTRACT:      operator.sub,
    Operator.MULTIPLY:      operator.mul,
    Operator.DIVIDE:        quotient_of,
    Operator.MODULO:        remainder_of,
}
"""
How each operator between two numbers of a condition is worked out. Shifts
are left out, as a condition has no need of them.
"""


def expand(
    trees:Mapping[str, AST],
    settings:Mapping[str, int],
) -> tuple[set[str], list[Diagnostic]]:
    """
    Drop each function the environment does not keep, and lay each inline
    function out where it is called.

    Args:
        trees: each module's text, read, by its full name, with every name
               in it written in full; changed where they stand
        settings: the build's settings, by name

    Returns:
        the settings a condition read; and warnings: from "all", of each
        inline function nothing calls, and from "extra", of each function
        dropped

    Raises:
        ValueError: when a condition names no setting or is not worked out
                    of settings and numbers, a call is to a function that
                    was dropped and is not inline, or an inline function is
                    called wrongly or calls itself
    """
    expander:_Expander = _Expander(trees, settings)

    for tree in trees.values():
        for function in tree.body:
            expander.expand_in(function)

    diagnostics:list[Diagnostic] = []

    for name in sorted(expander.dropped):
        diagnostics.append(Diagnostic(
            f"{name} is dropped, as its env_if does not hold",
            Level.EXTRA,
        ))

    for name in sorted(set(expander.inline) - expander.called):
        diagnostics.append(Diagnostic(
            f"{name} is inline, and nothing calls it",
            Level.ALL,
        ))

    ret:tuple[set[str], list[Diagnostic]] = (expander.read, diagnostics)

    return ret


def _full_name(module:str, name:str) -> str:
    """
    Write a function's name in full, as references are once resolved.

    Args:
        module: its module
        name: its name

    Returns:
        the two with a dot
    """
    ret:str = f"{module}{SEPARATOR}{name}"

    return ret


class _Expander:
    """
    Every module's functions, sorted into kept, dropped and inline.
    """

    def __init__(
        self,
        trees:Mapping[str, AST],
        settings:Mapping[str, int],
    ) -> None:
        """
        Work out which functions are kept, and take the inline ones and
        the dropped ones out of their modules.

        Args:
            trees: each module's text, read, by its full name
            settings: the build's settings, by name

        Raises:
            ValueError: when a condition cannot be worked out
        """
        self._settings:Mapping[str, int] = settings
        self.read:set[str] = set()
        self.inline:dict[str, ASTFunctionDef] = {}
        self.dropped:dict[str, ASTFunctionDef] = {}
        self.called:set[str] = set()
        self._count:int = 0

        for module, tree in trees.items():
            kept:list[ASTNode] = []

            for function in tree.body:
                name:str = _full_name(module, function.name)
                is_kept:bool = True

                if (function.env_if is not None):
                    is_kept = (self._condition(name, function.env_if) != 0)

                if (not is_kept):
                    self.dropped[name] = function
                elif (function.inline):
                    _refuse_held(name, function)
                    self.inline[name] = function
                else:
                    kept.append(function)

            tree.body = kept

    def _condition(self, name:str, node:ASTNode) -> int:
        """
        Work out a condition on the environment.

        Args:
            name: the function it is of, for the message
            node: the condition, or a part of it

        Returns:
            its value: 0 is false

        Raises:
            ValueError: when it names no setting, or what is not a setting
        """
        ret:int = 0

        match node:
            case ASTNumber():
                ret = node.value
            case ASTReference():
                ret = self._setting(name, node.name)
            case ASTUnaryOperation():
                operand:int = self._condition(name, node.operand)

                if (node.operator == Operator.NOT):
                    ret = int(operand == 0)
                elif (node.operator == Operator.INVERT):
                    ret = ~operand
                else:
                    ret = -operand
            case ASTBinaryOperation() if (node.operator == Operator.AND):
                ret = int(
                    (self._condition(name, node.left) != 0) and
                    (self._condition(name, node.right) != 0)
                )
            case ASTBinaryOperation() if (node.operator == Operator.OR):
                ret = int(
                    (self._condition(name, node.left) != 0) or
                    (self._condition(name, node.right) != 0)
                )
            case ASTBinaryOperation() if (node.operator in WORKED_OUT):
                ret = WORKED_OUT[node.operator](
                    self._condition(name, node.left),
                    self._condition(name, node.right),
                )
            case _:
                raise ValueError(
                    f"{name}: an env_if is worked out of settings, numbers " +
                    f"and their arithmetic, not {type(node).__name__}"
                )

        return ret

    def _setting(self, name:str, written:str) -> int:
        """
        Look up a setting a condition names.

        Args:
            name: the function the condition is of, for the message
            written: the name as written, as env.debug

        Returns:
            the setting's value

        Raises:
            ValueError: when it is not under env, or no setting is called it
        """
        parts:list[str] = written.split(SEPARATOR)

        if ((len(parts) != 2) or (parts[0] != ENV_ROOT)):
            raise ValueError(
                f"{name}: an env_if names settings, as {ENV_ROOT}.debug, " +
                f"not {written}"
            )

        if (parts[1] not in self._settings):
            raise ValueError(
                f"{name}: there is no setting {parts[1]}: declare it with " +
                "its default under settings in the project"
            )

        self.read.add(parts[1])
        ret:int = self._settings[parts[1]]

        return ret

    def expand_in(self, function:ASTFunctionDef) -> None:
        """
        Lay out each inline function a kept function calls.

        Args:
            function: the function, changed where it stands

        Raises:
            ValueError: when it calls a dropped function that is not inline,
                        or calls an inline function wrongly
        """
        function.body = self._block(function.name, function.body, [])

    def _block(
        self,
        caller:str,
        block:list[ASTNode],
        within:list[str],
    ) -> list[ASTNode]:
        """
        Lay out the inline calls in a block.

        Args:
            caller: the function the block is in, for messages
            block: the statements
            within: the inline functions being laid out, outermost first

        Returns:
            the statements, each inline call replaced by its body

        Raises:
            ValueError: when a call cannot be laid out
        """
        ret:list[ASTNode] = []

        for statement in block:
            match statement:
                case ASTFunctionCall() if (statement.name in self.inline):
                    ret.extend(self._laid_out(caller, statement, within))
                case ASTFunctionCall() if (statement.name in self.dropped):
                    self._refuse_dropped(caller, statement.name)
                case ASTIf():
                    statement.body = self._block(
                        caller,
                        statement.body,
                        within,
                    )
                    statement.otherwise = self._block(
                        caller,
                        statement.otherwise,
                        within,
                    )
                    ret.append(statement)
                case ASTWhile():
                    statement.body = self._block(
                        caller,
                        statement.body,
                        within,
                    )
                    ret.append(statement)
                case _:
                    ret.append(statement)

        return ret

    def _refuse_dropped(self, caller:str, name:str) -> None:
        """
        Refuse a call to a dropped function that is not inline: a call to
        an inline one comes to nothing.

        Args:
            caller: the function calling it
            name: the function called

        Raises:
            ValueError: when it is not inline
        """
        if (not self.dropped[name].inline):
            raise ValueError(
                f"{caller} calls {name}, which its env_if dropped: only a " +
                "call to an inline function may come to nothing"
            )

    def _laid_out(
        self,
        caller:str,
        call:ASTFunctionCall,
        within:list[str],
    ) -> list[ASTNode]:
        """
        Make a copy of an inline function's body for one call.

        Args:
            caller: the function the call is in
            call: the call
            within: the inline functions being laid out, outermost first

        Returns:
            the statements of the copy

        Raises:
            ValueError: when the arguments do not match its parameters, or
                        it calls itself
        """
        inline:ASTFunctionDef = self.inline[call.name]
        self.called.add(call.name)

        if (call.name in within):
            raise ValueError(
                f"{caller}: {call.name} calls itself, through " +
                " -> ".join([*within, call.name])
            )

        if (len(within) >= DEEPEST_EXPANSION):
            raise ValueError(
                f"{caller}: inline functions are called more than " +
                f"{DEEPEST_EXPANSION} deep"
            )

        if (len(call.arguments) != len(inline.parameters)):
            raise ValueError(
                f"{caller}: {call.name} takes {len(inline.parameters)} " +
                f"arguments, and is given {len(call.arguments)}"
            )

        given:dict[str, ASTNode] = {}

        for parameter, argument in zip(inline.parameters, call.arguments):
            given[parameter.name] = argument

        self._count += 1
        labels:set[str] = _labels_in(inline.body)
        body:list[ASTNode] = copy.deepcopy(inline.body)

        for statement in body:
            _put_in(statement, given, labels, self._count)

        ret:list[ASTNode] = self._block(caller, body, [*within, call.name])

        return ret


def _refuse_held(name:str, function:ASTFunctionDef) -> None:
    """
    Refuse an inline function a parameter or result of Bool, Char or fixed
    point: its arguments are put where its parameters are written, and no
    type is left there to say what a written value means.

    Args:
        name: its full name
        function: it

    Raises:
        ValueError: when it has one
    """
    if (function.result is not None):
        raise ValueError(
            f"{name} is @inline and gives back {function.result}: a call is " +
            "laid out as statements, which have no value to give; write it " +
            "to a parameter taken by reference"
        )

    types:list[str|None] = [
        parameter.type for parameter in function.parameters
    ]
    types.append(function.result)

    for type_ in types:
        if ((type_ is not None) and (is_held_type(type_))):
            raise ValueError(
                f"{name} is @inline, which cannot take or give a {type_} " +
                "yet"
            )

def _labels_in(block:list[ASTNode]) -> set[str]:
    """
    List the labels a body defines.

    Args:
        block: the body

    Returns:
        their names
    """
    ret:set[str] = set()

    for statement in block:
        match statement:
            case ASTLabel():
                ret.add(statement.name)
            case ASTIf():
                ret |= _labels_in(statement.body)
                ret |= _labels_in(statement.otherwise)
            case ASTWhile():
                ret |= _labels_in(statement.body)
            case _:
                pass

    return ret


def _put_in(
    node:ASTNode,
    given:Mapping[str, ASTNode],
    labels:set[str],
    count:int,
) -> None:
    """
    Give a copied body's parameters their arguments, and its labels their
    own names, all the way down a node.

    Args:
        node: a node of the copy, changed where it stands
        given: each parameter's argument, by name
        labels: the labels the body defines
        count: the number of this expansion
    """
    for attribute in type(node).MEANING:
        value:object = getattr(node, attribute)

        if (isinstance(value, list)):
            setattr(node, attribute, [
                _replaced(item, given, labels, count) for item in value
            ])
        elif (isinstance(value, ASTNode)):
            setattr(node, attribute, _replaced(value, given, labels, count))

    if ((isinstance(node, ASTLabel)) and (node.name in labels)):
        node.name = _own_label(node.name, count)


def _replaced(
    node:object,
    given:Mapping[str, ASTNode],
    labels:set[str],
    count:int,
) -> object:
    """
    Give one node of a copied body its argument, if it is a parameter, or
    its own label, if it names one.

    Args:
        node: the node, or anything else a node holds
        given: each parameter's argument, by name
        labels: the labels the body defines
        count: the number of this expansion

    Returns:
        what stands in its place
    """
    ret:object = node

    match node:
        case ASTLabelReference() if (node.name in labels):
            node.name = _own_label(node.name, count)
        case ASTReference() if (
            (not isinstance(node, ASTLabelReference)) and
            (node.name in given)
        ):
            ret = _argument_for(node, given[node.name])
        case ASTReference() if (
            (not isinstance(node, ASTLabelReference)) and
            (node.name.partition(SEPARATOR)[0] in given) and
            (SEPARATOR in node.name)
        ):
            head, _, rest = node.name.partition(SEPARATOR)
            ret = _field_of(given[head], rest, node)
        case ASTFunctionCall() if (
            (node.name == REFERENCE_WORD) and
            (len(node.arguments) == 1) and
            (isinstance(node.arguments[0], ASTReference)) and
            (node.arguments[0].name in given) and
            (_is_address(given[node.arguments[0].name]))
        ):
            # The address of a parameter that is an address is that address.
            ret = copy.deepcopy(given[node.arguments[0].name])
        case ASTNode():
            _put_in(node, given, labels, count)
        case _:
            pass

    return ret


def _is_address(node:ASTNode) -> bool:
    """
    Say whether a node is `reference_of(place)`.

    Args:
        node: the node

    Returns:
        whether it is
    """
    ret:bool = (
        (isinstance(node, ASTFunctionCall)) and
        (node.name == REFERENCE_WORD)
    )

    return ret


def _field_of(
    argument:ASTNode,
    rest:str,
    written:ASTReference,
) -> ASTNode:
    """
    Make a field of what a parameter stands for, where the body wrote
    `parameter.field`: the field of the place whose address is the
    argument, or of the pointer it is.

    Args:
        argument: the call's argument: `reference_of(place)`, or a name
        rest: the field's path, after the parameter's name
        written: the name as written, whose addend and part carry over

    Returns:
        the place of the field

    Raises:
        ValueError: when the argument is neither an address nor a name
    """
    place:ASTNode = argument

    if (
        (isinstance(argument, ASTFunctionCall)) and
        (argument.name == REFERENCE_WORD) and
        (len(argument.arguments) == 1)
    ):
        place = argument.arguments[0]

    ret:ASTNode

    if (isinstance(place, ASTReference)):
        ret = copy.deepcopy(place)
        ret.name = f"{place.name}{SEPARATOR}{rest}"
        ret.addend = written.addend
        ret.part = written.part
    elif (isinstance(place, (ASTMember, ASTSubscript))):
        ret = copy.deepcopy(place)

        for field in rest.split(SEPARATOR):
            ret = ASTMember(ret, field)
    else:
        raise ValueError(
            f"{written.name} is a field of what is given where the " +
            "parameter is, which is no place or address"
        )

    return ret


def _argument_for(parameter:ASTReference, argument:ASTNode) -> ASTNode:
    """
    Make what a parameter stands for where it is written, with its addend
    and its part.

    Args:
        parameter: the parameter as written, which may have an addend and a
                   part
        argument: the call's argument

    Returns:
        a copy of the argument, moved by the addend and with the part

    Raises:
        ValueError: when a part is of what is no name
    """
    ret:ASTNode = copy.deepcopy(argument)

    # A name takes the addend and the part as its own.
    if (
        (isinstance(ret, ASTReference)) and
        (ret.part == Part.ALL) and
        ((parameter.part != Part.ALL) or (parameter.addend != 0))
    ):
        ret.addend += parameter.addend
        ret.part = parameter.part
    elif (parameter.part != Part.ALL):
        raise ValueError(
            f"{parameter.part.value}({parameter.name}) is a part, and " +
            f"{parameter.name} is given what is no name"
        )
    elif (parameter.addend != 0):
        ret = ASTBinaryOperation(
            Operator.ADD,
            ret,
            ASTNumber(parameter.addend),
        )

    return ret


def _own_label(name:str, count:int) -> str:
    """
    Name a label of one expansion of an inline function.

    Args:
        name: the label's name in the function
        count: the number of the expansion

    Returns:
        its name in the expansion
    """
    ret:str = f"{name}{EXPANSION_MARK}{count}"

    return ret
