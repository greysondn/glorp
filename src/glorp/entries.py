"""
Entries: one thing in a data file, read for one release.

What an entry says by itself is read here. What entries say about each
other is glorp.project's.
"""

import re
from collections.abc import (
    Collection,
    Mapping,
)
from typing import (
    Any,
    Optional,
    TypedDict,
)

from glorp import (
    fields,
    free_space,
    names,
    values,
)
from glorp.address import (
    Address,
    AddressRange,
    image_of,
)
from glorp.contract import Platform
from glorp.lexparse.ast import ANNOTATED_WORD, array_parts
from glorp.loader import Entry

PLACE_KEYS:tuple[str, ...] = (
    "address",
    "bank",
    "domain",
    "space",
    "versions",
)
"""
The keys that say where an entry is.
"""

VARIABLE_KEYS:tuple[str, ...] = (
    *PLACE_KEYS,
    "aliases",
    "byte_order",
    "default",
    "description",
    "doc",
    "format",
    "guards",
    "length",
    "name",
    "namespace",
    "readonly",
    "symbol",
    "type",
    "values",
)
"""
A variable's keys. Maps have others, which are only warned about.
"""

FUNCTION_KEYS:tuple[str, ...] = (
    *PLACE_KEYS,
    "action",
    "args",
    "convention",
    "description",
    "doc",
    "docstring",
    "equivalent_to",
    "fingerprint",
    "fixed_entry",
    "isa",
    "length",
    "machine_specific",
    "name",
    "namespace",
    "returns",
    "symbol",
)
"""
A function's keys.
"""

STRETCH_KEYS:tuple[str, ...] = (
    "bank",
    "domain",
    "end",
    "evidence",
    "grade",
    "name",
    "space",
    "start",
    "versions",
)
"""
The keys of a labeled or free stretch.
"""

ANNOTATION_KEYS:dict[str, tuple[str, ...]] = {
    "accounted":   ("label",),
    "entry_state": ("state",),
    "inline_data": ("length",),
    "inner_entry": ("name", "namespace", "symbol"),
    "jump_table":  ("count", "entry_size", "owner"),
    "no_return":   (),
    "pointer":     ("length",),
    "processor":   ("isa", "length"),
    "register":    ("device",),
    "timing":      ("checkpoints", "original_cycles"),
    "watched":     ("label", "length"),
}
"""
Each kind of annotation, and the keys that only it has.
"""

ACTIONS:tuple[str, ...] = ("use", "copy", "replace")
"""
The three actions.
"""

NEVER_WRITTEN:dict[str, str] = {"type": "never"}
"""
The guard that readonly stands for.
"""


ANNOTATED:re.Pattern[str] = re.compile(
    ANNOTATED_WORD +
    r"\(\s*([^,]+?)\s*,\s*(\"[^\"]*\"(?:\s*,\s*\"[^\"]*\")*)\s*\)"
)
"""
The type of a variable that is a range: its own type, then what it provides.
"""

class Function(TypedDict):
    """
    A function's entry, for one release.

    Keys:
        name: namespace::name, as data writes it
        symbol: its full name in source
        found: where the game has it, or None if it has not
        fixed_entry: whether its entry must stay put
        action: use, copy or replace
        body: the body that replaces it, in source's dots, or None
        copy_to: where a copy of it goes, or None
        args: its arguments as written, or None if it does not say
        returns: what it gives back as written, or None if it does not say
        convention: its calling convention, or None for the usual one
        where: where it was written
    """

    name:str
    symbol:str
    found:AddressRange|None
    fixed_entry:bool
    action:str
    body:str|None
    copy_to:Address|None
    args:list[Any]|None
    returns:Any
    convention:str|None
    where:str


class Annotation(TypedDict):
    """
    Something a person asserts about some bytes.

    Keys:
        kind: what is asserted
        span: where
        symbol: its name in source, or None
        owner: the function a jump table belongs to, or None
        count: how many entries a jump table has, or 0
        state: the facts an entry_state gives, or None
        label: what a watched range is called, what an account says, or
               whose processor's a processor range is, or None
        where: where it was written
    """

    kind:str
    span:AddressRange
    symbol:str|None
    owner:str|None
    count:int
    state:dict[Any, Any]|None
    label:str|None
    where:str


