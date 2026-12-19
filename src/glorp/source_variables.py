"""
Variables declared in source: the code that sets what they start with, and
their places in free RAM.
"""

import copy
from collections.abc import Collection, Mapping

from glorp import constants, free_space, names
from glorp.address import Address, AddressRange
from glorp.lexparse.ast import (
    AST,
    ASTAssignment,
    ASTFunctionCall,
    ASTFunctionDef,
    ASTNode,
    ASTReference,
    blocks_of,
)

START_WORD:str = "start_variables"
"""
What is written, as a call, where every variable is to be given what it
starts with.
"""

START_NAME:str = constants.START_NAME
"""
The name of the function that holds what a module's variables start with,
until it is written where it is wanted.
"""


def make_starts(trees:Mapping[str, AST], isa:str) -> None:
    """
    Give each module with variables that start with values a function that
    sets them, so that its values' names are the module's own.

    Args:
        trees: each module's text, read, by its full name; changed where
               they stand
        isa: the machine's main processor
    """
    for module, tree in trees.items():
        starting:list[ASTNode] = [
            ASTAssignment(
                ASTReference(variable.name, 0),
                copy.deepcopy(variable.value),
            )
            for variable in tree.variables
            if (variable.value is not None)
        ]

        if (len(starting) > 0):
            function:ASTFunctionDef = ASTFunctionDef(
                START_NAME, namespace=module, isa=isa,
            )

            for statement in starting:
                function.add_node(statement)

            tree.add_node(function)

def put_starts(trees:Mapping[str, AST]) -> set[str]:
    """
    Write what each module's variables start with in place of each
    `start_variables()`, and take away the functions that held it.

    Args:
        trees: each module's text, resolved and with its constants put in;
               changed where they stand

    Returns:
        the full names of the functions that set the variables
    """
    held:list[ASTNode] = []
    ret:set[str] = set()

    for module in sorted(trees):
        kept:list[ASTFunctionDef] = []

        for function in trees[module].body:
            if (function.name == START_NAME):
                held.extend(function.body)
            else:
                kept.append(function)

        trees[module].body[:] = kept

    for module, tree in trees.items():
        for function in tree.body:
            if (_expand(function.body, held)):
                ret.add(f"{module}{names.SOURCE_MARK}{function.name}")

    return ret

def _expand(block:list[ASTNode], held:list[ASTNode]) -> bool:
    """
    Write out the calls of `start_variables` in one block, and in those
    under it.

    Args:
        block: the statements, changed where they stand
        held: what each call stands for

    Returns:
        True when there was one
    """
    written:list[ASTNode] = []
    ret:bool = False

    for statement in block:
        for under in blocks_of(statement):
            ret = _expand(under, held) or ret

        if (
            (isinstance(statement, ASTFunctionCall)) and
            (statement.name == START_WORD) and
            (len(statement.arguments) == 0)
        ):
            written.extend(copy.deepcopy(held))
            ret = True
        else:
            written.append(statement)

    block[:] = written

    return ret

def named_in(node:object, names_:Collection[str]) -> set[str]:
    """
    List the variables that something in a tree names, as an operand, a value
    or what is assigned to.

    Args:
        node: a node, or a list of them
        names_: every variable's full name

    Returns:
        the full names of those it names, itself or a field of
    """
    ret:set[str] = set()
    waiting:list[object] = [node]

    while (len(waiting) > 0):
        found:object = waiting.pop()

        if (isinstance(found, (list, tuple))):
            waiting.extend(found)
        elif (isinstance(found, ASTNode)):
            if (isinstance(found, ASTReference)):
                ret.update(
                    name for name in names_
                    if (
                        (found.name == name) or
                        (found.name.startswith(name + names.SOURCE_MARK))
                    )
                )

            waiting.extend(vars(found).values())

    return ret

def placed(
    declared:Mapping[str, constants.DeclaredVariable],
    wanted:Collection[str],
    stretches:list[free_space.Free],
) -> dict[str, AddressRange]:
    """
    Give variables places in free RAM, in the order of their names.

    Args:
        declared: every variable, by its full name
        wanted: the full names of those that need a place
        stretches: the free RAM

    Returns:
        where each is, by its full name

    Raises:
        ValueError: when there is not the room for one
    """
    ret:dict[str, AddressRange] = {}
    used:list[int] = [0 for _ in stretches]

    for name in sorted(wanted):
        variable:constants.DeclaredVariable = declared[name]

        for index, stretch in enumerate(stretches):
            start:Address = stretch["span"].start
            offset:int = start.offset + used[index]
            offset += -offset % variable["align"]
            end:int = offset + variable["length"]

            if (
                (stretch["grade"] >= free_space.CODE_NEEDS) and
                (end <= stretch["span"].end)
            ):
                here:Address = start.plus(offset - start.offset)
                ret[name] = AddressRange(here, end)
                used[index] = end - start.offset

                break

        if (name not in ret):
            raise ValueError(
                f"there is no free RAM for {name}, which is " +
                f"{variable['length']} bytes: the map says where it is, as " +
                "a free stretch with ram: true, graded " +
                f"{free_space.CODE_NEEDS.name.lower()} or surer"
            )

    return ret
