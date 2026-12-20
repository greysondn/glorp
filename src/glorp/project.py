"""
A project, read for one release of a game: what exists and what to do.

Everything that can be known wrong before a byte is written is found here. See
docs/reference/files/index.md.
"""

import pathlib
from collections.abc import (
    Callable,
    Iterable,
    Mapping,
)
from typing import (
    Any,
    NotRequired,
    Optional,
    TypedDict,
)

from glorp import (
    annotated,
    class_values,
    classes,
    condition,
    constants,
    diagnostic,
    entries,
    fields,
    free_space,
    held_values,
    image,
    inline,
    jumps,
    lexparse,
    lowering,
    main_class,
    modules,
    names,
    overloads,
    sites,
    source_variables,
    structs,
    values,
)
from glorp.address import (
    Address,
    AddressRange,
    image_of,
)
from glorp.contract import (
    InstructionSet,
    Platform,
)
from glorp.lexparse.ast import (
    ENV_ROOT,
    ASTFunctionCall,
    ASTFunctionDef,
    ASTNode,
    ASTReference,
    expression_nodes,
    expressions_of,
    statements_in,
)
from glorp.portable import checker
from glorp.loader import (
    Entry,
    Loader,
)

POSSIBLE_KEY:str = "accept_possible_jumps"
"""
The key by which one patch accepts what only may be jumps.
"""

POINTERS_KEY:str = "accept_possible_pointers"
"""
The key by which a move accepts numbers that only may name what moves.
"""

BYTE_BITS:int = 8
"""
How many bits a byte has.
"""

PATCH_KEYS:tuple[str, ...] = (
    "accept",
    POSSIBLE_KEY,
    POINTERS_KEY,
    "bank",
    "copy",
    "description",
    "entry",
    "move",
    "name",
    "overwrite",
    "site",
    "to",
    "vector",
    "what",
    "when",
    "write",
)
"""
A patch's keys.
"""

WRITE_KEYS:tuple[str, ...] = (
    "fill",
    "length",
    "to",
    "value",
)
"""
What a write of given bytes says: where, whose bytes, and how much.
"""

BANK_KEYS:tuple[str, ...] = (
    "end",
    "loaded_from",
    "name",
    "space",
    "start",
    "versions",
)
"""
A bank's keys.
"""

IMAGE_KEYS:tuple[str, ...] = (
    "file",
    "made",
    "name",
    "platform",
)
"""
An image's keys: its name, the file it is or how it is made, and the
machine it is for when that is not the project's.
"""

MADE_KEYS:tuple[str, ...] = (
    "fill",
    "header",
    "layout",
    "size",
)
"""
The keys of an image that is made and not given.
"""

COPY_KEYS:tuple[str, ...] = (
    "checksum",
    "from",
    "length",
    "to",
)
"""
What a copy says: where from, how long, where to, and maybe a checksum.
"""

PLACE_KEYS:tuple[str, ...] = (
    "address",
    "bank",
)
"""
What one end of a copy says.
"""

LEAST_CHECKSUMMED:int = 0x1000
"""
The shortest range a copy may give a checksum of. A checksum of something short
is a copy of it (docs/why/legal-line.md); where the line is, is open, and this
is on the long side until the author says.
"""

OLD_PATCH:str = (
    "this is the older shape of patch. Write what: <a name in the map>, " +
    "to: <its value>, and when: <a condition>"
)
"""
What to say to a patch with a value or a guard.
"""

ALWAYS_WHEN:dict[str, str] = {"type": condition.ALWAYS}
"""
The condition of a patch that gives none.
"""


class Copied(TypedDict):
    """
    A range of one image to be copied into another, or into itself.

    Keys:
        source: what is copied
        to: where it goes, as long
        checksum: the SHA-1 the source has to have, or None
    """

    source:AddressRange
    to:AddressRange
    checksum:str|None


class Moving(TypedDict):
    """
    Where a function's body goes, and whether its entry goes too.

    Keys:
        to: where it goes, or None for the first free space that does
        entry: whether the entry moves, so that every reference to it is
               written again and nothing is left at the old place
        accepts_pointers: whether numbers that only may name what moves
                          are let be, as the patch's word that they do not
        keeps: whether the original stays as it is, so that this is a
               copy of it, a function of our own
    """

    to:Address|None
    entry:bool
    accepts_pointers:bool
    keeps:bool


class Writing(TypedDict):
    """
    Bytes a build is given, to be written into free space.

    Keys:
        to: where they go
        value: the name they are given under
        length: how much space they fill, or None for just their own
        fill: what fills the rest
    """

    to:Address
    value:str
    length:int|None
    fill:int


class Vector(TypedDict):
    """
    An interrupt vector that is to enter a body of source.

    Keys:
        name: the vector, as the platform names it
        bank: the image it is in, or None
        body: the body's full name in source
    """

    name:str
    bank:str|None
    body:str


class Patch(TypedDict):
    """
    What to do, resolved against the map.

    Keys:
        name: the patch's name
        variable: the variable it sets, or None
        function: the function it replaces, or None
        value: the bytes to set, or None for the user's own copy's
        body: the body's full name in source, or None
        when: the condition
        needs: the weakest free space that will do
        accepts_possible: whether what may be jumps do not stop it
        site: the site it changes, or None
        copied: the range it copies, or None
        moving: where the function it moves goes, or None
        writing: the given bytes it writes, or None
        overwrites: whether it may write over what earlier patches wrote
        where: where it was written
        vector: the vector it points at a body, when it is one
    """

    name:str
    variable:values.Variable|None
    function:entries.Function|None
    value:bytes|None
    body:str|None
    when:dict[Any, Any]
    needs:free_space.Grade
    accepts_possible:bool
    site:sites.Site|None
    copied:Copied|None
    moving:Moving|None
    writing:Writing|None
    overwrites:bool
    where:str
    vector:NotRequired[Vector]
    bank:NotRequired[str]


def _field_slots(
    trees:Mapping[str, lexparse.ast.AST],
) -> dict[str, tuple[structs.Slot, ...]]:
    """
    Lay out each module's structs, for the fields of an instance of one.

    Args:
        trees: each module's text, its names written in full

    Returns:
        each struct's fields, by its full name in source; a module whose
        structs cannot be laid out by themselves, as they take another
        module's or a constant, has none
    """
    ret:dict[str, tuple[structs.Slot, ...]] = {}

    for module, tree in trees.items():
        if (len(tree.structs) == 0):
            continue

        try:
            laid:dict[str, structs.StructLayout] = structs.layouts(
                tree.structs,
            )
        except ValueError:
            continue

        for layout in laid.values():
            ret[f"{module}{names.SOURCE_MARK}{layout.name}"] = layout.fields

    return ret


def _flatten_fields(
    ret:dict[Address, tuple[str, int]],
    prefix:str,
    start:Address,
    slots:tuple[structs.Slot, ...],
) -> None:
    """
    Add the fields of one instance that are one number, and of the structs
    in it.

    Args:
        ret: each field's address, name and bits, which this adds to
        prefix: the instance's name, or its field's, with the dots before
        start: where the instance is
        slots: its fields
    """
    for slot in slots:
        where:Address = start.plus(slot.offset)
        name:str = f"{prefix}{names.SOURCE_MARK}{slot.name}"

        if (len(slot.dims) > 0):
            continue

        if (slot.inner is not None):
            _flatten_fields(ret, name, where, slot.inner)
        else:
            ret[where] = (name, slot.size * BYTE_BITS)


