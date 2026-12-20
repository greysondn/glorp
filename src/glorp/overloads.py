"""
Overloads: which of several functions of one name a call runs.

A function or a method may be written more than once with different parameter
types. Which one a call runs is decided when building, from the types of its
arguments, and never at run time: nothing converts by itself, so one fits or
it is an error. A written number is the narrowest portable type that holds it
(3 is `UInt8`, 300 is `UInt16`, -3 is `Int8`). An overload that takes that type
wins, and failing that, one integer type the number fits is taken only if it
is the only one. See docs/reference/language/everything-is-a-class.md.

Plain functions are made apart here, each overload under a name of its own,
and each call of them is written with the name of the one it runs. Methods
are chosen in `glorp.classes`, which uses `pick` for the choice.
"""

from collections.abc import (
    Callable,
    Mapping,
    Sequence,
)
from typing import Any

from glorp import (
    names,
    primitives,
)
from glorp.lexparse.ast import (
    AST,
    BOOL_TYPE,
    CHAR_TYPE,
    INTEGER_TYPES,
    REFERENCE_MARK,
    ASTAssignment,
    ASTBinaryOperation,
    ASTFunctionCall,
    ASTFunctionDef,
    ASTNode,
    ASTNumber,
    ASTReference,
    ASTSubscript,
    ASTUnaryOperation,
    expression_nodes,
    expressions_of,
    statements_in,
)
from glorp.portable import integers

SAME:int = 2
"""
How well an argument fits a parameter of its own type.
"""

FITS:int = 1
"""
How well a written number fits an integer type that holds it.
"""

NOT_THIS:int = 0
"""
How well an argument fits a parameter that is not its type.
"""

UNKNOWN:int = -1
"""
What an argument's fit is when its type is not known where it is written.
"""

PlaceType = Callable[[ASTNode], str|None]
"""
How a name, or an element of an array, is told to be of a type: a class
instance of the map, for one.
"""


def argument_type(
    node:ASTNode,
    scalars:Mapping[str, str],
    place_type:PlaceType,
) -> str|None:
    """
    Say what type an argument is, as far as it can be told where it is
    written. A written number is the portable type that holds it.

    Args:
        node: the argument
        scalars: the type of each parameter and annotated local in the body
        place_type: how a name that is none of those is told

    Returns:
        the type, or None when it is not known there
    """
    ret:str|None = None

    match node:
        case ASTNumber():
            ret = primitives.literal_type(node.value)
        case ASTFunctionCall() if (
            (node.name in INTEGER_TYPES) or
            (node.name in (BOOL_TYPE, CHAR_TYPE))
        ):
            ret = node.name
        case ASTReference():
            ret = scalars.get(node.name)

            if (ret is None):
                ret = place_type(node)
        case ASTSubscript():
            ret = place_type(node)
        case ASTUnaryOperation():
            ret = argument_type(node.operand, scalars, place_type)
        case ASTBinaryOperation():
            ret = argument_type(node.left, scalars, place_type)

            if (ret is None):
                ret = argument_type(node.right, scalars, place_type)
        case _:
            pass

    return ret

def accepts(
    parameter:str|None,
    argument:ASTNode,
    scalars:Mapping[str, str],
    place_type:PlaceType,
) -> int:
    """
    Say how well an argument fits a parameter.

    Args:
        parameter: the parameter's type as written
        argument: the argument
        scalars: the type of each parameter and annotated local in the body
        place_type: how a name that is none of those is told

    Returns:
        `SAME` for the same type, `FITS` for a written number the type can
        hold, `NOT_THIS` for a type that is not, and `UNKNOWN` when it is not
        known where the call is
    """
    held:str = (parameter or "").removeprefix(REFERENCE_MARK)
    found:str|None = argument_type(argument, scalars, place_type)
    ret:int = NOT_THIS

    if (found is None):
        ret = UNKNOWN
    elif (found == held):
        ret = SAME
    elif (
        (isinstance(argument, ASTNumber)) and
        (primitives.is_integer(held)) and
        (integers.fits(argument.value, held))
    ):
        ret = FITS

    return ret