class Stretch(TypedDict):
    """
    A stretch that is labeled.

    Keys:
        span: where it is
        name: what is there
        where: where it was written
    """

    span:AddressRange
    name:str
    where:str


class Reader:
    """
    Reads entries for one release of a game.
    """

    def __init__(
        self,
        platform:Platform,
        release:str,
        releases:Collection[str],
        defaults:dict[str, Any],
        machines:Optional[Mapping[str, Platform]]=None,
    ) -> None:
        """
        Make a reader.

        Args:
            platform: the machine the build is for
            release: the release
            releases: all the game has
            defaults: meta's defaults
            machines: the machine of each image of another, as the project
                      learns them, or None for none
        """
        self._platform:Platform = platform
        self._machines:Mapping[str, Platform] = {}

        if (machines is not None):
            self._machines = machines
        self._release:str = release
        self._releases:Collection[str] = releases
        self._defaults:dict[str, Any] = defaults

    def for_release(
        self,
        entry:Entry,
        is_placed:bool=True,
    ) -> dict[Any, Any]|None:
        """
        Lay the release's version of an entry over it.

        Args:
            entry: the entry
            is_placed: whether it has an address

        Returns:
            the entry for this release, or None if it has none

        Raises:
            ValueError: when it leaves the release to be guessed
        """
        where:str = entry["where"]
        block:dict[Any, Any] = fields.mapping(entry["value"], where)
        ret:dict[Any, Any]|None = None

        if (block.get("versions") is not None):
            versions:dict[Any, Any] = fields.mapping(block["versions"], where)
            fields.known_keys(versions, self._releases, f"{where}, versions")

            if (self._release in versions):
                ret = dict(block)
                del ret["versions"]

                if (versions[self._release] is not None):
                    ret.update(fields.mapping(
                        versions[self._release],
                        f"{where}, {self._release}",
                    ))
        else:
            # Every address is wrong on another revision.
            if ((is_placed) and (len(self._releases) > 1)):
                raise ValueError(
                    f"{where}: the game has more than one release, so " +
                    "this has to say which it is for, under versions"
                )

            ret = block

        return ret

    def variable(
        self,
        entry:Entry,
        is_of_one_release:bool=True,
    ) -> values.Variable|None:
        """
        Read a variable.

        Args:
            entry: the entry
            is_of_one_release: False for what is the same in every release,
                               as a machine's registers are

        Returns:
            it, or None if this release has not got it

        Raises:
            ValueError: when it is misshapen, or is a function
        """
        ret:values.Variable|None = None
        block:dict[Any, Any]|None = self.for_release(
            entry,
            is_of_one_release,
        )
        where:str = entry["where"]

        if (block is not None):
            if (("action" in block) or ("args" in block)):
                raise ValueError(f"{where}: this belongs under functions")

            if ("guard" in block):
                raise ValueError(f"{where}: a variable's key is guards")

            name:str = fields.text(fields.needed(block, "name", where), where)
            byte_order:str = fields.text(
                self._or_default(
                    block,
                    "byte_order",
                    self._platform.instruction_set.byte_order,
                ),
                where,
            )

            if (byte_order not in ("little", "big")):
                raise ValueError(f"{where}: {byte_order!r} is no byte order")

            ret = values.Variable(
                name=name,
                symbol=_symbol(block, name, where),
                span=self._sized(
                    block,
                    fields.number(
                        fields.needed(block, "length", where),
                        where,
                    ),
                    where,
                ),
                format=fields.text(
                    self._or_default(block, "format", "uint"),
                    where,
                ),
                byte_order=byte_order,
                values=values.named_values(
                    block.get("values"),
                    f"{where}, values",
                ),
                guards=_guards(block, where),
                where=where,
                type=self._struct_of(block, where),
            )
            annotated:re.Match[str]|None = ANNOTATED.fullmatch(
                ret["type"] or "",
            )

            if (
                (annotated is None) and
                ((ret["type"] or "").startswith(ANNOTATED_WORD))
            ):
                raise ValueError(
                    f"{where}: write a type and then strings, as " +
                    "Annotated(UInt8[256], \"zero_page\")"
                )

            if (annotated is not None):
                ret["type"] = annotated.group(1)
                ret["provides"] = tuple(
                    re.findall(r"\"([^\"]*)\"", annotated.group(2))
                )

                if (array_parts(ret["type"]) is None):
                    raise ValueError(
                        f"{where}: a range is an array, as " +
                        "Annotated(UInt8[256], \"zero_page\")"
                    )

        return ret

    def _struct_of(self, block:dict[Any, Any], where:str) -> str|None:
        """
        Read the struct a variable is an instance of.

        Args:
            block: the entry
            where: where it was written

        Returns:
            its name as the map wrote it, or None for none

        Raises:
            ValueError: when it is not text
        """
        ret:str|None = None

        if ("type" in block):
            ret = fields.text(block["type"], where)

        return ret

    def function(self, entry:Entry) -> Function|None:
        """
        Read a function's entry.

        Args:
            entry: the entry

        Returns:
            it, or None if this release has not got it

        Raises:
            NotImplementedError: for a processor that is not built
            ValueError: when it is misshapen
        """
        raw:dict[Any, Any] = fields.mapping(entry["value"], entry["where"])
        block:dict[Any, Any]|None = self.for_release(
            entry,
            ("address" in raw),
        )
        ret:Function|None = None
        where:str = entry["where"]

        if (block is not None):
            fields.known_keys(block, FUNCTION_KEYS, where)
            self._check_isa(block, where)
            name:str = fields.text(fields.needed(block, "name", where), where)
            found:AddressRange|None = None
            fixed_entry:bool = True
            listed:list[Any]|None = None
            convention:str|None = None

            # What each of them holds is read when a body needs its types.
            if (block.get("args") is not None):
                listed = fields.listing(block["args"], f"{where}, args")

            if (block.get("convention") is not None):
                convention = fields.text(block["convention"], where)

            if ("address" in block):
                found = self._sized(
                    block,
                    fields.number(
                        fields.needed(block, "length", where),
                        where,
                    ),
                    where,
                )

            if ("fixed_entry" in block):
                fixed_entry = fields.flag(block["fixed_entry"], where)

            action, body, copy_to = _action(block, where)

            if ((action != "use") and (found is None)):
                raise ValueError(
                    f"{where}: to {action} it needs an address and a length"
                )

            ret = Function(
                name=_data_name(block, name, where),
                symbol=_symbol(block, name, where),
                found=found,
                fixed_entry=fixed_entry,
                action=action,
                body=body,
                copy_to=self._copied_to(copy_to, found),
                args=listed,
                returns=block.get("returns"),
                convention=convention,
                where=where,
                registers=_registers(listed, where),
                answer=_answer(block.get("returns"), where),
            )

        return ret

    def annotation(self, entry:Entry) -> Annotation|None:
        """
        Read an annotation.

        Args:
            entry: the entry

        Returns:
            it, or None if this release has not got it

        Raises:
            NotImplementedError: for a jump table that is not built
            ValueError: when it is misshapen
        """
        ret:Annotation|None = None
        block:dict[Any, Any]|None = self.for_release(entry)
        where:str = entry["where"]

        if (block is not None):
            kind:str = fields.text(fields.needed(block, "kind", where), where)

            if (kind not in ANNOTATION_KEYS):
                raise ValueError(
                    f"{where}: {kind!r} is no kind. They are " +
                    ", ".join(ANNOTATION_KEYS)
                )

            fields.known_keys(
                block,
                (*PLACE_KEYS, "kind", *ANNOTATION_KEYS[kind]),
                where,
            )
            symbol:str|None = None
            owner:str|None = None
            count:int = 0
            state:dict[Any, Any]|None = None

            if (kind == "entry_state"):
                state = fields.mapping(
                    fields.needed(block, "state", where),
                    f"{where}, state",
                )

            if ("name" in block):
                symbol = _symbol(
                    block,
                    fields.text(block["name"], where),
                    where,
                )

            if ("owner" in block):
                owner = names.as_source(fields.text(block["owner"], where))

            if ("count" in block):
                count = fields.number(block["count"], where)

            label:str|None = None

            if ("label" in block):
                label = fields.text(block["label"], where)

            # Another processor's range is labelled with that processor.
            if (kind == "processor"):
                label = fields.text(fields.needed(block, "isa", where), where)

            ret = Annotation(
                kind=kind,
                span=self._sized(
                    block,
                    self._annotated_length(block, kind, where),
                    where,
                ),
                symbol=symbol,
                owner=owner,
                count=count,
                state=state,
                label=label,
                where=where,
            )

        return ret

    def labeled(self, entry:Entry) -> Stretch|None:
        """
        Read a labeled stretch.

        Args:
            entry: the entry

        Returns:
            it, or None if this release has not got it
        """
        ret:Stretch|None = None
        block:dict[Any, Any]|None = self.for_release(entry)
        where:str = entry["where"]

        if (block is not None):
            fields.known_keys(block, STRETCH_KEYS, where)

            ret = Stretch(
                span=self.bounded(block, where),
                name=str(block.get("name", where)),
                where=where,
            )

        return ret

    def free(self, entry:Entry) -> free_space.Free|None:
        """
        Read a stretch that is claimed free.

        Args:
            entry: the entry

        Returns:
            it, or None if this release has not got it
        """
        ret:free_space.Free|None = None
        block:dict[Any, Any]|None = self.for_release(entry)
        where:str = entry["where"]

        if (block is not None):
            fields.known_keys(block, (*STRETCH_KEYS, "ram"), where)
            grade:free_space.Grade = free_space.Grade.DOUBTFUL

            # Leaving it out can never make space safer.
            if ("grade" in block):
                grade = free_space.grade_named(
                    fields.text(block["grade"], where),
                    where,
                )

            ret = free_space.Free(
                span=self.bounded(block, where),
                grade=grade,
                where=where,
            )

            if (block.get("ram", False)):
                ret["ram"] = True

        return ret

    def bounded(
        self,
        block:dict[Any, Any],
        where:str,
        bank:Optional[str]=None,
    ) -> AddressRange:
        """
        Read a range that is written as a start and an end.

        Args:
            block: what has them
            where: where it was written
            bank: the bank it is, when it does not say it itself

        Returns:
            the range

        Raises:
            ValueError: when the end is not after the start
        """
        first:int = fields.number(fields.needed(block, "start", where), where)
        end:int = fields.number(fields.needed(block, "end", where), where)

        if (end <= first):
            raise ValueError(
                f"{where}: the end {end:#x} is not after the start " +
                f"{first:#x}. An end is one past the last"
            )

        start:Address = self._address(block, first, where, bank)
        ret:AddressRange = AddressRange(start, start.offset + (end - first))

        return ret

    def _sized(
        self,
        block:dict[Any, Any],
        length:int,
        where:str,
    ) -> AddressRange:
        """
        Read a range that is written as an address and a length.

        Args:
            block: what has the address
            length: the length
            where: where it was written

        Returns:
            the range

        Raises:
            ValueError: when there is nothing in it
        """
        if (length <= 0):
            raise ValueError(f"{where}: a length has to be above zero")

        first:int = fields.number(
            fields.needed(block, "address", where),
            where,
        )
        start:Address = self._address(block, first, where)

        # The last byte has to be an address as much as the first.
        self._address(block, first + length - 1, where)
        ret:AddressRange = AddressRange(start, start.offset + length)

        return ret

    def _address(
        self,
        block:dict[Any, Any],
        number:int,
        where:str,
        bank:Optional[str]=None,
    ) -> Address:
        """
        Read an address as the machine has it.

        Args:
            block: what may say its space and bank
            number: the number
            where: where it was written
            bank: the bank, when the block does not say it

        Returns:
            the address
        """
        space:str|None = None
        inside:str|None = bank
        written:Any = block.get("space", block.get("domain"))

        if (written is not None):
            space = fields.text(written, where)

        if (block.get("bank") is not None):
            inside = fields.text(block["bank"], where)

        # The machine does not know which entry it was.
        try:
            ret:Address = self._machine_of(inside).address(
                number,
                space,
                inside,
            )
        except ValueError as error:
            raise ValueError(f"{where}: {error}") from error

        return ret

    def _copied_to(
        self,
        number:int|None,
        found:AddressRange|None,
    ) -> Address|None:
        """
        Place where a copy of a function goes, in its own image.

        Args:
            number: where, as written, or None
            found: where the function is

        Returns:
            the place, or None
        """
        ret:Address|None = None

        if ((number is not None) and (found is not None)):
            ret = self._machine_of(found.start.bank).address(
                number,
                bank=found.start.bank,
            )

        return ret

    def _machine_of(self, bank:str|None) -> Platform:
        """
        Say which machine reads a bank's addresses.

        Args:
            bank: the bank, or None

        Returns:
            an image's machine when it is another's, else the build's
        """
        ret:Platform = self._platform
        image_name:str|None = image_of(bank, self._machines)

        if (image_name is not None):
            ret = self._machines[image_name]

        return ret

    def _annotated_length(
        self,
        block:dict[Any, Any],
        kind:str,
        where:str,
    ) -> int:
        """
        Say how many bytes an annotation is about.

        Args:
            block: the annotation
            kind: its kind
            where: where it was written

        Returns:
            how many

        Raises:
            NotImplementedError: for a jump table that is not built
        """
        ret:int = 1
        bank:Any = block.get("bank")
        machine:Platform = self._platform

        # An image of another machine has its own width of address.
        if (isinstance(bank, str)):
            machine = self._machine_of(bank)

        if (kind == "jump_table"):
            width:int = machine.pointer_bytes
            size:int = width

            if ("entry_size" in block):
                size = fields.number(block["entry_size"], where)

            if (size != width):
                raise NotImplementedError(
                    f"{where}: only jump tables of {width} byte addresses " +
                    "can be read yet"
                )

            ret = size * fields.number(
                fields.needed(block, "count", where),
                where,
            )
        elif (kind in ("inline_data", "watched", "processor")):
            ret = fields.number(fields.needed(block, "length", where), where)
        elif (kind == "pointer"):
            ret = machine.pointer_bytes

            if ("length" in block):
                ret = fields.number(block["length"], where)

            if (ret != machine.pointer_bytes):
                raise NotImplementedError(
                    f"{where}: only pointers of " +
                    f"{machine.pointer_bytes} bytes, the whole " +
                    "address, can be read yet"
                )
        else:
            ret = 1

        return ret

    def _or_default(
        self,
        block:dict[Any, Any],
        key:str,
        otherwise:str,
    ) -> Any:
        """
        Take what an entry says, or what meta's defaults do.

        Args:
            block: the entry
            key: the key
            otherwise: what it is when neither says

        Returns:
            the value
        """
        ret:Any = block.get(key, self._defaults.get(key, otherwise))

        return ret

    def _check_isa(self, block:dict[Any, Any], where:str) -> None:
        """
        Refuse a processor this machine's package has not built.

        Args:
            block: a function's entry
            where: where it was written

        Raises:
            NotImplementedError: when it is another
        """
        bank:Any = block.get("bank")
        main:str = self._platform.instruction_set.name

        # An image of another machine is that machine's code.
        if (isinstance(bank, str)):
            image_name:str|None = image_of(bank, self._machines)

            if (image_name is not None):
                main = self._machines[image_name].instruction_set.name

        isa:Any = block.get("isa", main)

        if (isa != main):
            raise NotImplementedError(
                f"{where}: {isa!r} is not built for this machine, which " +
                f"has {main}"
            )