class Project:
    """
    A project for one release, given the user's own copy of it.
    """

    def __init__(
        self,
        loader:Loader,
        platform:Platform,
        release:str,
        originals:Mapping[str, bytes],
        warning_levels:Iterable[str]=(),
        machines:Mapping[str, Callable[[], Platform]]|None=None,
    ) -> None:
        """
        Read a project for a release.

        Args:
            loader: the project's files
            platform: the machine the build is for
            release: the release
            originals: the files given, as they came, by checksum
            warning_levels: the levels of warning chosen, as -W gives them
            machines: how to make each machine by its name, for an image
                      of another machine than the build's, or None

        Raises:
            LookupError: when it names what is not there
            NotImplementedError: when it needs what is not built
            ValueError: when it does not hold up
        """
        self.platform:Platform = platform
        self.machines:dict[str, Platform] = {}
        self.source_functions:dict[str, list[entries.Function]] = {}
        self.source_annotations:dict[str, list[entries.Annotation]] = {}
        self._makers:dict[str, Callable[[], Platform]] = {}

        if (machines is not None):
            self._makers.update(machines)

        self.release:str = release
        self.title:str = loader.path.stem
        self.warnings:list[str] = []
        self._choice:diagnostic.Choice = diagnostic.Choice(warning_levels)
        self._diagnostics:list[diagnostic.Diagnostic] = []
        self.variables:list[values.Variable] = []
        self.functions:list[entries.Function] = []
        self.annotations:list[entries.Annotation] = []
        self.free:list[free_space.Free] = []
        self.labeled:list[entries.Stretch] = []
        self.bodies:dict[str, ASTFunctionDef] = {}
        self.patches:list[Patch] = []
        self.new_functions:list[entries.Function] = []
        self.vector_bodies:set[str] = set()
        # Free RAM, and the variables source declares, to go in it.
        self.ram:list[free_space.Free] = []
        self.declared:dict[str, constants.DeclaredVariable] = {}
        self._source_variables:list[values.Variable] = []
        # The patches that are not of those variables.
        self._patch_entries:list[Entry] = []
        # The bodies that set what those variables start with.
        self._setters:set[str] = set()
        # The modules' arrays that code names as places.
        self.tables:dict[str, constants.PlacedTable] = {}
        # The bank an array's annotation asks for, by its body's name.
        self.table_banks:dict[str, str] = {}
        self.symbols:dict[str, Address] = {}
        self.banks:dict[str, AddressRange] = {}
        self.segments:list[image.Segment] = []
        self.settings:dict[str, int] = dict(loader.settings)
        self.env_read:set[str] = set()
        self.images:dict[str, str] = {}
        self.made:dict[str, bytes] = {}
        self.headers:dict[str, tuple[int, bytes, str]] = {}
        self._copies:list[Copied] = []
        self._image_of:dict[str, str] = {}
        self._layouts:dict[str, str] = {}
        self._field_slots:dict[str, tuple[structs.Slot, ...]] = {}
        self._symbol_owner:dict[str, str] = {}
        self._reader:entries.Reader = entries.Reader(
            platform,
            release,
            tuple(loader.releases),
            loader.defaults,
            self.machines,
        )
        self._files:dict[str, str] = loader.releases[release]

        self._check_extras(loader.load_extra)
        self._take_images(loader.images)
        self._originals:dict[str, bytes] = dict(originals)
        self._originals.update(self.made)
        self._take_loaded(self._originals)
        self._take_banks(loader.banks)
        self._take_entries(loader)
        self._take_sources()
        self._check_places()
        self._check_free()
        self._take_bodies(loader)
        self._take_symbols()
        self._take_imports(loader.imports)
        self._take_patches(self._patch_entries)
        self._take_main()
        self._take_new_functions()
        self._bind_bodies()
        self.entry_states:dict[Address, dict[Any, Any]] = {}
        self._take_entry_states()
        self.lowered:lowering.Lowering = lowering.Lowering(
            platform.instruction_set,
            self.symbols,
            [
                *self.variables,
                *self._source_variables,
                *self._table_variables(),
            ],
            [*self.functions, *self.new_functions],
            self.bodies,
            self._replacements(),
            loader.defaults,
            self.entry_states,
            annotated.ancestors(loader.classes),
        )

        self.original:image.Image = image.Image(
            self._originals,
            self.segments,
        )
        self._warn_of_code_as_values()
        self._give_warnings()

    def _give_warnings(self) -> None:
        """
        Give the warnings of the levels chosen, and refuse the project if
        any is an error.

        Raises:
            ValueError: when a warning given is an error at those levels
        """
        every:list[diagnostic.Diagnostic] = [
            diagnostic.Diagnostic(text) for text in self.warnings
        ]
        every.extend(self._diagnostics)
        given, errors = self._choice.sort(every)

        if (len(errors) > 0):
            raise ValueError(
                "Warnings that are errors at the levels chosen: " +
                "; ".join(errors)
            )

        self.warnings = given

    def function_named(self, word:str) -> entries.Function:
        """
        Find a function by its name in the map or in source.

        Args:
            word: the name

        Returns:
            its entry

        Raises:
            LookupError: when there is not just one
        """
        found:list[entries.Function] = []

        for function in self.functions:
            if (
                (word == function["name"]) or
                (names.as_source(word) == function["symbol"])
            ):
                found.append(function)

        if (len(found) != 1):
            raise LookupError(
                f"{word!r} is the name of {len(found)} functions in " +
                f"{self.release}, and one is needed"
            )

        ret:entries.Function = found[0]

        return ret

    def field_variables(self) -> dict[Address, tuple[str, int]]:
        """
        List the fields of the map's instances of a struct that are one
        number, each where it is.

        Returns:
            each field's address, and its name in source (`player.hp`) and
            its bits; an array field is not one, and a field that is a
            struct is its own fields
        """
        ret:dict[Address, tuple[str, int]] = {}

        for variable in self.variables:
            written:str|None = variable.get("type")
            slots:tuple[structs.Slot, ...]|None = None

            if (written is not None):
                slots = self._field_slots.get(names.as_source(written))

            if (slots is not None):
                _flatten_fields(
                    ret,
                    variable["symbol"],
                    variable["span"].start,
                    slots,
                )

        return ret

    def array_variables(self) -> dict[str, tuple[int, int]]:
        """
        List the map's arrays of numbers, of one dimension.

        Returns:
            for each, by its name in source, the bits of an element and how
            many there are
        """
        ret:dict[str, tuple[int, int]] = {}

        for variable in self.variables:
            parts:tuple[str, tuple[int|None, ...]]|None = None
            written:str|None = variable.get("type")

            if (written is not None):
                parts = lexparse.ast.array_parts(written)

            if ((parts is not None) and (len(parts[1]) == 1)):
                size:int|None = lexparse.ast.field_bytes(parts[0])
                length:int|None = parts[1][0]

                if ((size is not None) and (length is not None)):
                    ret[variable["symbol"]] = (size * BYTE_BITS, length)

        return ret

    def array_elements(self) -> dict[Address, tuple[str, int]]:
        """
        List where each element of the map's arrays of numbers is, past the
        first.

        Returns:
            each element's address, and its array's name and how many bytes
            in it is
        """
        ret:dict[Address, tuple[str, int]] = {}
        shapes:dict[str, tuple[int, int]] = self.array_variables()

        for variable in self.variables:
            name:str = variable["symbol"]

            if (name in shapes):
                size:int = shapes[name][0] // BYTE_BITS

                for index in range(1, shapes[name][1]):
                    ret[variable["span"].start.plus(index * size)] = (
                        name,
                        index * size,
                    )

        return ret

    def names_by_address(self) -> dict[Address, str]:
        """
        List what is known to be where, for the decoder to write.

        Returns:
            each address's name in source, functions' first
        """
        ret:dict[Address, str] = {}

        for variable in self.variables:
            ret.setdefault(variable["span"].start, variable["symbol"])

        # An instance's first field is where the instance is: the field is
        # what code reads there, and the instance is not a number.
        for address, (symbol, _) in self.field_variables().items():
            ret[address] = symbol

        for annotation in self.annotations:
            if (annotation["symbol"] is not None):
                ret[annotation["span"].start] = annotation["symbol"]

        for function in self.functions:
            if (function["found"] is not None):
                ret[function["found"].start] = function["symbol"]

        return ret

    def _check_extras(self, extras:list[Entry]) -> None:
        """
        Refuse further definitions that glorp has not got.

        Args:
            extras: meta's load_extra

        Raises:
            NotImplementedError: when one is more than the processor
        """
        main:str = self.platform.instruction_set.name

        for entry in extras:
            if (entry["value"] != main):
                raise NotImplementedError(
                    f"{entry['where']}: glorp has no definitions called " +
                    f"{fields.shown(entry['value'])} yet"
                )

    def files(self) -> dict[str, str]:
        """
        Name every file of the release and every image that is made.

        Returns:
            each one's checksum, by its image's name, or by its key in
            meta's versions where it is no image
        """
        ret:dict[str, str] = {}

        for key, sha1 in self._files.items():
            ret[self._image_of.get(sha1, key)] = sha1

        for name, sha1 in self.images.items():
            ret[name] = sha1

        return ret

    def bank_of(self, sha1:str) -> str|None:
        """
        Say which image a file is, as the bank its addresses are in.

        Args:
            sha1: the file's checksum

        Returns:
            the image's name, or None when the file is no image
        """
        ret:str|None = self._image_of.get(sha1)

        return ret

    def _take_images(self, images:list[Entry]) -> None:
        """
        Read the images, each a bank of its own, and make those made.

        Args:
            images: meta's images

        Raises:
            ValueError: when one is misshapen or is there twice
        """
        for entry in images:
            where:str = entry["where"]
            block:dict[Any, Any] = fields.mapping(entry["value"], where)
            fields.known_keys(block, IMAGE_KEYS, where)
            name:str = fields.text(fields.needed(block, "name", where), where)
            sha1:str = ""

            if (name in self.images):
                raise ValueError(f"{where}: there are two images {name}")

            if (("file" in block) == ("made" in block)):
                raise ValueError(
                    f"{where}: an image is a file (file: its key in meta's " +
                    "versions) or is made (made: its size, fill and " +
                    "layout), and is one of the two"
                )

            if ("file" in block):
                key:str = fields.text(block["file"], f"{where}, file")

                if (key not in self._files):
                    raise ValueError(
                        f"{where}: {self.release} has no file {key!r} in " +
                        "meta's versions"
                    )

                sha1 = self._files[key]
            else:
                sha1 = self._make(block["made"], name, f"{where}, made")

            if (sha1 in self._image_of):
                raise ValueError(
                    f"{where}: {self._image_of[sha1]} is that file already"
                )

            self.images[name] = sha1
            self._image_of[sha1] = name

            if ("platform" in block):
                self._take_machine(
                    name,
                    fields.text(block["platform"], f"{where}, platform"),
                    f"{where}, platform",
                )

    def _take_machine(self, image_name:str, word:str, where:str) -> None:
        """
        Note an image of another machine than the build's: a source.

        Args:
            image_name: the image
            word: the machine, as meta's platform calls it
            where: where it was written

        Raises:
            NotImplementedError: when that machine is not built
        """
        if (word != self.platform.name):
            if (word not in self._makers):
                raise NotImplementedError(
                    f"{where}: the platform {word!r} is not built here. " +
                    "These are: " + ", ".join(sorted(self._makers))
                )

            self.machines[image_name] = self._makers[word]()

    def machine_of(self, bank:str|None) -> Platform:
        """
        Say which machine a bank's addresses are for.

        Args:
            bank: an image's name, an overlay's, or None

        Returns:
            the image's machine when it is another's, else the build's
        """
        ret:Platform = self.platform
        image_name:str|None = image_of(bank, self.machines)

        if (image_name is not None):
            ret = self.machines[image_name]

        return ret

    def address(
        self,
        number:int,
        space:str|None=None,
        bank:str|None=None,
    ) -> Address:
        """
        Read an address, as the machine of its bank reads it.

        Args:
            number: the number, as written
            space: what it says it is in, or None
            bank: the bank it says, or None

        Returns:
            the address
        """
        ret:Address = self.machine_of(bank).address(number, space, bank)

        return ret

    def _take_sources(self) -> None:
        """
        Set apart what the map says of images of another machine: their
        code is read to be translated, never patched where it is, so the
        build's own graph and patches never see it.

        Raises:
            ValueError: when a function there is to be replaced or copied
        """
        kept:list[entries.Function] = []
        kept_annotations:list[entries.Annotation] = []

        for function in self.functions:
            bank:str|None = _bank_of(function["found"])
            source:str|None = image_of(bank, self.machines)

            if (source is not None):
                if (
                    (function["action"] != "use") or
                    (function["copy_to"] is not None)
                ):
                    raise ValueError(
                        f"{function['where']}: {bank} is an image of " +
                        f"{self.machines[source].name}, which is " +
                        "translated, not patched: a function there is only " +
                        "used"
                    )

                self.source_functions.setdefault(source, []).append(function)
            else:
                kept.append(function)

        for annotation in self.annotations:
            bank = _bank_of(annotation["span"])
            source = image_of(bank, self.machines)

            if (source is not None):
                self.source_annotations.setdefault(source, []).append(
                    annotation,
                )
            else:
                kept_annotations.append(annotation)

        self.functions = kept
        self.annotations = kept_annotations

    def source_code(self, bank:str) -> jumps.KnownCode:
        """
        Follow the code of an image of another machine, with its own
        reader, from its header's entries and what the map says of it.

        Args:
            bank: the image's name

        Returns:
            the graph of its known code, on the bytes as given

        Raises:
            LookupError: when it is no image of another machine
        """
        if (bank not in self.machines):
            raise LookupError(f"{bank} is no image of another machine")

        machine:Platform = self.machines[bank]
        functions:list[entries.Function] = self.source_functions.get(bank, [])
        annotations:list[entries.Annotation] = self.source_annotations.get(
            bank,
            [],
        )
        entered:list[Address] = []
        said:dict[Address, dict[Any, Any]] = {}

        for annotation in annotations:
            if (annotation["state"] is not None):
                said[annotation["span"].start] = annotation["state"]

        for address, _ in machine.entries(
            self._originals[self.images[bank]],
            bank,
        ):
            entered.append(address)

        for function in functions:
            if (function["found"] is not None):
                entered.append(function["found"].start)

        for annotation in annotations:
            if (annotation["kind"] in ("inner_entry", "no_return")):
                entered.append(annotation["span"].start)

            # A table's entries are entered, as its owner jumps to them.
            if (annotation["kind"] == "jump_table"):
                entered.extend(self._table_entries(machine, annotation))

        ret:jumps.KnownCode = jumps.KnownCode(
            machine.instruction_set,
            self.original.read,
            functions,
            annotations,
            said,
            entered,
        )

        return ret

    def _table_entries(
        self,
        machine:Platform,
        table:entries.Annotation,
    ) -> list[Address]:
        """
        Read where a jump table in an image of another machine goes.

        Args:
            machine: the image's machine
            table: the table

        Returns:
            each entry, in the table's image

        Raises:
            LookupError: when the table cannot be read
        """
        span:AddressRange = table["span"]
        held:bytes|None = self.original.read(span)
        width:int = machine.pointer_bytes

        if (held is None):
            raise LookupError(f"{table['where']}: the table cannot be read")

        ret:list[Address] = []

        for start in range(0, len(held) - width + 1, width):
            number:int = int.from_bytes(
                held[start:start + width],
                machine.instruction_set.byte_order,
            )
            ret.append(machine.address(number, bank=span.start.bank))

        return ret

    def _make(self, value:Any, name:str, where:str) -> str:
        """
        Make an image that is not given: all one byte, of a size.

        Args:
            value: what was written
            name: the image's name
            where: where it was written

        Returns:
            the made bytes' checksum

        Raises:
            ValueError: when it is misshapen
        """
        block:dict[Any, Any] = fields.mapping(value, where)
        fields.known_keys(block, MADE_KEYS, where)
        size:int = fields.number(fields.needed(block, "size", where), where)
        fill:int = fields.number(block.get("fill", 0), where)
        layout:str = fields.text(
            fields.needed(block, "layout", where),
            where,
        )

        if (size <= 0):
            raise ValueError(f"{where}: an image has at least one byte")

        if ((fill < 0) or (fill > 0xFF)):
            raise ValueError(f"{where}: a fill is one byte")

        data:bytes = bytes([fill]) * size
        stamp:tuple[int, bytes]|None = None

        if ("header" in block):
            builder:Any = getattr(self.platform, "made_header", None)

            if (builder is None):
                raise ValueError(
                    f"{where}: {self.platform.name} has no header to write"
                )

            stamp = builder(block["header"], size, layout, f"{where}, header")
            data = (
                data[:stamp[0]] + stamp[1] + data[stamp[0] + len(stamp[1]):]
            )

        ret:str = image.checksum(data)

        if (stamp is not None):
            self.headers[ret] = (stamp[0], stamp[1], layout)

        # Two made alike are one file, which is refused by the caller.
        self.made[ret] = data
        self._layouts[name] = layout

        return ret

    def _take_loaded(self, originals:Mapping[str, bytes]) -> None:
        """
        Place the files that say where they load, images in their banks.

        Args:
            originals: the files given, and those made
        """
        loaded:list[image.Segment] = []
        files:list[str] = list(self._files.values())

        for sha1 in self.made:
            files.append(sha1)

        for sha1 in files:
            if (sha1 in originals):
                bank:str|None = self._image_of.get(sha1)
                layout:str|None = None

                if (bank is not None):
                    layout = self._layouts.get(bank)

                for position, span in self.machine_of(bank).loaded(
                    originals[sha1],
                    bank,
                    layout,
                ):
                    loaded.append(image.Segment(
                        sha1=sha1,
                        position=position,
                        span=span,
                    ))

        image.add_segments(self.segments, loaded)

    def _take_banks(self, banks:list[Entry]) -> None:
        """
        Read the overlays, and place those that come from a file.

        Args:
            banks: meta's banks

        Raises:
            ValueError: when one is misshapen or is there twice
        """
        for entry in banks:
            block:dict[Any, Any]|None = self._reader.for_release(entry)
            where:str = entry["where"]

            if (block is not None):
                fields.known_keys(block, BANK_KEYS, where)
                name:str = fields.text(
                    fields.needed(block, "name", where),
                    where,
                )

                if ((name in self.banks) or (name in self.images)):
                    raise ValueError(f"{where}: there are two banks {name}")

                self.banks[name] = self._reader.bounded(block, where, name)

                if (block.get("loaded_from") is not None):
                    self._place_bank(
                        self.banks[name],
                        block["loaded_from"],
                        f"{where}, loaded_from",
                    )

    def _place_bank(self, span:AddressRange, value:Any, where:str) -> None:
        """
        Place an overlay in the file it is loaded from.

        Args:
            span: the overlay
            value: what was written
            where: where it was written

        Raises:
            ValueError: when the release has no such file
        """
        block:dict[Any, Any] = fields.mapping(value, where)
        fields.known_keys(block, ("space", "start"), where)
        key:str = fields.text(fields.needed(block, "space", where), where)
        position:int = fields.number(
            fields.needed(block, "start", where),
            where,
        )

        if (key not in self._files):
            raise ValueError(
                f"{where}: {self.release} has no file {key!r} in meta's " +
                "versions"
            )

        if (position < 0):
            raise ValueError(f"{where}: a file has nothing before its start")

        image.add_segments(self.segments, [image.Segment(
            sha1=self._files[key],
            position=position,
            span=span,
        )])

    def _take_entries(self, loader:Loader) -> None:
        """
        Read everything that is in the map.

        Args:
            loader: the project's files
        """
        for entry in loader.entries["variables"]:
            self._warn_of_keys(entry)
            variable:values.Variable|None = self._reader.variable(entry)

            if (variable is not None):
                self.variables.append(variable)

        for entry in loader.entries["functions"]:
            function:entries.Function|None = self._reader.function(entry)

            if (function is not None):
                self.functions.append(function)

        for entry in loader.entries["annotations"]:
            annotation:entries.Annotation|None = self._reader.annotation(entry)

            if (annotation is not None):
                self.annotations.append(annotation)

        for entry in loader.labeled:
            labeled:entries.Stretch|None = self._reader.labeled(entry)

            if (labeled is not None):
                self.labeled.append(labeled)

        self._take_hardware()

        for entry in loader.free:
            stretch:free_space.Free|None = self._reader.free(entry)

            if (stretch is None):
                continue

            if (stretch.get("ram", False)):
                self.ram.append(stretch)
            else:
                self.free.append(stretch)

    def _take_hardware(self) -> None:
        """
        Add the variables the platform has by its own right: its registers.

        What the project's map says is surer than the platform, so a
        register whose name the map uses, or whose place it gives to
        another variable, is left out.
        """
        taken:set[str] = set()
        spans:list[AddressRange] = []

        for variable in self.variables:
            taken.update((variable["name"], variable["symbol"]))
            spans.append(variable["span"])

        for function in self.functions:
            taken.update((function["name"], function["symbol"]))

        for machine, bank in self._machines_here():
            hardware:Any = getattr(machine, "hardware", None)

            for block in (hardware() if (hardware is not None) else []):
                if (bank is not None):
                    block = {**block, "bank": bank}

                entry:Entry = Entry(
                    value=block,
                    where=f"{machine.name}'s registers",
                )
                variable = self._reader.variable(
                    entry,
                    is_of_one_release=False,
                )

                if (
                    (variable is not None) and
                    (variable["name"] not in taken) and
                    (not any(
                        variable["span"].overlaps(each) for each in spans
                    ))
                ):
                    self.variables.append(variable)

    def _machines_here(self) -> list[tuple[Platform, str|None]]:
        """
        List the machines the project is for, and the image each one's
        addresses are in: the build's own, and one for each image of another.

        A machine whose RAM is its image (the sound processor's) has the
        project's one image of its own as its bank, and one of another
        machine's is listed only when its RAM is its image too.

        Returns:
            each machine and its image, or None where its addresses are in
            no image
        """
        own:list[str] = sorted(
            name for name in self.images
            if (name not in self.machines)
        )
        bank:str|None = None

        if ((getattr(self.platform, "ram_in_image", False)) and
                (len(own) == 1)):
            bank = own[0]

        ret:list[tuple[Platform, str|None]] = [(self.platform, bank)]

        # What is in another machine's image has its registers outside it,
        # so only a machine whose RAM is the image has them there.
        for name, machine in self.machines.items():
            if (getattr(machine, "ram_in_image", False)):
                ret.append((machine, name))

        return ret

    def _warn_of_keys(self, entry:Entry) -> None:
        """
        Say which of a variable's keys mean nothing to glorp.

        Args:
            entry: the variable
        """
        if (isinstance(entry["value"], dict)):
            for key in entry["value"]:
                if (key not in entries.VARIABLE_KEYS):
                    self.warnings.append(
                        f"{entry['where']}: {key!r} is not read by glorp"
                    )

    def _known_places(self) -> list[tuple[AddressRange, str]]:
        """
        List every place the map knows to be something.

        Returns:
            each range and where it was written
        """
        ret:list[tuple[AddressRange, str]] = self._known_entries()

        for stretch in self.labeled:
            ret.append((stretch["span"], stretch["where"]))

        return ret

    def _known_entries(self) -> list[tuple[AddressRange, str]]:
        """
        List what the map's entries are about.

        Returns:
            each range and where it was written
        """
        ret:list[tuple[AddressRange, str]] = []

        for variable in self.variables:
            ret.append((variable["span"], variable["where"]))

        for function in self.functions:
            if (function["found"] is not None):
                ret.append((function["found"], function["where"]))

        for annotation in self.annotations:
            ret.append((annotation["span"], annotation["where"]))

        return ret

    def _check_places(self) -> None:
        """
        Refuse what is in no bank it names, or in one it does not.

        Raises:
            ValueError: when something is
        """
        places:list[tuple[AddressRange, str]] = self._known_entries()

        for stretch in [*self.free, *self.ram]:
            places.append((stretch["span"], stretch["where"]))

        # A label may be as broad as a whole machine, so it is not asked.
        for span, where in places:
            if (span.start.bank is None):
                self._check_unbanked(span, where)
            else:
                self._check_banked(span, where)

    def _check_unbanked(self, span:AddressRange, where:str) -> None:
        """
        Refuse to guess which overlay an address is in.

        Args:
            span: the range, which names no bank
            where: where it was written

        Raises:
            ValueError: when an overlay is loaded there
        """
        for name, held in self.banks.items():
            same:AddressRange = AddressRange(
                Address(held.start.space, None, held.start.offset),
                held.end,
            )

            if (span.overlaps(same)):
                raise ValueError(
                    f"{where}: {span} is where overlays load ({name} is " +
                    "one), so it has to say its bank"
                )

        for segment in self.segments:
            start:Address = segment["span"].start
            shown:AddressRange = AddressRange(
                Address(start.space, None, start.offset),
                segment["span"].end,
            )

            if ((start.bank in self.images) and (span.overlaps(shown))):
                raise ValueError(
                    f"{where}: {span} is where the image {start.bank} " +
                    f"loads, so it has to say bank: {start.bank}"
                )

    def _check_banked(self, span:AddressRange, where:str) -> None:
        """
        Refuse what is not inside the bank it names.

        Args:
            span: the range
            where: where it was written

        Raises:
            ValueError: when it is not
        """
        bank:str = str(span.start.bank)

        if (image_of(bank, self.images) is not None):
            self._check_in_image(span, where)
        elif (bank not in self.banks):
            raise ValueError(f"{where}: there is no bank {bank!r} in meta")
        else:
            held:AddressRange = self.banks[bank]

            if ((not held.contains(span.start)) or (span.end > held.end)):
                raise ValueError(f"{where}: {span} is not inside {held}")

    def _check_in_image(self, span:AddressRange, where:str) -> None:
        """
        Refuse what an image's bank names and the image does not load.

        Args:
            span: the range, in an image's bank
            where: where it was written

        Raises:
            ValueError: when some of it is not loaded
        """
        reached:int = span.start.offset
        found:bool = True

        # Its runs may follow one another, so each is taken in turn.
        while ((found) and (reached < span.end)):
            found = False

            for segment in self.segments:
                held:AddressRange = segment["span"]
                here:Address = Address(
                    span.start.space,
                    span.start.bank,
                    reached,
                )

                if ((not found) and (held.contains(here))):
                    reached = held.end
                    found = True

        if (not found):
            raise ValueError(
                f"{where}: {span} is not all in what the image " +
                f"{span.start.bank} loads"
            )

    def _check_free(self) -> None:
        """
        Refuse free space that the map knows to be something.

        Raises:
            ValueError: when some is
        """
        known:list[tuple[AddressRange, str]] = self._known_places()

        for stretch in [*self.free, *self.ram]:
            for span, where in known:
                if (stretch["span"].overlaps(span)):
                    raise ValueError(
                        f"{stretch['where']}: {stretch['span']} cannot be " +
                        f"free, as {where} says {span} is something"
                    )

    def _take_bodies(self, loader:Loader) -> None:
        """
        Read the modules a build starts from, and what they import.

        Args:
            loader: the project's files

        Raises:
            ValueError: when one does not parse or resolve, or a body is
                        there twice
        """
        waiting:list[tuple[str, pathlib.Path]] = []
        trees:dict[str, lexparse.ast.AST] = {}
        files:dict[str, str] = {}

        for body_file in loader.bodies:
            waiting.append((
                loader.module_of(body_file["path"]),
                body_file["path"],
            ))

        while (len(waiting) > 0):
            module, path = waiting.pop(0)

            if (module not in trees):
                files[module] = path.name

                # The front end does not know which file it was given.
                try:
                    trees[module] = lexparse.Parser().parse(
                        lexparse.Lexer().tokenize(loader.text_of(path)),
                        namespace=module,
                        main_isa=self.platform.instruction_set.name,
                    )

                    for name in modules.wanted(module, trees[module]):
                        found:pathlib.Path|None = loader.find_module(name)

                        if (found is not None):
                            waiting.append((name, found))
                except (NotImplementedError, SyntaxError, ValueError) as error:
                    raise ValueError(f"{path.name}: {error}") from error

        made:set[str] = set()

        # The annotated classes are modules too, each named as its namespace.
        for module, text in annotated.modules(loader.classes).items():
            if (module in trees):
                raise ValueError(
                    f"{module} is a file of bodies and a namespace with " +
                    "classes: rename one"
                )

            try:
                trees[module] = lexparse.Parser().parse(
                    lexparse.Lexer().tokenize(text),
                    namespace=module,
                    main_isa=self.platform.instruction_set.name,
                )
            except (NotImplementedError, SyntaxError, ValueError) as error:
                raise ValueError(
                    f"the classes of {module}: {error}"
                ) from error

            made.add(module)

        self._patch_entries = source_variables.patched(
            trees, loader.entries["patches"],
        )
        source_variables.take_from_bodies(trees)
        source_variables.make_starts(trees, self.platform.instruction_set.name)

        # Choices and constants are worked out once every name is written
        # in full, choices first, as an argument may be a constant.
        self._diagnostics.extend(modules.resolve(
            trees,
            self.namespaces(),
            (*checker.OWN_WORDS, ENV_ROOT),
            set(self._instances()),
            self._map_names(),
            made,
        ))
        self._field_slots = _field_slots(trees)
        typed:dict[str, tuple[str, int, str]] = dict(self._instances())

        for module, tree in trees.items():
            for variable in tree.variables:
                full:str = f"{module}{names.SOURCE_MARK}{variable.name}"
                typed[full] = (variable.type, 0, full)

        named:set[str] = set()

        for symbol, bodies in self._replaced_by().items():
            named.add(symbol)
            named.update(bodies)

        overloads.expand(trees, typed, named)
        statics:dict[str, str] = classes.expand(trees, typed)
        self._entered_by_main:dict[str, str] = self._read_main(trees, statics)
        self.env_read, dropped = inline.expand(trees, self.settings)
        self._diagnostics.extend(dropped)
        isa:InstructionSet = self.platform.instruction_set
        class_values.expand(trees, isa.pointer_type)
        held_values.give_bits(trees, self._replaced_by())
        self._diagnostics.extend(constants.fold(
            trees,
            {isa.name: isa.places},
            self._instances(),
            self.tables,
            self.declared,
        ))
        self._setters = source_variables.put_starts(trees)

        for module, tree in trees.items():
            for function in tree.body:
                name:str = names.qualified(function.namespace, function.name)

                if (name in self.bodies):
                    raise ValueError(
                        f"{files[module]}: {name} has a body already"
                    )

                self.bodies[name] = function

    def _read_main(
        self,
        trees:Mapping[str, lexparse.ast.AST],
        statics:Mapping[str, str],
    ) -> dict[str, str]:
        """
        Read what `Main` says each vector enters, if a module writes one.

        Args:
            trees: each module's text, once its classes are expanded
            statics: each static function of a class and its made name

        Returns:
            each vector and the body it enters

        Raises:
            ValueError: when `Main` is not as the platform needs, or the
                        platform has no entry class
        """
        ret:dict[str, str] = {}
        entry:str|None = getattr(self.platform, "entry_class", None)

        if (entry is None):
            for tree in trees.values():
                for struct in tree.structs:
                    if (struct.name == main_class.MAIN):
                        raise ValueError(
                            f"{self.platform.name} has no {main_class.MAIN} " +
                            "built: it has no vectors to name"
                        )
        else:
            ret = main_class.read(
                trees,
                statics,
                entry,
                self.platform.vectors,
                self.platform.required_vectors,
                getattr(self.platform, "start_up", None),
            )

        return ret

    def _take_main(self) -> None:
        """
        Make a patch of each vector that `Main` names, in the order of the
        platform's vectors, in the image the project makes.

        Raises:
            ValueError: when it is not told which of several images
        """
        if (len(self._entered_by_main) > 0):
            self._keep_stack()
            banks:list[str|None] = list(self.platform.layouts)

            if (len(banks) != 1):
                raise ValueError(
                    f"{main_class.MAIN} writes the vectors of one image, " +
                    f"and the project has {len(banks)} with a layout"
                )

            for vector in self.platform.vectors:
                if (vector in self._entered_by_main):
                    self.patches.append(Patch(
                        name=f"{main_class.MAIN}.{vector}",
                        variable=None,
                        function=None,
                        value=None,
                        body=None,
                        when=dict(ALWAYS_WHEN),
                        needs=free_space.CODE_NEEDS,
                        accepts_possible=False,
                        site=None,
                        copied=None,
                        moving=None,
                        writing=None,
                        overwrites=False,
                        where=main_class.MAIN,
                        vector=Vector(
                            name=vector,
                            bank=banks[0],
                            body=self._entered_by_main[vector],
                        ),
                    ))

    def _keep_stack(self) -> None:
        """
        Take what the platform keeps for itself, the stack, out of the free
        RAM: a program that has a `Main` is entered here, so the stack is
        its own and nothing else may be put in it.
        """
        kept:list[free_space.Free] = list(self.ram)

        for machine, bank in self._machines_here():
            reserved:Any = getattr(machine, "reserved_ram", None)

            for span in (reserved(self.settings) if reserved else []):
                parts:list[free_space.Free] = []

                for stretch in kept:
                    parts.extend(_without(stretch, _in_bank(span, bank)))

                kept = parts

        self.ram[:] = kept

    def _replaced_by(self) -> dict[str, set[str]]:
        """
        List the bodies that replace each function, as the map and the
        patches write them, before any of it is checked.

        Returns:
            the bodies' full names by the function's
        """
        ret:dict[str, set[str]] = {}

        for function in self.functions:
            if (function["body"] is not None):
                ret.setdefault(function["symbol"], set()).add(
                    function["body"],
                )

        for entry in self._patch_entries:
            block:object = entry["value"]

            if (isinstance(block, dict)):
                what:object = block.get("what")
                to:object = block.get("to")

                if ((isinstance(what, str)) and (isinstance(to, str))):
                    ret.setdefault(names.as_source(what), set()).add(
                        names.as_source(to),
                    )

        return ret

    def _map_names(self) -> set[str]:
        """
        List the names the map gives with no namespace.

        Returns:
            each, as source writes it
        """
        ret:set[str] = set()
        symbols:list[str|None] = []

        for variable in self.variables:
            symbols.append(variable["symbol"])

        for function in self.functions:
            symbols.append(function["symbol"])

        for annotation in self.annotations:
            symbols.append(annotation["symbol"])

        for symbol in symbols:
            if ((symbol is not None) and ("." not in symbol)):
                ret.add(symbol)

        return ret

    def _instances(self) -> dict[str, tuple[str, int, str]]:
        """
        List the map's variables that are instances of a struct.

        Returns:
            each by its full name in source: the struct as the map wrote it,
            the variable's length and where it was written
        """
        ret:dict[str, tuple[str, int, str]] = {}

        for variable in self.variables:
            written:str|None = variable.get("type")

            if (written is not None):
                ret[variable["symbol"]] = (
                    written,
                    variable["span"].length,
                    variable["where"],
                )

        return ret

    def namespaces(self) -> set[str]:
        """
        List the map's namespaces, which modules import as they do modules.

        Returns:
            each, as source writes it
        """
        ret:set[str] = set()
        symbols:list[str|None] = []

        for function in self.functions:
            symbols.append(function["symbol"])

        for variable in self.variables:
            symbols.append(variable["symbol"])

        for annotation in self.annotations:
            symbols.append(annotation["symbol"])

        for symbol in symbols:
            if ((symbol is not None) and ("." in symbol)):
                ret.add(symbol.rsplit(".", 1)[0])

        return ret

    def _take_symbols(self) -> None:
        """
        Give every placed entry its name in source.

        Raises:
            ValueError: when two come out the same
        """
        for variable in self.variables:
            self._claim(
                variable["symbol"],
                variable["span"].start,
                variable["where"],
            )

        for annotation in self.annotations:
            if (annotation["symbol"] is not None):
                self._claim(
                    annotation["symbol"],
                    annotation["span"].start,
                    annotation["where"],
                )

        # One that is copied is named where the copy goes, if it says.
        for function in self.functions:
            if ((function["found"] is not None) and
                (function["action"] != "copy")):
                self._claim(
                    function["symbol"],
                    function["found"].start,
                    function["where"],
                )
            elif (function["copy_to"] is not None):
                self._claim(
                    function["symbol"],
                    function["copy_to"],
                    function["where"],
                )

    def _take_imports(self, imports:list[Entry]) -> None:
        """
        Bind the names brought in from plain files.

        Args:
            imports: each name, its address and its image

        Raises:
            ValueError: when one is bound already, or is where an image
                        loads and does not say which
        """
        for entry in imports:
            held:dict[str, Any] = entry["value"]
            where:str = entry["where"]
            address:Address = self.address(
                held["address"],
                bank=held["bank"],
            )
            span:AddressRange = AddressRange(address, address.offset + 1)

            if (address.bank is None):
                self._check_unbanked(span, where)
            elif (image_of(address.bank, self.images) is not None):
                self._check_in_image(span, where)
            else:
                self._check_banked(span, where)

            self._claim(names.as_source(held["name"]), address, where)

    def _claim(self, symbol:str, address:Address, where:str) -> None:
        """
        Bind a name in source.

        Args:
            symbol: the name
            address: where it is
            where: who claims it

        Raises:
            ValueError: when another has it
        """
        if (symbol in self._symbol_owner):
            raise ValueError(
                f"{where} and {self._symbol_owner[symbol]} are both " +
                f"{symbol} in source. Give one of them a symbol"
            )

        self._symbol_owner[symbol] = where
        self.symbols[symbol] = address

    def _take_patches(self, written:list[Entry]) -> None:
        """
        List what to do: functions' own actions, then the patches.

        Args:
            written: the patches

        Raises:
            ValueError: when a name is there twice
        """
        listed:list[Patch] = []
        patched:list[entries.Function] = []
        seen:set[str] = set()

        for entry in written:
            patch:Patch = self._patch(entry)
            listed.append(patch)

            if (patch["function"] is not None):
                patched.append(patch["function"])

        for function in self.functions:
            if ((function["action"] == "replace") and
                (function not in patched)):
                self.patches.append(Patch(
                    name=function["name"],
                    variable=None,
                    function=function,
                    value=None,
                    body=self._body_for(function, None, function["where"]),
                    when=dict(ALWAYS_WHEN),
                    needs=free_space.CODE_NEEDS,
                    accepts_possible=False,
                    site=None,
                    copied=None,
                    moving=None,
                    writing=None,
                    overwrites=False,
                    where=function["where"],
                ))

            if (function["copy_to"] is not None):
                if (self.platform.instruction_set.name != "w65816"):
                    raise NotImplementedError(
                        f"{function['where']}: copying is built for the " +
                        "65816"
                    )

                self.patches.append(Patch(
                    name=function["name"],
                    variable=None,
                    function=function,
                    value=None,
                    body=None,
                    when=dict(ALWAYS_WHEN),
                    needs=free_space.CODE_NEEDS,
                    accepts_possible=False,
                    site=None,
                    copied=None,
                    moving=Moving(
                        to=function["copy_to"],
                        entry=False,
                        accepts_pointers=False,
                        keeps=True,
                    ),
                    writing=None,
                    overwrites=False,
                    where=function["where"],
                ))

        self.patches.extend(listed)

        for patch in self.patches:
            if (patch["name"] in seen):
                raise ValueError(
                    f"{patch['where']}: there are two patches called " +
                    patch["name"]
                )

            seen.add(patch["name"])

        for variable in self.variables:
            for guard in variable["guards"]:
                self._check_condition(guard, f"{variable['where']}, guards")

    def _patch(self, entry:Entry) -> Patch:
        """
        Resolve one patch.

        Args:
            entry: the patch

        Returns:
            it

        Raises:
            LookupError: when it names what is not there
            ValueError: when it is misshapen
        """
        block:dict[Any, Any] = fields.mapping(entry["value"], entry["where"])
        where:str = entry["where"]

        if (("value" in block) or ("guard" in block)):
            raise ValueError(f"{where}: {OLD_PATCH}")

        fields.known_keys(block, PATCH_KEYS, where)

        if (("bank" in block) and ("vector" not in block)):
            raise ValueError(f"{where}: bank is for a vector patch")

        name:str = fields.text(fields.needed(block, "name", where), where)
        site:sites.Site|None = None
        copied:Copied|None = None
        moving:Moving|None = None
        writing:Writing|None = None
        vector:Vector|None = None
        variable:values.Variable|None = None
        function:entries.Function|None = None

        is_for_move:bool = ((POINTERS_KEY in block) or ("entry" in block))

        if ((is_for_move) and ("move" not in block)):
            raise ValueError(
                f"{where}: {POINTERS_KEY} and entry are for a move"
            )

        if ("site" in block):
            site = self._site(block, where)
        elif ("copy" in block):
            copied = self._copy(block, where)
        elif ("move" in block):
            function, moving = self._move(block, where)
        elif ("write" in block):
            writing = self._writing(block, where)
        elif ("vector" in block):
            vector = self._vector(block, where)
        else:
            what:str = fields.text(fields.needed(block, "what", where), where)
            variable, function = self._target(what, where)

        value:bytes|None = None
        body:str|None = None
        when:dict[Any, Any] = dict(ALWAYS_WHEN)
        needs:free_space.Grade = free_space.CODE_NEEDS

        if (site is not None):
            # A site's change is in it.
            pass
        elif (vector is not None):
            if ("accept" in block):
                needs = free_space.grade_named(
                    fields.text(block["accept"], where),
                    where,
                )
        elif (
            (copied is not None) or
            (moving is not None) or
            (writing is not None)
        ):
            if ("accept" in block):
                needs = free_space.grade_named(
                    fields.text(block["accept"], where),
                    where,
                )
        elif (variable is not None):
            if ("accept" in block):
                raise ValueError(f"{where}: only code goes in free space")

            value = values.wanted(
                variable,
                fields.needed(block, "to", where),
                where,
            )
        else:
            body = self._body_for(function, block.get("to"), where)

            if ("accept" in block):
                needs = free_space.grade_named(
                    fields.text(block["accept"], where),
                    where,
                )

        if ("when" in block):
            when = block["when"]
            self._check_condition(when, f"{where}, when")

        ret:Patch = Patch(
            name=name,
            variable=variable,
            function=function,
            value=value,
            body=body,
            when=when,
            needs=needs,
            accepts_possible=self._accepts_possible(block, where),
            site=site,
            copied=copied,
            moving=moving,
            writing=writing,
            overwrites=fields.flag(
                block.get("overwrite", False),
                f"{where}, overwrite",
            ),
            where=where,
        )

        if (vector is not None):
            ret["vector"] = vector

        return ret

    def _vector(self, block:dict[Any, Any], where:str) -> Vector:
        """
        Read a patch that points an interrupt vector at a body.

        Args:
            block: the patch
            where: where it was written

        Returns:
            the vector

        Raises:
            LookupError: when there is no such body
            ValueError: when it is misshapen, or names no body
        """
        for key in ("what", "site", "copy", "move", "write"):
            if (key in block):
                raise ValueError(
                    f"{where}: a vector patch says its vector and a body " +
                    f"to enter, not {key}"
                )

        bank:str|None = None

        if ("bank" in block):
            bank = fields.text(block["bank"], f"{where}, bank")

        body:str = names.as_source(
            fields.text(fields.needed(block, "to", where), where),
        )

        if (body not in self.bodies):
            raise LookupError(
                f"{where}: no file of bodies has {body}. They have " +
                (", ".join(self.bodies) or "none")
            )

        ret:Vector = Vector(
            name=fields.text(block["vector"], f"{where}, vector"),
            bank=bank,
            body=body,
        )

        return ret

    def _copy(self, block:dict[Any, Any], where:str) -> Copied:
        """
        Read a patch's copy.

        Args:
            block: the patch
            where: where it was written

        Returns:
            the copy

        Raises:
            ValueError: when it is misshapen, or its checksum is of too
                        little
        """
        for key in ("what", "to", "site"):
            if (key in block):
                raise ValueError(
                    f"{where}: a copy says where from and to in copy, not " +
                    key
                )

        place:str = f"{where}, copy"
        held:dict[Any, Any] = fields.mapping(block["copy"], place)
        fields.known_keys(held, COPY_KEYS, place)
        length:int = fields.number(fields.needed(held, "length", place), place)
        checksum:str|None = None

        if (length <= 0):
            raise ValueError(f"{place}: a copy has at least one byte")

        if ("checksum" in held):
            checksum = fields.text(held["checksum"], f"{place}, checksum")

            if (not image.is_checksum(checksum)):
                raise ValueError(f"{place}: {checksum!r} is no SHA-1")

            if (length < LEAST_CHECKSUMMED):
                raise ValueError(
                    f"{place}: a checksum of {length:#x} bytes would be a " +
                    "copy of them, so it is not shared. One is given for " +
                    f"{LEAST_CHECKSUMMED:#x} bytes or more"
                )

        source:Address = self._end_of(held, "from", place)
        to:Address = self._end_of(held, "to", place)
        ret:Copied = Copied(
            source=AddressRange(source, source.offset + length),
            to=AddressRange(to, to.offset + length),
            checksum=checksum,
        )

        self._copies.append(ret)

        for span, end in ((ret["source"], "from"), (ret["to"], "to")):
            if (span.start.bank is None):
                self._check_unbanked(span, f"{place}, {end}")
            else:
                self._check_banked(span, f"{place}, {end}")

        return ret

    def _writing(self, block:dict[Any, Any], where:str) -> Writing:
        """
        Read a patch that writes bytes a build is given.

        Args:
            block: the patch
            where: where it was written

        Returns:
            the write

        Raises:
            ValueError: when it is misshapen
        """
        for key in ("what", "to", "site"):
            if (key in block):
                raise ValueError(
                    f"{where}: a write says where and what in write, not " +
                    key
                )

        place:str = f"{where}, write"
        held:dict[Any, Any] = fields.mapping(block["write"], place)
        fields.known_keys(held, WRITE_KEYS, place)
        length:int|None = None
        fill:int = fields.number(held.get("fill", 0), f"{place}, fill")

        if ("length" in held):
            length = fields.number(held["length"], f"{place}, length")

            if (length <= 0):
                raise ValueError(f"{place}: a write has at least one byte")

        if ((fill < 0) or (fill > 0xFF)):
            raise ValueError(f"{place}: a fill is one byte")

        to:Address = self._place_named(
            fields.needed(held, "to", place),
            f"{place}, to",
        )

        if (length is not None):
            span:AddressRange = AddressRange(to, to.offset + length)

            if (to.bank is None):
                self._check_unbanked(span, place)
            else:
                self._check_banked(span, place)

        ret:Writing = Writing(
            to=to,
            value=fields.text(fields.needed(held, "value", place), place),
            length=length,
            fill=fill,
        )

        return ret

    def _move(
        self,
        block:dict[Any, Any],
        where:str,
    ) -> tuple[entries.Function, Moving]:
        """
        Read a patch that moves a function.

        Args:
            block: the patch
            where: where it was written

        Returns:
            the function, and where it goes

        Raises:
            LookupError: when it names no function the map places
            NotImplementedError: off the 65816
            ValueError: when it is misshapen, or moves a fixed entry
        """
        if (self.platform.instruction_set.name != "w65816"):
            raise NotImplementedError(
                f"{where}: moving is built for the 65816"
            )

        if ("what" in block):
            raise ValueError(f"{where}: a move names its function in move")

        what:str = fields.text(block["move"], f"{where}, move")
        _, function = self._target(what, where)
        to:Address|None = None
        entry:bool = False

        if ((function is None) or (function["found"] is None)):
            raise LookupError(
                f"{where}: {what!r} is no function that the map places"
            )

        if ("to" in block):
            to = self._place_named(block["to"], f"{where}, to")

        if ("entry" in block):
            entry = fields.flag(block["entry"], f"{where}, entry")

        if ((entry) and (function["fixed_entry"])):
            raise ValueError(
                f"{where}: {what}'s entry is fixed. Say fixed_entry: false " +
                "on it in the map, if it may move, or move only its body"
            )

        accepts:bool = False

        if (POINTERS_KEY in block):
            accepts = fields.flag(
                block[POINTERS_KEY],
                f"{where}, {POINTERS_KEY}",
            )

        ret:tuple[entries.Function, Moving] = (function, Moving(
            to=to,
            entry=entry,
            accepts_pointers=accepts,
            keeps=False,
        ))

        return ret

    def _place_named(self, value:Any, where:str) -> Address:
        """
        Read a place a patch gives: a number, or an address and its image.

        Args:
            value: what was written
            where: where it was written

        Returns:
            the place
        """
        ret:Address|None = None

        if (isinstance(value, dict)):
            ret = self._end_of({"to": value}, "to", where)
        else:
            ret = self.platform.address(fields.number(value, where))

        return ret

    def _read_as_copied(self, span:AddressRange) -> bytes|None:
        """
        Read the user's copy as the copies listed so far will leave it.

        A site in what a copy fills is checked against what is copied
        there, which in a made image is nothing yet.

        Args:
            span: what to read

        Returns:
            the bytes, or None when they cannot be read
        """
        read:image.Image = image.Image(self._originals, self.segments)
        ret:bytes|None = read.read(span)

        for copied in self._copies:
            to:AddressRange = copied["to"]

            if ((to.contains(span.start)) and (span.end <= to.end)):
                distance:int = span.start.offset - to.start.offset
                start:Address = copied["source"].start.plus(distance)
                ret = read.read(
                    AddressRange(start, start.offset + span.length),
                )

        return ret

    def _end_of(self, held:dict[Any, Any], key:str, where:str) -> Address:
        """
        Read one end of a copy: an address, and the image it is in.

        Args:
            held: the copy
            key: from or to
            where: where it was written

        Returns:
            the place
        """
        place:str = f"{where}, {key}"
        end:dict[Any, Any] = fields.mapping(
            fields.needed(held, key, where),
            place,
        )
        fields.known_keys(end, PLACE_KEYS, place)
        bank:str|None = None

        if ("bank" in end):
            bank = fields.text(end["bank"], f"{place}, bank")

        ret:Address = self.address(
            fields.number(fields.needed(end, "address", place), place),
            bank=bank,
        )

        return ret

    def _site(self, block:dict[Any, Any], where:str) -> sites.Site:
        """
        Read a patch's site, and name its exits.

        Args:
            block: the patch
            where: where it was written

        Returns:
            the site

        Raises:
            ValueError: when it says what or to, which a site does not
        """
        for key in ("what", "to", "accept"):
            if (key in block):
                raise ValueError(
                    f"{where}: a site says where and what in site, not {key}"
                )

        ret:sites.Site = sites.read_site(
            fields.mapping(block["site"], f"{where}, site"),
            f"{where}, site",
            self.platform,
            self.symbols,
        )

        if ((ret["label"] is not None) and (ret["change"] != "byte")):
            taken:list[sites.Found] = sites.found(
                ret,
                self.platform.instruction_set,
                self._read_as_copied,
            )
            last:sites.Found = taken[-1]
            self._claim(
                f"{ret['label']}.next",
                last.address.plus(last.length),
                where,
            )

            for instruction in taken:
                if (instruction.goes_to is not None):
                    self._claim(
                        f"{ret['label']}.target",
                        instruction.goes_to,
                        where,
                    )

        return ret

    def _accepts_possible(self, block:dict[Any, Any], where:str) -> bool:
        """
        Read a patch's word on what may be jumps.

        Args:
            block: the patch
            where: where it was written

        Returns:
            whether it accepts them, which unsaid it does not

        Raises:
            ValueError: when it is neither true nor false, or none here
                        could be only possible
        """
        ret:bool = False

        if (POSSIBLE_KEY in block):
            isa:InstructionSet = self.platform.instruction_set

            if (not jumps.lengths_vary(isa)):
                raise ValueError(
                    f"{where}: {POSSIBLE_KEY} means nothing on {isa.name}, " +
                    "where every jump that is found is known to be one"
                )

            ret = fields.flag(
                block[POSSIBLE_KEY],
                f"{where}, {POSSIBLE_KEY}",
            )

        return ret

    def _target(
        self,
        what:str,
        where:str,
    ) -> tuple[values.Variable|None, entries.Function|None]:
        """
        Find the one thing a name in a patch means.

        Args:
            what: the name
            where: where it was written

        Returns:
            the variable or the function

        Raises:
            LookupError: when there is none, or more than one
        """
        variables:list[values.Variable] = []
        functions:list[entries.Function] = []
        source:str = names.as_source(what)

        for variable in self.variables:
            if ((what == variable["name"]) or (source == variable["symbol"])):
                variables.append(variable)

        for function in self.functions:
            if ((what == function["name"]) or (source == function["symbol"])):
                functions.append(function)

        if (len(variables) + len(functions) != 1):
            raise LookupError(
                f"{where}: {what!r} is {len(variables) + len(functions)} " +
                f"things in the map of {self.release}, and one is needed"
            )

        ret:tuple[values.Variable|None, entries.Function|None] = (None, None)

        if (len(variables) == 1):
            ret = (variables[0], None)
        else:
            ret = (None, functions[0])

        return ret

    def _body_for(
        self,
        function:entries.Function,
        written:Optional[Any],
        where:str,
    ) -> str:
        """
        Find the body that is to replace a function.

        Args:
            function: the function
            written: what the patch says, or None
            where: where that was written

        Returns:
            the body's full name in source

        Raises:
            LookupError: when there is no such body
            ValueError: when none is named or it cannot be replaced
        """
        body:str|None = function["body"]

        if (function["found"] is None):
            raise ValueError(
                f"{where}: {function['name']} has no address to replace"
            )

        if (written is not None):
            body = names.as_source(fields.text(written, where))

        if (body is None):
            raise ValueError(f"{where}: it has to say the body, with to")

        if (body not in self.bodies):
            raise LookupError(
                f"{where}: no file of bodies has {body}. They have " +
                (", ".join(self.bodies) or "none")
            )

        ret:str = body

        return ret

    def _check_condition(self, shape:Any, where:str) -> None:
        """
        Refuse a condition that does not resolve.

        Args:
            shape: the condition
            where: where it was written

        Raises:
            LookupError: when it looks at what is not there
            ValueError: when it is misshapen
        """
        for name, value in condition.check(shape, where):
            variable, _ = self._target(name, where)

            if (variable is None):
                raise ValueError(f"{where}: {name} is not a variable")

            # True and False ask whether it is set at all.
            if (not isinstance(value, bool)):
                values.wanted(variable, value, where)

    def _take_new_functions(self) -> None:
        """
        Give every portable body that no patch binds, and something calls,
        a patch that places it in free space. They come first, callees
        before callers, so that each is placed before what calls it.

        Each is given an address that stands for it until it is placed.
        """
        bound:set[str] = set()
        entered:set[str] = set()

        for patch in self.patches:
            if (patch["body"] is not None):
                bound.add(patch["body"])

            if ("vector" in patch):
                entered.add(patch["vector"]["body"])

        # What a vector enters is placed too, if no function binds it.
        self.vector_bodies = entered - bound

        calls:dict[str, set[str]] = {}

        for name, body in self.bodies.items():
            found:set[str] = set()

            for node in statements_in(body.body):
                roots:list[ASTNode] = expressions_of(node)

                # Machine code names what it calls in an operand.
                for operand in getattr(node, "operands", []):
                    roots.extend(getattr(operand, "values", []))

                for root in roots:
                    for part in expression_nodes(root):
                        is_named:bool = isinstance(
                            part,
                            (ASTFunctionCall, ASTReference),
                        )

                        if (is_named):
                            for each in (
                                part.name,
                                names.qualified(body.namespace, part.name),
                            ):
                                if (each in self.bodies):
                                    found.add(each)

            calls[name] = found

        wanted:set[str] = set()
        waiting:list[str] = [
            name for name in self.bodies if (name in bound | entered)
        ]

        # A vector may enter a body written at the machine level too.
        wanted.update(self.vector_bodies)

        while (len(waiting) > 0):
            for each in calls[waiting.pop()]:
                if (
                    (each not in bound) and
                    (each not in wanted) and
                    (self.bodies[each].needs_lowering)
                ):
                    wanted.add(each)
                    waiting.append(each)

        self._take_variables(bound | wanted)

        # The arrays that what is built names go before all of it.
        tables:list[str] = self._take_tables(bound | wanted)
        ordered:list[str] = []

        def visit(name:str) -> None:
            """
            Put a body after the ones it calls.

            Args:
                name: the body
            """
            if (name not in ordered):
                ordered.append(name)

                for each in sorted(calls[name]):
                    if (each in wanted):
                        visit(each)

                ordered.remove(name)
                ordered.append(name)

        for name in sorted(wanted):
            visit(name)

        made:list[Patch] = []

        # What glorp places, only what glorp wrote calls, so where a
        # processor returns in more ways than one it is glorp's to choose.
        convention:str|None = getattr(
            self.platform.instruction_set, "placed_convention", None,
        )

        interrupt:str|None = getattr(
            self.platform.instruction_set, "interrupt_convention", None,
        )

        for index, name in enumerate([*tables, *ordered]):
            here:Address = Address("new", None, index)
            said:str|None = convention

            if ((name in self.vector_bodies) and (interrupt is not None)):
                said = interrupt

            function:entries.Function = entries.Function(
                name=name,
                symbol=name,
                found=AddressRange(here, here.offset),
                fixed_entry=False,
                action="new",
                body=name,
                copy_to=None,
                args=None,
                returns=None,
                convention=said,
                where=name,
            )
            self.new_functions.append(function)
            made.append(Patch(
                name=f"place {name}",
                variable=None,
                function=function,
                value=None,
                body=name,
                when=dict(ALWAYS_WHEN),
                needs=free_space.CODE_NEEDS,
                accepts_possible=False,
                site=None,
                copied=None,
                moving=None,
                writing=None,
                overwrites=False,
                where=name,
            ))

            if (name in self.table_banks):
                made[-1]["bank"] = self.table_banks[name]

        self.patches[:0] = made

    def _take_tables(self, built:set[str]) -> list[str]:
        """
        Give each array that something built names a body of its bytes, to
        be placed in free space.

        Args:
            built: the full names, in source, of the bodies that are built

        Returns:
            the arrays' names as bodies have them

        Raises:
            ValueError: when a function has the name
        """
        ret:list[str] = []
        users:set[str] = set()

        # A body's name has two colons where a constant's user has a dot.
        for name in built:
            users.add(name.replace(names.NAMESPACE_MARK, names.SOURCE_MARK))

        for full in sorted(self.tables):
            table:constants.PlacedTable = self.tables[full]

            if (table["users"].isdisjoint(users)):
                continue

            name:str = names.qualified(table["module"], table["name"])

            if (name in self.bodies):
                raise ValueError(f"{name} is a function and an array")

            body:lexparse.ast.ASTFunctionDef = lexparse.ast.ASTFunctionDef(
                table["name"],
                namespace=table["module"],
                isa=self.platform.instruction_set.name,
            )
            body.add_node(table["data"])
            self.bodies[name] = body
            ret.append(name)

            if (table["bank"] is not None):
                self._check_bank(name, table["bank"])
                self.table_banks[name] = table["bank"]

        return ret

    def _check_bank(self, name:str, bank:str) -> None:
        """
        Check that a bank an array asks for is one: a number, which is the
        high byte of an address, or the name of a bank of the project.

        Args:
            name: the array's name
            bank: what its annotation says

        Raises:
            ValueError: when it is neither
        """
        if (
            (not bank.isdigit()) and
            (not bank.lower().startswith("0x")) and
            (bank not in self.banks) and
            (bank not in self.images)
        ):
            raise ValueError(
                f"{name} asks for the bank {bank}, which is no number and " +
                "no bank of the map"
            )

    def _take_variables(self, built:set[str]) -> None:
        """
        Give each variable that something built names a place in free RAM.

        Args:
            built: the full names, in source, of the bodies that are built

        Raises:
            ValueError: when there is no room, or a variable starts with a
                        value and nothing built sets it
        """
        named:set[str] = set()

        for name in built:
            named.update(source_variables.named_in(
                self.bodies[name].body, self.declared,
            ))

        sets:bool = any(
            (name.replace(names.NAMESPACE_MARK, names.SOURCE_MARK)
             in self._setters)
            for name in built
        )

        for name in sorted(named):
            variable:constants.DeclaredVariable = self.declared[name]

            if ((variable["starts"]) and (not sets)):
                raise ValueError(
                    f"{name} starts with a value, and nothing built calls " +
                    f"{source_variables.START_WORD}() to set it"
                )

        found:dict[str, AddressRange] = source_variables.placed(
            self.declared, named, self.ram, self._ranges(),
        )

        for name, span in found.items():
            variable = self.declared[name]

            if (name in self.symbols):
                raise ValueError(
                    f"{name} is a variable of source and a name in the map"
                )

            self.symbols[name] = span.start
            self._source_variables.append(values.Variable(
                name=names.qualified(variable["module"], variable["name"]),
                symbol=name,
                span=span,
                format=variable["format"],
                byte_order=self.platform.instruction_set.byte_order,
                values={},
                guards=[],
                where=name,
                type=variable["type"],
            ))

    def _ranges(self) -> list[tuple[AddressRange, tuple[str, ...]]]:
        """
        List the map's ranges that variables of source may be put in.

        Returns:
            each, and what it provides

        Raises:
            ValueError: when something else of the map is in one, which a
                        variable put there would be on top of
        """
        ret:list[tuple[AddressRange, tuple[str, ...]]] = []

        for variable in self.variables:
            if ("provides" not in variable):
                continue

            for span, where in self._known_entries():
                if (
                    (where != variable["where"]) and
                    (variable["span"].overlaps(span))
                ):
                    raise ValueError(
                        f"{variable['where']}: {variable['span']} cannot be " +
                        f"a range, as {where} says {span} is something"
                    )

            ret.append((variable["span"], variable["provides"]))

        ret.extend(self._platform_ranges())

        return ret

    def _platform_ranges(self) -> list[tuple[AddressRange, tuple[str, ...]]]:
        """
        List the platform's ranges of RAM, as far as the map says that RAM is
        free: a range is a fact of the machine, and what is free in it is for
        the map to say.

        Returns:
            each stretch of both, and what it provides
        """
        ret:list[tuple[AddressRange, tuple[str, ...]]] = []

        for machine, bank in self._machines_here():
            known:Any = getattr(machine, "ram_ranges", None)

            for span, provides in (known() if (known) else []):
                for stretch in self.ram:
                    shared:AddressRange|None = _shared(
                        _in_bank(span, bank),
                        stretch["span"],
                    )

                    if (
                        (shared is not None) and
                        (stretch["grade"] >= free_space.CODE_NEEDS)
                    ):
                        ret.append((shared, provides))

        return ret

    def _table_variables(self) -> list[values.Variable]:
        """
        Say each placed array is a variable too, which is how portable code
        reads it. It is at no address yet: its name is what is written, and
        the name is bound once it is placed.

        Returns:
            one for each array that has a body
        """
        ret:list[values.Variable] = []

        for table in self.tables.values():
            name:str = names.qualified(table["module"], table["name"])

            if (name in self.bodies):
                here:Address = Address("new", None, 0)
                ret.append(values.Variable(
                    name=name,
                    symbol=name,
                    span=AddressRange(here, table["length"]),
                    format="uint",
                    byte_order=self.platform.instruction_set.byte_order,
                    values={},
                    guards=[],
                    where=name,
                ))

        return ret

    def _bind_bodies(self) -> None:
        """
        Let a body be called by its own name, where that means one place.
        """
        places:dict[str, set[Address]] = {}

        for patch in self.patches:
            if ((patch["body"] is not None) and
                (patch["function"] is not None)):
                places.setdefault(patch["body"], set()).add(
                    patch["function"]["found"].start
                )

        for body, starts in places.items():
            if (len(starts) == 1):
                start:Address = next(iter(starts))

                if (self.symbols.get(body, start) != start):
                    raise ValueError(
                        f"The body {body} has the name of what " +
                        f"{self._symbol_owner[body]} puts somewhere else"
                    )

                self.symbols[body] = start

    def _take_entry_states(self) -> None:
        """
        Gather what is said of the state at each place.

        Raises:
            ValueError: when two say it of one place
        """
        for annotation in self.annotations:
            if (annotation["state"] is not None):
                start:Address = annotation["span"].start

                if (start in self.entry_states):
                    raise ValueError(
                        f"{annotation['where']}: {start} has an entry_state " +
                        "already"
                    )

                self.entry_states[start] = annotation["state"]

    def _replacements(self) -> list[lowering.Replacement]:
        """
        List which bodies go over which functions.

        Returns:
            each, with where it was asked
        """
        ret:list[lowering.Replacement] = []

        for patch in self.patches:
            if ((patch["body"] is not None) and
                (patch["function"] is not None)):
                ret.append(lowering.Replacement(
                    body=patch["body"],
                    function=patch["function"],
                    where=patch["where"],
                ))

        return ret

    def _warn_of_code_as_values(self) -> None:
        """
        Say which variables with values are inside functions.
        """
        for variable in self.variables:
            if (len(variable["values"]) > 0):
                for function in self.functions:
                    found:AddressRange|None = function["found"]

                    if (found is not None):
                        if (variable["span"].overlaps(found)):
                            self.warnings.append(
                                f"{variable['where']}: this is inside " +
                                f"{function['name']}, so it is code. If it " +
                                "grows, make it a function"
                            )

