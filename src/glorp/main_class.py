"""
The Main class: where a program of its own says how it is entered.

A platform gives a class that holds what it is entered by (the SNES's is
`SnesEntry`, and its idle handler), and a project writes one class named
`Main` that inherits from it. Each static method of `Main` is named for a
vector of the platform and takes nothing and gives nothing. A vector it does
not name is the platform's idle handler, and one the platform requires has
to be named. See docs/language-todo.md, "Variables, maps and platforms".
"""

import copy
from collections.abc import Mapping

from glorp.lexparse.ast import (
    AST,
    ASTClass,
    ASTFunctionDef,
)

MAIN:str = "Main"
"""
The one name a program's entry class has.
"""

IDLE:str = "idle"
"""
The static method of a platform's entry class that fills a vector `Main`
does not name.
"""

SEPARATOR:str = "."
"""
What joins a module's name and a name in it.
"""


def read(
    trees:Mapping[str, AST],
    statics:Mapping[str, str],
    entry_class:str,
    vectors:tuple[str, ...],
    required:tuple[str, ...],
    start_up:tuple[str, str, str]|None=None,
) -> dict[str, str]:
    """
    Read what `Main` says each vector enters.

    Args:
        trees: each module's text, once its classes are expanded
        statics: each static function of a class, as "module.Class.name",
                 and the name of the function made of it
        entry_class: the platform's class that `Main` inherits from
        vectors: the platform's vectors
        required: the vectors `Main` has to name
        start_up: the vector the processor starts by, the full name of the
                  platform's body that starts the machine, and the full name
                  of the body it then runs, or None when the platform has none

    Returns:
        each vector and the full name of the body it enters, or nothing when
        no module has a `Main`

    Raises:
        ValueError: when there is more than one `Main`, it does not inherit
                    from the platform's class, has anything but a method for
                    a vector, one with a parameter or a result, or leaves
                    out a vector that is required
    """
    found:list[tuple[str, ASTClass]] = []

    for module, tree in trees.items():
        for struct in tree.structs:
            if (struct.name == MAIN):
                found.append((module, struct))

    ret:dict[str, str] = {}

    if (len(found) > 1):
        raise ValueError(
            f"{MAIN} is written in {found[0][0]} and in {found[1][0]}: a " +
            "program is entered one way"
        )

    if (len(found) == 1):
        module, struct = found[0]
        _check_shape(module, struct, entry_class, vectors)

        for function in struct.static_functions:
            ret[function.name] = statics[
                f"{module}{SEPARATOR}{MAIN}{SEPARATOR}{function.name}"
            ]

        for vector in required:
            if (vector not in ret):
                raise ValueError(
                    f"{module}: {MAIN} has no {vector}, which the platform " +
                    "needs it to name"
                )

        if (start_up is not None):
            ret[start_up[0]] = _started(trees, ret[start_up[0]], start_up)

        idle:str = _idle(statics, entry_class)

        for vector in vectors:
            if (vector not in ret):
                ret[vector] = idle

    return ret


def _started(
    trees:Mapping[str, AST],
    reset:str,
    start_up:tuple[str, str, str],
) -> str:
    """
    Have the platform start the machine before `Main`'s first vector: the
    body of `Main` is copied over the body the platform's start runs, and the
    vector enters the start.

    Args:
        trees: each module's text
        reset: the full name of the body `Main` gives that vector
        start_up: the vector, the platform's start and the body it runs

    Returns:
        the full name of the platform's start

    Raises:
        ValueError: when `Main`'s body is at the machine level, or the
                    platform's modules lack what they should have
    """
    vector, start, hook = start_up
    module, _, name = hook.rpartition(SEPARATOR)
    given:ASTFunctionDef|None = None

    for tree in trees.values():
        for function in tree.body:
            if (f"{function.namespace}{SEPARATOR}{function.name}" == reset):
                given = function

    if (given is None):
        raise ValueError(f"{reset} is no function")

    if (not given.needs_lowering):
        raise ValueError(
            f"{MAIN}.{vector} is entered after the platform has started the " +
            "machine, so it is written in portable code"
        )

    if (module not in trees):
        raise ValueError(f"{module} is not built: include the platform's map")

    body:list[ASTFunctionDef] = trees[module].body
    places:list[int] = [
        index for index, function in enumerate(body)
        if (function.name == name)
    ]

    if (len(places) != 1):
        raise ValueError(f"{module} has no {name} for {MAIN} to run")

    made:ASTFunctionDef = copy.deepcopy(given)
    made.name = name
    made.namespace = module
    body[places[0]] = made

    return start


def _check_shape(
    module:str,
    struct:ASTClass,
    entry_class:str,
    vectors:tuple[str, ...],
) -> None:
    """
    Check that `Main` has only what it may.

    Args:
        module: where it is written
        struct: the class
        entry_class: the platform's class
        vectors: the platform's vectors

    Raises:
        ValueError: when it is not shaped as a `Main` is
    """
    parents:list[str] = [
        base.rpartition(SEPARATOR)[2] for base in struct.bases
    ]

    if (entry_class not in parents):
        raise ValueError(
            f"{module}: {MAIN} is written as class {MAIN}({entry_class}), " +
            "for the platform's own"
        )

    if ((len(struct.fields) > 0) or (len(struct.methods) > 0)):
        raise ValueError(
            f"{module}: {MAIN} has no fields and no methods of an instance: " +
            "each of its vectors is a static method"
        )

    for function in struct.static_functions:
        _check_vector(module, function, vectors)


def _check_vector(
    module:str,
    function:ASTFunctionDef,
    vectors:tuple[str, ...],
) -> None:
    """
    Check one static method of `Main`.

    Args:
        module: where it is written
        function: the method
        vectors: the platform's vectors

    Raises:
        ValueError: when it is no vector's, or takes or gives anything
    """
    if (function.name not in vectors):
        raise ValueError(
            f"{module}: {MAIN}.{function.name} is no vector. They are " +
            ", ".join(vectors)
        )

    if ((len(function.parameters) > 0) or (function.result is not None)):
        raise ValueError(
            f"{module}: {MAIN}.{function.name} is entered by the processor, " +
            "which gives it nothing and takes nothing back"
        )


def _idle(statics:Mapping[str, str], entry_class:str) -> str:
    """
    Find the platform's idle handler.

    Args:
        statics: each static function of a class and what was made of it
        entry_class: the platform's class

    Returns:
        the full name of the body

    Raises:
        ValueError: when the entry class has none
    """
    ret:str|None = None
    tail:str = f"{SEPARATOR}{entry_class}{SEPARATOR}{IDLE}"

    for key, name in statics.items():
        if (key.endswith(tail)):
            ret = name

    if (ret is None):
        raise ValueError(f"{entry_class} has no static method {IDLE}")

    return ret
