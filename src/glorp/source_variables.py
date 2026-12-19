"""
Variables declared in source: the code that sets what they start with, and
their places in free RAM.
"""

import copy
from collections.abc import Collection, Mapping
from fractions import Fraction

from glorp import constants, fields, free_space, names
from glorp.address import Address, AddressRange
from glorp.lexparse.ast import (
    AST,
    ASTAssignment,
    ASTDecimal,
    ASTFunctionCall,
    ASTFunctionDef,
    ASTList,
    ASTNode,
    ASTNumber,
    ASTReference,
    ASTText,
    ASTVariable,
    blocks_of,
    statements_in,
)
from glorp.loader import Entry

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


def take_from_bodies(trees:Mapping[str, AST]) -> None:
    """
    Make each variable declared in a function a variable of its module, named
    by the function and itself, which only that function's text names.

    Args:
        trees: each module's text, read, by its full name; changed where
               they stand

    Raises:
        ValueError: when the function has portable statements, where a local
                    says what it starts with
    """
    for module, tree in trees.items():
        for function in tree.body:
            found:list[ASTVariable] = [
                node for node in statements_in(function.body)
                if (isinstance(node, ASTVariable))
            ]

            if (len(found) == 0):
                continue

            _remove(function.body)

            if (function.needs_lowering):
                raise ValueError(
                    f"{module}: {function.name}: {found[0].name} is given " +
                    "nothing, and a local of portable code starts with a " +
                    "value: only a machine level function declares storage"
                )

            renamed:dict[str, str] = {}

            for variable in found:
                renamed[variable.name] = f"{function.name}__{variable.name}"
                variable.name = renamed[variable.name]
                tree.variables.append(variable)

            _rename(function.body, renamed)

def _remove(block:list[ASTNode]) -> None:
    """
    Take the declarations out of a block and those under it.

    Args:
        block: the statements, changed where they stand
    """
    for statement in block:
        for under in blocks_of(statement):
            _remove(under)

    block[:] = [
        node for node in block if (not isinstance(node, ASTVariable))
    ]

def _rename(node:object, renamed:Mapping[str, str]) -> None:
    """
    Write each name that starts with a declared one as its new name.

    Args:
        node: a node, or a list of them, changed where it stands
        renamed: each old name's new one
    """
    waiting:list[object] = [node]

    while (len(waiting) > 0):
        found:object = waiting.pop()

        if (isinstance(found, (list, tuple))):
            waiting.extend(found)
        elif (isinstance(found, ASTNode)):
            if (isinstance(found, ASTReference)):
                head, mark, rest = found.name.partition(names.SOURCE_MARK)

                if (head in renamed):
                    found.name = renamed[head] + mark + rest

            waiting.extend(vars(found).values())

def patched(
    trees:Mapping[str, AST],
    patches:list[Entry],
) -> list[Entry]:
    """
    Take the patches that are of variables of source, and have each say what
    its variable starts with, in place of what the source says.

    Args:
        trees: each module's text, read, by its full name; changed where
               they stand
        patches: every patch

    Returns:
        the patches that are of something else

    Raises:
        ValueError: when such a patch says more than a name and a value, or
                    two are of one variable
    """
    found:dict[str, ASTVariable] = {
        f"{module}{names.SOURCE_MARK}{variable.name}": variable
        for module, tree in trees.items()
        for variable in tree.variables
    }
    done:set[str] = set()
    ret:list[Entry] = []

    for entry in patches:
        block:object = entry["value"]
        what:object = None

        if (isinstance(block, dict)):
            what = block.get("what")

        if (not isinstance(what, str) or (names.as_source(what) not in found)):
            ret.append(entry)

            continue

        where:str = entry["where"]
        fields.known_keys(block, ("name", "to", "what"), where)
        full:str = names.as_source(what)

        if (full in done):
            raise ValueError(f"{where}: {what} is patched twice")

        done.add(full)
        found[full].value = _written(
            fields.needed(block, "to", where), where,
        )

    return ret