def _without(
    stretch:free_space.Free,
    span:AddressRange,
) -> list[free_space.Free]:
    """
    Take a range out of a stretch of free space.

    Args:
        stretch: the stretch
        span: what is not free after all

    Returns:
        what is left of the stretch: up to two stretches
    """
    ret:list[free_space.Free] = [stretch]
    whole:AddressRange = stretch["span"]

    if (whole.overlaps(span)):
        ret = []

        if (span.start.offset > whole.start.offset):
            before:free_space.Free = dict(stretch)
            before["span"] = AddressRange(whole.start, span.start.offset)
            ret.append(before)

        if (span.end < whole.end):
            after:free_space.Free = dict(stretch)
            after["span"] = AddressRange(
                whole.start.plus(span.end - whole.start.offset),
                whole.end,
            )
            ret.append(after)

    return ret

def _in_bank(span:AddressRange, bank:str|None) -> AddressRange:
    """
    Put a range in an image, when it is in one.

    Args:
        span: the range, in no bank
        bank: the image, or None

    Returns:
        the range, with the image in its addresses
    """
    ret:AddressRange = span

    if (bank is not None):
        ret = AddressRange(
            Address(span.start.space, bank, span.start.offset),
            span.end,
        )

    return ret

def _shared(first:AddressRange, second:AddressRange) -> AddressRange|None:
    """
    Find the places two ranges have in common.

    Args:
        first: a range
        second: another

    Returns:
        what they share, or None when it is nothing
    """
    ret:AddressRange|None = None

    if (first.overlaps(second)):
        start:int = max(first.start.offset, second.start.offset)
        ret = AddressRange(
            first.start.plus(start - first.start.offset),
            min(first.end, second.end),
        )

    return ret

