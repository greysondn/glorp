"""
Annotated classes: classes written in the project's files, and their docs.

A class under `classes` says what a game's structure holds and which of its
functions are the class's methods. It is made into ordinary glorp source, a
module named by its namespace, so that a variable typed with it has fields
and methods like any other instance. Each method is also a function of the
map, at its address, and the method in the module calls it. See
docs/reference/files/classes.md.
"""

import pathlib
import re
from typing import (
    Any,
    TypedDict,
)

from glorp import (
    fields,
    primitives,
)
from glorp.names import NAMESPACE_MARK
from glorp.portable import integers

CLASS_KEYS:tuple[str, ...] = (
    "doc",
    "extends",
    "fields",
    "methods",
    "name",
    "namespace",
)
"""
A class's keys.
"""

FIELD_KEYS:tuple[str, ...] = (
    "doc",
    "name",
    "pack_into",
    "reserved",
    "type",
)
"""
A field's keys.
"""

SELF_ARGUMENT:str = "self"
"""
The argument that says a method is of an instance, and not of its class.
"""

POINTER:re.Pattern[str] = re.compile(r"Pointer\[(.+)\]")
"""
A pointer's type, with what it points at.
"""

ARRAY:re.Pattern[str] = re.compile(r"(.+?)((?:\[\d+\])*)")
"""
A type, apart from the lengths after it.
"""

PAD:re.Pattern[str] = re.compile(r"Pad\((\d+)\)")
"""
Bytes that hold nothing, and how many.
"""

QUOTES:str = '"""'
"""
What opens and closes a doc comment.
"""


class AnnotatedClass(TypedDict):
    """
    One class as it was written.

    Keys:
        namespace: the namespace it is in
        name: its name
        block: its entry
        where: where it was written
    """

    namespace:str
    name:str
    block:dict[Any, Any]
    where:str


def classes_in(entries:list[Any]) -> dict[str, AnnotatedClass]:
    """
    Read the classes of a project.

    Args:
        entries: the entries under `classes`

    Returns:
        each by its full name, as source writes it

    Raises:
        ValueError: when one is misshapen, or two take one name
    """
    ret:dict[str, AnnotatedClass] = {}

    for entry in entries:
        where:str = entry["where"]
        block:dict[Any, Any] = fields.mapping(entry["value"], where)
        fields.known_keys(block, CLASS_KEYS, where)
        name:str = fields.text(fields.needed(block, "name", where), where)

        if (block.get("namespace") is None):
            raise ValueError(
                f"{where}: a class needs a namespace, here or in meta"
            )

        namespace:str = fields.text(block["namespace"], where)
        full:str = f"{namespace}.{name}"

        if (full in ret):
            raise ValueError(f"{where}: {full} is written twice")

        ret[full] = AnnotatedClass(
            namespace=namespace,
            name=name,
            block=block,
            where=f"{where} ({name})",
        )

    return ret


def full_name(written:str, namespace:str, classes:dict) -> str|None:
    """
    Find the class a name stands for.

    Args:
        written: the name, with "." or "::", or with no namespace
        namespace: the namespace of what names it
        classes: every class, by its full name

    Returns:
        its full name, or None when no class has it
    """
    ret:str|None = written.replace(NAMESPACE_MARK, ".")

    if (ret not in classes):
        ret = f"{namespace}.{ret}"

    if (ret not in classes):
        ret = None

    return ret


def in_source(written:str, namespace:str, classes:dict) -> str:
    """
    Write a type as a module writes it, with each class's name in full.

    Args:
        written: the type as the data wrote it
        namespace: the namespace of what wrote it
        classes: every class

    Returns:
        the type; a pointer at a class is a reference to it
    """
    pointed:re.Match[str]|None = POINTER.fullmatch(written)
    named:str = written if (pointed is None) else pointed.group(1)
    element:str
    lengths:str
    element, lengths = ARRAY.fullmatch(named).groups()
    found:str|None = full_name(element, namespace, classes)

    if (found is not None):
        element = found

    ret:str = element.replace(NAMESPACE_MARK, ".") + lengths

    if (pointed is not None):
        ret = f"&{ret}" if (found is not None) else f"Pointer[{ret}]"

    return ret


def size_of(
    written:str,
    namespace:str,
    classes:dict,
    where:str,
    seen:tuple[str, ...]=(),
) -> int:
    """
    Say how many bytes a type takes.

    Args:
        written: the type
        namespace: the namespace of what wrote it
        classes: every class
        where: where it was written
        seen: the classes this is a part of

    Returns:
        the bytes

    Raises:
        ValueError: when it cannot be told
    """
    element:str
    lengths:str
    element, lengths = ARRAY.fullmatch(written).groups()
    pad:re.Match[str]|None = PAD.fullmatch(element)
    found:str|None = full_name(element, namespace, classes)
    ret:int = 0

    if (pad is not None):
        ret = int(pad.group(1))
    elif (found is not None):
        if (found in seen):
            raise ValueError(f"{where}: {found} holds itself")

        held:AnnotatedClass = classes[found]
        inside:tuple[str, ...] = (*seen, found)

        for parent in fields.listing(held["block"].get("extends"), where):
            ret += size_of(
                fields.text(parent, where),
                held["namespace"],
                classes,
                where,
                inside,
            )

        for field in fields.listing(held["block"].get("fields"), where):
            # What is packed into a parent's pad adds nothing.
            if (field.get("pack_into") is None):
                ret += size_of(
                    fields.text(fields.needed(field, "type", where), where),
                    held["namespace"],
                    classes,
                    where,
                    inside,
                )
    else:
        try:
            ret = primitives.byte_count(integers.integer_holding(element))
        except (KeyError, ValueError) as error:
            raise ValueError(
                f"{where}: how big {element} is cannot be told, so say a " +
                "length"
            ) from error

    for length in re.findall(r"\d+", lengths):
        ret *= int(length)

    return ret


