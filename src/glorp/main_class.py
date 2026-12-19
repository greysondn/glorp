"""
The Main class: where a program of its own says how it is entered.

A platform gives a class that holds what it is entered by (the SNES's is
`SnesEntry`, and its idle handler), and a project writes one class named
`Main` that inherits from it. Each static method of `Main` is named for a
vector of the platform and takes nothing and gives nothing. A vector it does
not name is the platform's idle handler, and one the platform requires has
to be named. See docs/language-todo.md, "Variables, maps and platforms".
"""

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

        idle:str = _idle(statics, entry_class)

        for vector in vectors:
            if (vector not in ret):
                ret[vector] = idle

    return ret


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