def _bank_of(span:AddressRange|None) -> str|None:
    """
    Say which bank a range is in.

    Args:
        span: the range, or None

    Returns:
        its bank, or None for none or no range
    """
    ret:str|None = None

    if (span is not None):
        ret = span.start.bank

    return ret

def release_of(
    loader:Loader,
    given:set[str],
    wanted:Optional[str]=None,
) -> str:
    """
    Find which release some files are.

    Args:
        loader: the project's files
        given: the files' checksums
        wanted: the release asked for, or None

    Returns:
        the release

    Raises:
        LookupError: when they are none, or could be more than one
    """
    found:list[str] = []
    known:set[str] = set()

    for files in loader.releases.values():
        known.update(files.values())

    # Another project's files may be in the same build.
    ours:set[str] = given & known

    # A release of no files is all made, so it is had with none given.
    for release, files in loader.releases.items():
        is_had:bool = (len(ours) > 0) and (ours <= set(files.values()))

        if ((len(files) == 0) and (len(ours) == 0)):
            is_had = True

        if ((is_had) and (wanted in (None, release))):
            found.append(release)

    if (len(found) == 0):
        raise LookupError(
            f"{loader.path.name} is not for these files. Their SHA-1s " +
            f"are {', '.join(sorted(given)) or 'none, as none were given'}" +
            ", and it knows the releases " + ", ".join(loader.releases)
        )

    if (len(found) > 1):
        raise LookupError(
            f"These files could be {' or '.join(found)}. Say which with " +
            "--release"
        )

    ret:str = found[0]

    return ret