def pick(
    candidates:Sequence[tuple[Sequence[str|None], Any]],
    arguments:Sequence[ASTNode],
    scalars:Mapping[str, str],
    place_type:PlaceType,
    where:str,
    name:str,
) -> Any|None:
    """
    Choose which overload a call runs, by the types of its arguments. One
    candidate alone is the one, whatever the arguments, and the checker then
    judges them.

    Args:
        candidates: each one's parameter types, not counting an instance, and
                    what it stands for
        arguments: the call's arguments, not counting an instance
        scalars: the type of each parameter and annotated local in the body
        place_type: how a name that is none of those is told
        where: what the call is in, for an error
        name: what is called, for an error

    Returns:
        what the chosen one stands for, or None when none takes this many
        arguments

    Raises:
        ValueError: when none fits, the type of an argument cannot be told, or
                    more than one fits equally
    """
    ret:Any|None = None

    if (len(candidates) == 1):
        ret = candidates[0][1]
    elif (len(candidates) > 1):
        graded:list[tuple[list[int], Any]] = [
            (
                [
                    accepts(own[place], argument, scalars, place_type)
                    for place, argument in enumerate(arguments)
                ],
                what,
            )
            for own, what in candidates
            if (len(own) == len(arguments))
        ]
        ret = _best(graded, where, name)

    return ret

def _best(
    graded:list[tuple[list[int], Any]],
    where:str,
    name:str,
) -> Any|None:
    """
    Take the one overload that fits best.

    Args:
        graded: each candidate with how well each argument fits it
        where: what the call is in, for an error
        name: what is called, for an error

    Returns:
        the one, or None when no candidate takes this many arguments

    Raises:
        ValueError: when none fits, the types cannot be told, or more than
                    one fits equally
    """
    ret:Any|None = None

    if (len(graded) > 0):
        fits:list[tuple[list[int], Any]] = [
            each for each in graded if (min(each[0], default=SAME) != NOT_THIS)
        ]

        if (len(fits) == 0):
            raise ValueError(
                f"{where}: no overload of {name} takes these arguments: " +
                "nothing converts by itself, so convert one, as in UInt16(3)"
            )

        unknown:bool = any(UNKNOWN in each[0] for each in fits)
        best:int = max(sum(each[0]) for each in fits)
        top:list[tuple[list[int], Any]] = [
            each for each in fits if (sum(each[0]) == best)
        ]

        if ((len(fits) > 1) and (unknown or (len(top) > 1))):
            why:str = (
                "the type of an argument is not known here, so convert " +
                "it, as in UInt16(x)"
            )

            if (not unknown):
                why = (
                    "more than one takes these arguments equally, so " +
                    "convert one, as in UInt16(3)"
                )

            raise ValueError(
                f"{where}: which overload of {name} runs cannot be told: " +
                why
            )

        ret = top[0][1]

    return ret


def expand(
    trees:Mapping[str, AST],
    typed:Mapping[str, tuple[str, int, str]],
    named:set[str],
) -> None:
    """
    Make each overload of a function a function of its own, and each call of
    them a call of the one it runs.

    Args:
        trees: each module's text, read, by its full name, with every name
               in it written in full; changed where they stand
        typed: each variable that has a type, by its full name in source: its
               type as written, its length and where it was written
        named: every function or body the map or a patch names, by its full
               name in source

    Raises:
        ValueError: when two functions of one name take the same parameter
                    types, the map or a patch names an overloaded one, or a
                    call cannot be told which overload it runs
    """
    sets:dict[str, list[tuple[str, ASTFunctionDef]]] = _sets(trees)

    if (len(sets) > 0):
        for full in sets:
            if (full in named):
                raise ValueError(
                    f"{full} is overloaded, and a map or a patch names it " +
                    "by its name alone, which does not say which one"
                )

        renamed:dict[str, list[tuple[list[str|None], str]]] = _renamed(
            trees, sets
        )

        for module, tree in trees.items():
            for function in _bodies_in(tree):
                _calls_rewritten(function, renamed, typed)

def _sets(
    trees:Mapping[str, AST],
) -> dict[str, list[tuple[str, ASTFunctionDef]]]:
    """
    Find the functions that are written more than once.

    Args:
        trees: each module's text

    Returns:
        each such name in full, with its functions and their modules

    Raises:
        ValueError: when two take the same parameter types
    """
    found:dict[str, list[tuple[str, ASTFunctionDef]]] = {}

    for module, tree in trees.items():
        for function in tree.body:
            full:str = names.qualified(module, function.name)
            found.setdefault(full, []).append((module, function))

    ret:dict[str, list[tuple[str, ASTFunctionDef]]] = {
        full: each for full, each in found.items() if (len(each) > 1)
    }

    for full, each in ret.items():
        seen:set[tuple] = set()

        for _, function in each:
            key:tuple = tuple(parameter.type for parameter in function.parameters)

            if (key in seen):
                raise ValueError(
                    f"{full} is defined twice with the same parameter types"
                )

            seen.add(key)

    return ret