def _symbol(block:dict[Any, Any], name:str, where:str) -> str:
    """
    Work out an entry's full name in source.

    Args:
        block: the entry
        name: its name
        where: where it was written

    Returns:
        the full name

    Raises:
        ValueError: when a symbol given is not a name
    """
    short:str = names.symbol_for(name)
    namespace:str = ""

    if (block.get("symbol") is not None):
        short = fields.text(block["symbol"], where)

        if (names.symbol_for(short) != short):
            raise ValueError(f"{where}: the symbol {short!r} is not a name")

    if (block.get("namespace") is not None):
        namespace = fields.text(block["namespace"], where)

    ret:str = names.qualified(namespace, short)

    return ret

def _registers(listed:list[Any]|None, where:str) -> list[str|None]|None:
    """
    Take the register each argument is said to be in.

    Args:
        listed: the arguments, or None
        where: where they were written

    Returns:
        a register or None for each, or None when none says
    """
    ret:list[str|None]|None = None

    if (listed is not None):
        found:list[str|None] = [
            (fields.text(each["in"], where).lower()
             if (isinstance(each, dict) and ("in" in each)) else None)
            for each in listed
        ]

        if (any(each is not None for each in found)):
            ret = found

    return ret

def _answer(returns:Any, where:str) -> str|None:
    """
    Take the register a result is said to be in.

    Args:
        returns: what is said of the result
        where: where it was written

    Returns:
        the register, or None
    """
    ret:str|None = None

    if (isinstance(returns, dict) and ("in" in returns)):
        ret = fields.text(returns["in"], where).lower()

    return ret