def number_format(written:str) -> str|None:
    """
    Say how a variable of one number is read.

    Args:
        written: its type

    Returns:
        "uint" or "int", or None when the type is not one number
    """
    ret:str|None = None

    if (integers.integer_holding(written) in integers.INTEGER_TYPES):
        ret = "int" if (written.startswith("Int")) else "uint"

    return ret


def ancestors(classes:dict[str, AnnotatedClass]) -> dict[str, tuple]:
    """
    List, for each class, the classes whose fields are at its start: its
    first parent, that one's first parent, and so on.

    Args:
        classes: every class

    Returns:
        them, by the class's full name
    """
    ret:dict[str, tuple] = {}

    for full, held in classes.items():
        chain:list[str] = []
        current:AnnotatedClass = held

        while (True):
            parents:list[Any] = fields.listing(
                current["block"].get("extends"), current["where"],
            )

            if (len(parents) == 0):
                break

            found:str|None = full_name(
                fields.text(parents[0], current["where"]),
                current["namespace"],
                classes,
            )

            if ((found is None) or (found in chain)):
                break

            chain.append(found)
            current = classes[found]

        ret[full] = tuple(chain)

    return ret


def method_entries(classes:dict[str, AnnotatedClass]) -> list[dict]:
    """
    Make a function of the map of each method that has an address.

    Args:
        classes: every class

    Returns:
        the entries, each with where it was written
    """
    ret:list[dict] = []

    for full, held in classes.items():
        for method in fields.listing(
            held["block"].get("methods"),
            held["where"],
        ):
            where:str = f"{held['where']}, methods"
            block:dict[Any, Any] = dict(fields.mapping(method, where))

            if (("address" not in block) and ("versions" not in block)):
                continue

            name:str = fields.text(fields.needed(block, "name", where), where)
            block["name"] = f"{held['name']}_{name}"
            block["namespace"] = held["namespace"]
            block["args"] = _arguments(block, held, full, classes, where)
            ret.append({"value": block, "where": f"{where} ({name})"})

    return ret


def arguments_in_source(
    block:dict[Any, Any],
    namespace:str,
    classes:dict,
    where:str,
) -> None:
    """
    Write the types of a function's arguments and result as a module does.

    Args:
        block: the function's entry, which is changed
        namespace: its namespace
        classes: every class
        where: where it was written
    """
    for key in ("args", "returns"):
        value:Any = block.get(key)

        if (value is None):
            continue

        listed:list[Any] = value if (key == "args") else [value]
        made:list[Any] = []

        for each in listed:
            if (isinstance(each, dict) and ("type" in each)):
                each = dict(each)
                each["type"] = in_source(
                    fields.text(each["type"], where), namespace, classes,
                )

            made.append(each)

        block[key] = made if (key == "args") else made[0]


def _arguments(
    block:dict[Any, Any],
    held:AnnotatedClass,
    full:str,
    classes:dict,
    where:str,
) -> list[Any]:
    """
    Write a method's arguments as its function takes them, with `self` as a
    reference to the class.

    Args:
        block: the method's entry
        held: its class
        full: the class's full name
        classes: every class
        where: where it was written

    Returns:
        the arguments
    """
    ret:list[Any] = []

    for each in fields.listing(block.get("args"), where):
        each = dict(fields.mapping(each, where))

        if (each.get("name") == SELF_ARGUMENT):
            each["type"] = f"&{full}"
        elif ("type" in each):
            each["type"] = in_source(
                fields.text(each["type"], where), held["namespace"], classes,
            )

        ret.append(each)

    return ret


def modules(classes:dict[str, AnnotatedClass]) -> dict[str, str]:
    """
    Write the classes as glorp source, a module for each namespace.

    Args:
        classes: every class

    Returns:
        each module's text by its name

    Raises:
        ValueError: when a doc cannot be a doc comment
    """
    by_namespace:dict[str, list[AnnotatedClass]] = {}

    for held in classes.values():
        by_namespace.setdefault(held["namespace"], []).append(held)

    ret:dict[str, str] = {}

    for namespace, held_here in by_namespace.items():
        imported:set[str] = {namespace}
        written:list[str] = []

        for held in held_here:
            written.extend(_class_text(held, classes, imported))
            written.append("")

        head:list[str] = [f"import {name}" for name in sorted(imported)]
        ret[namespace] = "\n".join([*head, "", *written])

    return ret


