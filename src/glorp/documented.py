"""
Documented: what a project's files say of a game, for a person to read.

It takes no game file and builds nothing, and the files need say neither a
platform nor releases, so a file that only annotates can be read by itself.
The documentation theme writes its API pages from this.
"""

import pathlib
from typing import (
    Any,
    TypedDict,
)

from glorp import (
    annotated,
    fields,
)
from glorp.loader import Loader
from glorp.names import NAMESPACE_MARK


class Place(TypedDict):
    """
    Where something is in one release.

    Keys:
        release: the release, or None when it is the same in all
        address: the address
        bank: the image or bank it is in, or None
        length: how many bytes, or None when nothing says
    """

    release:str|None
    address:int
    bank:str|None
    length:int|None


class Value(TypedDict):
    """
    A field, an argument, a result or a variable.

    Keys:
        name: its name, empty for a result
        type: its type, or None
        doc: what is said of it, or None
        register: the register it is in, or None
        places: where it is, empty for what is not at an address
    """

    name:str
    type:str|None
    doc:str|None
    register:str|None
    places:list[Place]


class Function(TypedDict):
    """
    A function or a method.

    Keys:
        name: its name
        doc: what is said of it, or None
        args: what it takes
        returns: what it gives back, or None
        convention: its calling convention, or None
        places: where it is
    """

    name:str
    doc:str|None
    args:list[Value]
    returns:Value|None
    convention:str|None
    places:list[Place]


class Class(TypedDict):
    """
    A class.

    Keys:
        name: its name
        doc: what is said of it, or None
        extends: its parents, as written
        fields: what it holds
        methods: what it does
    """

    name:str
    doc:str|None
    extends:list[str]
    fields:list[Value]
    methods:list[Function]


class Namespace(TypedDict):
    """
    All that is said under one namespace.

    Keys:
        classes: its classes
        variables: its variables
        functions: its functions that are not methods
    """

    classes:list[Class]
    variables:list[Value]
    functions:list[Function]


def read(path:pathlib.Path) -> dict[str, Namespace]:
    """
    Read what a file, and what it includes, says of a game. What glorp's own
    maps say of the machine is left out.

    Args:
        path: the file

    Returns:
        it by namespace, "" for what has none

    Raises:
        OSError: when a file cannot be read
        ValueError: when one is misshapen
    """
    loader:Loader = Loader(path, is_whole=False)
    ret:dict[str, Namespace] = {}

    def under(namespace:Any) -> Namespace:
        """
        Find a namespace's part, making it if this is the first of it.
        """
        return ret.setdefault(
            str(namespace or ""),
            Namespace(classes=[], variables=[], functions=[]),
        )

    for held in loader.classes.values():
        under(held["namespace"])["classes"].append(_class(held))

    for entry in loader.entries["variables"]:
        block:dict[Any, Any] = fields.mapping(entry["value"], entry["where"])

        if (not entry.get("is_library", False)):
            under(block.get("namespace"))["variables"].append(
                _value(block, entry["where"])
            )

    for entry in loader.entries["functions"]:
        block = fields.mapping(entry["value"], entry["where"])

        # A method is told with its class, not again as a function.
        if (not (entry.get("is_library") or entry.get("is_method"))):
            under(block.get("namespace"))["functions"].append(
                _function(block, entry["where"])
            )

    return ret


def _class(held:annotated.AnnotatedClass) -> Class:
    """
    Read one class.

    Args:
        held: the class

    Returns:
        what is said of it
    """
    block:dict[Any, Any] = held["block"]
    where:str = held["where"]
    ret:Class = Class(
        name=held["name"],
        doc=_doc(block),
        extends=[
            str(each)
            for each in fields.listing(block.get("extends"), where)
        ],
        fields=[
            _value(fields.mapping(each, where), where)
            for each in fields.listing(block.get("fields"), where)
        ],
        methods=[
            _function(fields.mapping(each, where), where)
            for each in fields.listing(block.get("methods"), where)
        ],
    )

    return ret


def _doc(block:dict[Any, Any]) -> str|None:
    """
    Take what is said of an entry, under whichever key says it.

    Args:
        block: the entry

    Returns:
        the text, or None
    """
    ret:str|None = None

    for key in ("doc", "docstring", "description"):
        if (block.get(key) is not None):
            ret = str(block[key]).strip("\n")
            break

    return ret


def _places(block:dict[Any, Any], where:str) -> list[Place]:
    """
    Read where an entry is, in each release that says.

    Args:
        block: the entry
        where: where it was written

    Returns:
        the places
    """
    versions:dict[Any, Any] = {None: {}}
    ret:list[Place] = []

    if (block.get("versions") is not None):
        versions = fields.mapping(block["versions"], where)

    for release, changed in versions.items():
        here:dict[Any, Any] = {**block, **(changed or {})}

        if ("address" in here):
            length:int|None = None

            if (here.get("length") is not None):
                length = fields.number(here["length"], where)

            ret.append(Place(
                release=None if (release is None) else str(release),
                address=fields.number(here["address"], where),
                bank=here.get("bank"),
                length=length,
            ))

    return ret


def _value(block:dict[Any, Any], where:str) -> Value:
    """
    Read a field, an argument, a result or a variable.

    Args:
        block: its entry
        where: where it was written

    Returns:
        what is said of it
    """
    type_:str|None = None

    if (block.get("type") is not None):
        type_ = str(block["type"]).replace(NAMESPACE_MARK, ".")
    elif (block.get("length") is not None):
        signed:str = "Int" if (block.get("format") == "int") else "UInt"
        bits:int = fields.number(block["length"], where) * 8
        type_ = f"{signed}{bits}"

    ret:Value = Value(
        name=str(block.get("name") or ""),
        type=type_,
        doc=_doc(block),
        register=None if (block.get("in") is None) else str(block["in"]),
        places=_places(block, where),
    )

    return ret


def _function(block:dict[Any, Any], where:str) -> Function:
    """
    Read a function or a method.

    Args:
        block: its entry
        where: where it was written

    Returns:
        what is said of it
    """
    returns:Value|None = None

    if (isinstance(block.get("returns"), dict)):
        returns = _value(block["returns"], where)

    ret:Function = Function(
        name=fields.text(fields.needed(block, "name", where), where),
        doc=_doc(block),
        args=[
            _value(fields.mapping(each, where), where)
            for each in fields.listing(block.get("args"), where)
        ],
        returns=returns,
        convention=block.get("convention"),
        places=_places(block, where),
    )

    return ret