def _written(value:object, where:str) -> ASTNode:
    """
    Make the tree of a value that a patch writes.

    Args:
        value: a number, text, or a list of them
        where: where it was written

    Returns:
        the value as source would have it

    Raises:
        ValueError: when it is none of those
    """
    ret:ASTNode|None = None

    if (isinstance(value, int)):
        ret = ASTNumber(int(value))
    elif (isinstance(value, float)):
        ret = ASTDecimal(Fraction(str(value)))
    elif ((isinstance(value, str)) and (value != "original")):
        ret = ASTText(value)
    elif ((isinstance(value, list)) and (len(value) > 0)):
        ret = ASTList([_written(element, where) for element in value])
    else:
        raise ValueError(
            f"{where}: a variable of source starts with a number, text or a " +
            f"list of them, not {value!r}"
        )

    return ret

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

def _clear_of(
    taken:list[AddressRange],
    start:Address,
    offset:int,
    length:int,
    align:int,
) -> int:
    """
    Move a place on past what is already given, as ranges of different
    kinds may cover the same bytes.

    Args:
        taken: the places given so far
        start: where the range it is in starts
        offset: the first place wanted
        length: how many bytes
        align: what the place is a multiple of

    Returns:
        the first offset at or after it that nothing given is in
    """
    ret:int = offset
    moved:bool = True

    while (moved):
        moved = False

        for each in taken:
            if (
                (each.start.space == start.space) and
                (each.start.bank == start.bank) and
                (each.start.offset < ret + length) and
                (ret < each.end)
            ):
                ret = each.end
                ret += -ret % align
                moved = True

    return ret

def placed(
    declared:Mapping[str, constants.DeclaredVariable],
    wanted:Collection[str],
    stretches:list[free_space.Free],
    ranges:list[tuple[AddressRange, tuple[str, ...]]],
) -> dict[str, AddressRange]:
    """
    Give variables places in RAM, in the order of their names. One that needs
    something goes in a range that the map says provides all of it, and every
    other in free RAM.

    Args:
        declared: every variable, by its full name
        wanted: the full names of those that need a place
        stretches: the free RAM
        ranges: each range of the map, and what it provides

    Returns:
        where each is, by its full name

    Raises:
        ValueError: when there is not the room for one
    """
    ret:dict[str, AddressRange] = {}
    free:list[AddressRange] = [
        stretch["span"] for stretch in stretches
        if (stretch["grade"] >= free_space.CODE_NEEDS)
    ]
    # How much of each is taken, by where it starts.
    used:dict[Address, int] = {}
    # Every place given, as two ranges may share bytes.
    taken:list[AddressRange] = []

    for name in sorted(wanted):
        variable:constants.DeclaredVariable = declared[name]
        needs:set[str] = set(variable["needs"])
        spans:list[AddressRange] = free

        if (len(needs) > 0):
            spans = [
                span for span, provides in ranges
                if (needs <= set(provides))
            ]

        for span in spans:
            start:Address = span.start
            offset:int = start.offset + used.get(start, 0)
            offset += -offset % variable["align"]
            offset = _clear_of(
                taken,
                start,
                offset,
                variable["length"],
                variable["align"],
            )
            end:int = offset + variable["length"]

            if (end <= span.end):
                here:Address = start.plus(offset - start.offset)
                ret[name] = AddressRange(here, end)
                taken.append(ret[name])
                used[start] = end - start.offset

                break

        if ((name not in ret) and (len(needs) > 0)):
            words:str = ", ".join(
                f"\"{word}\"" for word in sorted(needs)
            )

            raise ValueError(
                f"there is no room for {name}, which is " +
                f"{variable['length']} bytes and needs {words}: the map " +
                "says where that is, as a variable of type " +
                f"Annotated(UInt8[n], {words})"
            )

        if (name not in ret):
            raise ValueError(
                f"there is no free RAM for {name}, which is " +
                f"{variable['length']} bytes: the map says where it is, as " +
                "a free stretch with ram: true, graded " +
                f"{free_space.CODE_NEEDS.name.lower()} or surer"
            )

    return ret