def _class_text(
    held:AnnotatedClass,
    classes:dict,
    imported:set[str],
) -> list[str]:
    """
    Write one class.

    Args:
        held: the class
        classes: every class
        imported: the modules its module needs, which is added to

    Returns:
        its lines
    """
    namespace:str = held["namespace"]
    block:dict[Any, Any] = held["block"]
    where:str = held["where"]
    parents:list[str] = []

    def local(written:str) -> str:
        """
        Write a type as this module writes it, noting what it imports.
        """
        element:str = ARRAY.fullmatch(written).group(1)
        found:str|None = full_name(element, namespace, classes)
        ret:str = written

        if (found is not None):
            owner:str = classes[found]["namespace"]
            imported.add(owner)
            name:str = classes[found]["name"]

            if (owner != namespace):
                name = found

            ret = name + written[len(element):]

        return ret

    for parent in fields.listing(block.get("extends"), where):
        parents.append(local(fields.text(parent, where)))

    heading:str = f"class {held['name']}:"

    if (len(parents) > 0):
        heading = f"class {held['name']}({', '.join(parents)}):"

    body:list[str] = _doc(block.get("doc"), "    ", where)

    for field in fields.listing(block.get("fields"), where):
        fields.known_keys(fields.mapping(field, where), FIELD_KEYS, where)
        name:str = fields.text(fields.needed(field, "name", where), where)
        type_:str = fields.text(fields.needed(field, "type", where), where)

        if (field.get("pack_into") is not None):
            packed:str = fields.text(field["pack_into"], where)
            body.append(f"    @pack_into({packed})")

        if (field.get("reserved") is not None):
            if (fields.flag(field["reserved"], where)):
                body.append("    @reserved")

        body.append(f"    {name}:{local(type_)}")
        body.extend(_doc(field.get("doc"), "    ", where))

    for method in fields.listing(block.get("methods"), where):
        body.extend(_method_text(method, held, local))

    if (len(body) == 0):
        body.append("    pass")

    ret:list[str] = [heading, *body]

    return ret


def _method_text(method:dict, held:AnnotatedClass, local:Any) -> list[str]:
    """
    Write a method that calls the game's function.

    One with no address, or with an argument of no type, is left out: it is
    documented and cannot be called.

    Args:
        method: its entry
        held: its class
        local: writes a type as the module does

    Returns:
        its lines
    """
    where:str = held["where"]
    name:str = fields.text(fields.needed(method, "name", where), where)
    listed:list[Any] = fields.listing(method.get("args"), where)
    result:Any = method.get("returns")
    placed:bool = (("address" in method) or ("versions" in method))
    typed:bool = all(
        ((each.get("name") == SELF_ARGUMENT) or ("type" in each))
        for each in listed
    )

    if (not (placed and typed)):
        return []

    takes:list[str] = []
    given:list[str] = []
    is_static:bool = True

    for each in listed:
        argument:str = fields.text(fields.needed(each, "name", where), where)

        if (argument == SELF_ARGUMENT):
            takes.append(argument)
            given.append(f"&{argument}")
            is_static = False
        else:
            takes.append(f"{argument}:{_pointed(each['type'], local)}")
            given.append(argument)

    called:str = (
        f"{held['namespace']}.{held['name']}_{name}({', '.join(given)})"
    )
    heading:str = f"def {name}({', '.join(takes)}):"

    if (isinstance(result, dict) and ("type" in result)):
        heading = (
            f"def {name}({', '.join(takes)}) -> " +
            f"{_pointed(result['type'], local)}:"
        )
        called = f"return {called}"

    ret:list[str] = [""]

    if (is_static):
        ret.append("    @static")

    ret.append(f"    {heading}")
    ret.extend(_doc(method.get("doc"), "        ", where))
    ret.append(f"        {called}")

    return ret


def _pointed(written:str, local:Any) -> str:
    """
    Write an argument's type in a method.

    Args:
        written: the type
        local: writes a type as the module does

    Returns:
        it, with a pointer at a class as a reference
    """
    pointed:re.Match[str]|None = POINTER.fullmatch(written)
    ret:str = written

    if (pointed is None):
        ret = local(written)
    else:
        ret = f"&{local(pointed.group(1))}"

    return ret


def _doc(value:Any, indent:str, where:str) -> list[str]:
    """
    Write a doc comment.

    Args:
        value: the doc, or None
        indent: what each line starts with
        where: where it was written

    Returns:
        its lines, none when there is no doc

    Raises:
        ValueError: when it holds what a doc comment cannot
    """
    ret:list[str] = []

    if (value is not None):
        text:str = fields.text(value, where).strip("\n")

        if ((QUOTES in text) or ("\\" in text)):
            raise ValueError(
                f"{where}: a doc cannot hold a backslash or three quotes"
            )

        ret.append(f"{indent}{QUOTES}")
        ret.extend(
            (f"{indent}{line}" if line.strip() else "")
            for line in text.split("\n")
        )
        ret.append(f"{indent}{QUOTES}")

    return ret