def _renamed(
    trees:Mapping[str, AST],
    sets:dict[str, list[tuple[str, ASTFunctionDef]]],
) -> dict[str, list[tuple[list[str|None], str]]]:
    """
    Give each function of an overloaded name a name of its own.

    Args:
        trees: each module's text
        sets: the functions written more than once, as `_sets` finds them

    Returns:
        for each name in full, each overload's parameter types and the full
        name it now has
    """
    taken:set[str] = {
        names.qualified(module, function.name)
        for module, tree in trees.items()
        for function in tree.body
    }
    ret:dict[str, list[tuple[list[str|None], str]]] = {}

    for full, each in sets.items():
        ret[full] = []

        for module, function in each:
            spelled:str = "_".join(
                _word(parameter.type) for parameter in function.parameters
            )
            base:str = f"{function.name}_{spelled}" if (spelled) else (
                f"{function.name}_none"
            )
            fresh:str = base
            count:int = 1

            while (names.qualified(module, fresh) in taken):
                count += 1
                fresh = f"{base}_{count}"

            taken.add(names.qualified(module, fresh))
            ret[full].append((
                [parameter.type for parameter in function.parameters],
                names.qualified(module, fresh),
            ))
            function.name = fresh

    return ret

def _word(type_:str|None) -> str:
    """
    Spell a type as part of a name.

    Args:
        type_: the type as written

    Returns:
        letters, digits and underscores
    """
    ret:str = "".join(
        each if (each.isalnum()) else "_" for each in (type_ or "")
    ).strip("_")

    return ret

def _bodies_in(tree:AST) -> list[ASTFunctionDef]:
    """
    List every function whose body may call one: the module's and each
    class's methods and static functions.

    Args:
        tree: a module's text

    Returns:
        the functions
    """
    ret:list[ASTFunctionDef] = list(tree.body)

    for struct in tree.structs:
        ret.extend(struct.methods)
        ret.extend(struct.static_functions)

    return ret

def _calls_rewritten(
    function:ASTFunctionDef,
    renamed:dict[str, list[tuple[list[str|None], str]]],
    typed:Mapping[str, tuple[str, int, str]],
) -> None:
    """
    Write each call in a body of an overloaded function as a call of the
    overload it runs.

    Args:
        function: the body, changed where it stands
        renamed: what each overloaded name's functions are now called
        typed: each variable that has a type, by its full name

    Raises:
        ValueError: as `expand` says
    """
    scalars:dict[str, str] = {
        parameter.name: parameter.type
        for parameter in function.parameters
        if (parameter.type is not None)
    }
    scalars.update({
        node.target.name: node.type
        for node in statements_in(function.body)
        if (
            (isinstance(node, ASTAssignment)) and
            (node.type is not None) and
            (isinstance(node.target, ASTReference))
        )
    })

    def place_type(node:ASTNode) -> str|None:
        """
        Tell the type of a name of the map.

        Args:
            node: a name, or an element of an array

        Returns:
            the type as the map wrote it, or None when it is not known
        """
        root:ASTNode = node
        ret:str|None = None

        if (isinstance(root, ASTReference) and (root.name in typed)):
            ret = typed[root.name][0]

        return ret

    where:str = names.qualified(function.namespace, function.name)

    for statement in statements_in(function.body):
        roots:list[ASTNode] = list(expressions_of(statement))

        if (isinstance(statement, ASTAssignment)):
            roots.append(statement.target)

        for root in roots:
            for node in expression_nodes(root):
                if (
                    (isinstance(node, ASTFunctionCall)) and
                    (node.name in renamed)
                ):
                    node.reference = ASTReference(_chosen(
                        node, renamed[node.name], scalars, place_type, where
                    ))

def _chosen(
    node:ASTFunctionCall,
    overloads_of:list[tuple[list[str|None], str]],
    scalars:Mapping[str, str],
    place_type:PlaceType,
    where:str,
) -> str:
    """
    Choose the overload a call runs.

    Args:
        node: the call
        overloads_of: each overload's parameter types and full name
        scalars: the type of each parameter and annotated local in the body
        place_type: how a name that is none of those is told
        where: what the call is in, for an error

    Returns:
        the full name of the one

    Raises:
        ValueError: as `expand` says
    """
    chosen:str|None = pick(
        overloads_of,
        node.arguments,
        scalars,
        place_type,
        where,
        node.name,
    )

    if (chosen is None):
        raise ValueError(
            f"{where}: no overload of {node.name} takes " +
            f"{len(node.arguments)} arguments"
        )

    return chosen