def _data_name(block:dict[Any, Any], name:str, where:str) -> str:
    """
    Write a full name as data does.

    Args:
        block: the entry
        name: its name
        where: where it was written

    Returns:
        the two with "::", or just the name
    """
    ret:str = name

    if (block.get("namespace") is not None):
        namespace:str = fields.text(block["namespace"], where)
        ret = f"{namespace}{names.NAMESPACE_MARK}{name}"

    return ret

def _guards(block:dict[Any, Any], where:str) -> list[dict[Any, Any]]:
    """
    Take a variable's guards, which are one shape or a list of them.

    Args:
        block: the variable
        where: where it was written

    Returns:
        the shapes, all of which have to hold
    """
    written:Any = block.get("guards")
    ret:list[dict[Any, Any]] = []

    if (isinstance(written, dict)):
        ret.append(written)
    else:
        ret.extend(fields.listing(written, f"{where}, guards"))

    if ("readonly" in block):
        if (fields.flag(block["readonly"], where)):
            ret.append(dict(NEVER_WRITTEN))

    return ret

def _action(
    block:dict[Any, Any],
    where:str,
) -> tuple[str, str|None, int|None]:
    """
    Take a function's action.

    Args:
        block: the function
        where: where it was written

    Returns:
        the action, the body if it names one, and where a copy goes if it
        says

    Raises:
        ValueError: when it is not one of the three
    """
    action:str = "use"
    body:str|None = None
    to:int|None = None

    if (block.get("action") is not None):
        place:str = f"{where}, action"
        held:dict[Any, Any] = fields.mapping(block["action"], place)
        fields.known_keys(held, ("body", "to", "type"), place)
        action = fields.text(fields.needed(held, "type", place), place)

        if (action not in ACTIONS):
            raise ValueError(
                f"{place}: {action!r} is no action. They are " +
                ", ".join(ACTIONS)
            )

        if (action == "replace"):
            body = names.as_source(
                fields.text(fields.needed(held, "body", place), place)
            )
        elif ("body" in held):
            raise ValueError(f"{place}: only replace takes a body")
        else:
            body = None

        if ((action == "copy") and ("to" in held)):
            to = fields.number(held["to"], f"{place}, to")
        elif ("to" in held):
            raise ValueError(f"{place}: only copy takes to")

    ret:tuple[str, str|None, int|None] = (action, body, to)

    return ret
