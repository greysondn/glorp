"""
The loader: gathers a project's files, before any release is chosen.

It knows the shape of a file and nothing of what is in one. glorp.project
reads the entries, as what they mean depends on the release. See
docs/reference/files/index.md.
"""

import pathlib
from collections.abc import Mapping
from typing import (
    Any,
    NotRequired,
    Optional,
    TypedDict,
)

from ruamel.yaml import (
    YAML,
    YAMLError,
)

from glorp import (
    annotated,
    fields,
    image,
)

FILE_KEYS:tuple[str, ...] = (
    "annotations",
    "bodies",
    "classes",
    "functions",
    "imports",
    "include",
    "meta",
    "patches",
    "settings",
    "sources",
    "variables",
)
"""
What may be at the top of a file.
"""

MODULE_SUFFIX:str = ".glorp"
"""
What a file of bodies' name ends in.
"""

ENTRY_LISTS:tuple[str, ...] = (
    "classes",
    "annotations",
    "functions",
    "patches",
    "variables",
)
"""
The lists that projects are made of.
"""

META_KEYS:tuple[str, ...] = (
    "namespace",
    "banks",
    "defaults",
    "game",
    "images",
    "load_extra",
    "platform",
    "regions",
    "versions",
    "workspaces",
)
"""
What may be in meta.
"""

LIBRARY_PREFIX:str = "glorp:"
"""
What starts an include of a file that ships with glorp, as in
glorp:nes_snes/shims.yaml, which is under LIBRARY.
"""

LIBRARY:pathlib.Path = pathlib.Path(__file__).parent / "runtime"
"""
Where the files that ship with glorp are: code that runs on the target, as
the NES's shims on the SNES. It is always a source root, so its modules are
named from it, as nes_snes.shims.
"""

ENCODING:str = "utf-8-sig"
"""
How the files are read: UTF-8, with or without a mark at the start.
"""


class Entry(TypedDict):
    """
    One entry, as written.

    Keys:
        value: what was written
        is_library: whether a file that ships with glorp wrote it
        is_method: whether it was made of a class's method
        where: where, for a message
    """

    value:Any
    where:str
    is_library:NotRequired[bool]
    is_method:NotRequired[bool]


NAMED_LISTS:tuple[str, ...] = ("classes", "functions", "variables")
"""
The lists whose entries take their file's namespace.
"""


class BodyFile(TypedDict):
    """
    One file of bodies, a module a build starts from.

    Keys:
        path: the file
    """

    path:pathlib.Path


class Loader:
    """
    Gathers a project: a data file and all that it includes.
    """

    def __init__(
        self,
        path:pathlib.Path,
        texts:Optional[Mapping[pathlib.Path, str]]=None,
        is_whole:bool=True,
    ) -> None:
        """
        Gather a project, from files or from text held in memory.

        Args:
            path: the project's file
            texts: files' text by their paths, read in place of what is on
                   disk, or None to read only the disk. A path is as the
                   project would find it, and is compared once resolved
            is_whole: False for files that only annotate, which need
                      say neither a platform nor releases

        Raises:
            OSError: when a file cannot be read
            ValueError: when one is not shaped as a data file is
        """
        self.path:pathlib.Path = path
        self._texts:dict[pathlib.Path, str] = {}

        if (texts is not None):
            for named, text in texts.items():
                self._texts[pathlib.Path(named).resolve()] = text

        self.game:str = ""
        self.platform:str = ""
        self.releases:dict[str, dict[str, str]] = {}
        self.defaults:dict[str, Any] = {}
        self.banks:list[Entry] = []
        self.images:list[Entry] = []
        self.free:list[Entry] = []
        self.labeled:list[Entry] = []
        self.load_extra:list[Entry] = []
        self.bodies:list[BodyFile] = []
        self.sources:list[pathlib.Path] = []
        self._body_folders:list[pathlib.Path] = []
        self.entries:dict[str, list[Entry]] = {}
        self.settings:dict[str, int] = {}
        self.imports:list[Entry] = []
        self._seen:set[pathlib.Path] = set()

        for name in ENTRY_LISTS:
            self.entries[name] = []

        self._take_file(path)
        self._take_classes()

        if (is_whole and (self.platform == "")):
            raise ValueError(
                f"{path}: no file here says the platform, in meta. Does " +
                "it need to include the game's map?"
            )

        if (is_whole and (len(self.releases) == 0)):
            raise ValueError(
                f"{path}: no file here lists the game's releases, in " +
                "meta's versions. glorp identify prints what to paste"
            )

    def _take_file(self, path:pathlib.Path) -> None:
        """
        Read one file, after what it includes.

        Args:
            path: the file

        Raises:
            ValueError: when it is not shaped as a data file is
        """
        real:pathlib.Path = path.resolve()

        if (real not in self._seen):
            self._seen.add(real)
            where:str = path.name
            block:dict[Any, Any] = fields.mapping(
                _read_yaml(path, self.text_of(path)),
                where,
            )
            fields.known_keys(block, FILE_KEYS, where)

            # What is included is read first, so this file can build on it.
            for other in fields.listing(block.get("include"), where):
                self._take_file(
                    _included(path, fields.text(other, f"{where}, include"))
                )

            if (block.get("meta") is not None):
                self._take_meta(block["meta"], f"{where}, meta")

            self._take_sources(path, block.get("sources"), where)
            self._take_bodies(path, block.get("bodies"), where)
            self._take_settings(block.get("settings"), f"{where}, settings")

            for other in fields.listing(block.get("imports"), where):
                self._take_imports(
                    path.parent / fields.text(other, f"{where}, imports")
                )

            for name in ENTRY_LISTS:
                entries:list[Entry] = _entries(
                    block.get(name), f"{where}, {name}"
                )

                if (name in NAMED_LISTS):
                    _give_namespace(entries, block.get("meta"))

                # Documentation tells what people wrote, not the machine.
                if (real.is_relative_to(LIBRARY.resolve())):
                    for entry in entries:
                        entry["is_library"] = True

                self.entries[name].extend(entries)

    def _take_classes(self) -> None:
        """
        Read the classes, make a function of each method, and write the types
        that name a class as the rest of the project reads them.

        Raises:
            ValueError: when a class or what names one is misshapen
        """
        self.classes:dict[str, annotated.AnnotatedClass] = (
            annotated.classes_in(self.entries["classes"])
        )

        for entry in self.entries["functions"]:
            block:Any = entry["value"]

            if (isinstance(block, dict)):
                entry["value"] = dict(block)
                annotated.arguments_in_source(
                    entry["value"],
                    str(block.get("namespace") or ""),
                    self.classes,
                    entry["where"],
                )

        self.entries["functions"].extend(
            Entry(value=made["value"], where=made["where"], is_method=True)
            for made in annotated.method_entries(self.classes)
        )

        for entry in self.entries["variables"]:
            block = entry["value"]

            if ((not isinstance(block, dict)) or ("type" not in block)):
                continue

            namespace:str = str(block.get("namespace") or "")
            type_:str = fields.text(block["type"], entry["where"])
            named:str = annotated.in_source(type_, namespace, self.classes)
            element:str = named.split("[", 1)[0]
            block = dict(block)

            if (element in self.classes):
                module, short = element.rsplit(".", 1)
                block["type"] = (
                    f"{module}::{short}{named[len(element):]}"
                )

            if ("length" not in block):
                block["length"] = annotated.size_of(
                    type_.replace("::", "."),
                    namespace,
                    self.classes,
                    entry["where"],
                )

            # A variable's type is how a struct or an array is said. One
            # number is said by its length and format.
            if (annotated.number_format(named) is not None):
                del block["type"]
                block.setdefault("format", annotated.number_format(type_))

            entry["value"] = block

    def text_of(self, path:pathlib.Path) -> str:
        """
        Read a file of the project, from memory if it was given there.

        Args:
            path: the file

        Returns:
            its text

        Raises:
            OSError: when it is not held and cannot be read
        """
        real:pathlib.Path = path.resolve()
        ret:str = ""

        if (real in self._texts):
            ret = self._texts[real]
        else:
            ret = path.read_text(encoding=ENCODING)

        return ret

    def _take_imports(self, path:pathlib.Path) -> None:
        """
        Read a plain file of names, one to a line: a name, its address,
        and the image it is in if it is in one. A # starts a comment.

        Args:
            path: the file

        Raises:
            ValueError: when a line is not shaped so
        """
        lines:list[str] = self.text_of(path).splitlines()

        for number, line in enumerate(lines, start=1):
            where:str = f"{path.name} line {number}"
            words:list[str] = line.split("#", 1)[0].split()

            if (len(words) > 0):
                if ((len(words) < 2) or (len(words) > 3)):
                    raise ValueError(
                        f"{where}: a line is a name, an address and maybe " +
                        "an image"
                    )

                held:dict[str, Any] = {
                    "name": words[0],
                    "address": fields.number(words[1], where),
                    "bank": None,
                }

                if (len(words) == 3):
                    held["bank"] = words[2]

                self.imports.append(Entry(value=held, where=where))

    def _take_settings(self, value:Any, where:str) -> None:
        """
        Read the values a build is given unless it is told others.

        Args:
            value: the settings, by name, or None
            where: where they were written

        Raises:
            ValueError: when one is said twice
        """
        if (value is not None):
            for name, number in fields.mapping(value, where).items():
                key:str = fields.text(name, where)

                if (key in self.settings):
                    raise ValueError(f"{where}: {key} is set twice")

                self.settings[key] = fields.number(number, f"{where}, {key}")

    def _take_meta(self, value:Any, where:str) -> None:
        """
        Read a header.

        Args:
            value: what was written
            where: where it was written

        Raises:
            ValueError: when it disagrees with another file's
        """
        meta:dict[Any, Any] = fields.mapping(value, where)
        fields.known_keys(meta, META_KEYS, where)

        if ("game" in meta):
            self.game = _agreed(
                self.game,
                fields.text(meta["game"], f"{where}, game"),
                f"{where}, game",
            )

        if ("platform" in meta):
            self.platform = _agreed(
                self.platform,
                fields.text(meta["platform"], f"{where}, platform").lower(),
                f"{where}, platform",
            )

        if (meta.get("versions") is not None):
            self._take_releases(meta["versions"], f"{where}, versions")

        if (meta.get("regions") is not None):
            self._take_regions(meta["regions"], f"{where}, regions")

        if (meta.get("defaults") is not None):
            self.defaults.update(
                fields.mapping(meta["defaults"], f"{where}, defaults")
            )

        self.banks.extend(_entries(meta.get("banks"), f"{where}, banks"))
        self.images.extend(_entries(meta.get("images"), f"{where}, images"))
        self.load_extra.extend(
            _entries(meta.get("load_extra"), f"{where}, load_extra")
        )

    def _take_releases(self, value:Any, where:str) -> None:
        """
        Read the releases and their files' checksums.

        Args:
            value: what was written
            where: where it was written

        Raises:
            ValueError: when one is not a SHA-1, or disagrees
        """
        for release, block in fields.mapping(value, where).items():
            name:str = fields.text(release, where)
            place:str = f"{where}, {name}"
            held:dict[Any, Any] = fields.mapping(block, place)
            fields.known_keys(held, ("files",), place)
            files:dict[str, str] = self.releases.setdefault(name, {})

            for key, written in fields.mapping(
                fields.needed(held, "files", place),
                place,
            ).items():
                # A number is what forty digits with no letter become.
                if (not image.is_checksum(str(written).lower())):
                    raise ValueError(
                        f"{place}, {key}: expected a SHA-1, 40 hex " +
                        f"digits, found {fields.shown(written)}"
                    )

                files[fields.text(key, place)] = _agreed(
                    files.get(key, ""),
                    str(written).lower(),
                    f"{place}, {key}",
                )

    def _take_regions(self, value:Any, where:str) -> None:
        """
        Read the stretches that are labeled or free.

        Args:
            value: what was written
            where: where it was written
        """
        for region, block in fields.mapping(value, where).items():
            place:str = f"{where}, {region}"
            held:dict[Any, Any] = fields.mapping(block, place)
            fields.known_keys(held, ("free", "labeled"), place)

            self.free.extend(_entries(held.get("free"), f"{place}, free"))
            self.labeled.extend(
                _entries(held.get("labeled"), f"{place}, labeled")
            )

    def _take_bodies(
        self,
        path:pathlib.Path,
        value:Any,
        where:str,
    ) -> None:
        """
        Note the files of bodies.

        Args:
            path: the file that names them
            value: what was written
            where: where it was written
        """
        for entry in _entries(value, f"{where}, bodies"):
            place:str = entry["where"]
            held:dict[Any, Any] = fields.mapping(entry["value"], place)
            # A module's name is its path, so the file cannot say another.
            if ("namespace" in held):
                raise ValueError(
                    f"{place}: a file of bodies is the module its path " +
                    "names under a source root, so it says no namespace. " +
                    "Move the file, or name its root in sources"
                )

            fields.known_keys(held, ("file",), place)
            body:BodyFile = BodyFile(
                path=(
                    path.parent /
                    fields.text(fields.needed(held, "file", place), place)
                ).resolve(),
            )

            if (body not in self.bodies):
                self.bodies.append(body)

            # What ships with glorp is named from its own root.
            is_library:bool = path.resolve().is_relative_to(
                LIBRARY.resolve()
            )

            if (
                (not is_library) and
                (path.parent.resolve() not in self._body_folders)
            ):
                self._body_folders.append(path.parent.resolve())

    def _take_sources(
        self,
        path:pathlib.Path,
        value:Any,
        where:str,
    ) -> None:
        """
        Note the folders modules are found in.

        Args:
            path: the file that names them
            value: what was written
            where: where it was written
        """
        for folder in fields.listing(value, where):
            root:pathlib.Path = (
                path.parent / fields.text(folder, f"{where}, sources")
            ).resolve()

            if (root not in self.sources):
                self.sources.append(root)

    def roots(self) -> list[pathlib.Path]:
        """
        Give the folders modules are found in.

        Returns:
            those sources names, or else the folder of each file that names
            bodies, and then where what ships with glorp is
        """
        ret:list[pathlib.Path] = list(self.sources)

        if (len(ret) == 0):
            ret = list(self._body_folders)

        if (LIBRARY.resolve() not in ret):
            ret.append(LIBRARY.resolve())

        return ret

    def module_of(self, path:pathlib.Path) -> str:
        """
        Name the module a file is.

        Args:
            path: the file

        Returns:
            its path under the root it is in, with dots, and no suffix

        Raises:
            ValueError: when it is under no root, under two as two names,
                        or not a file of bodies
        """
        real:pathlib.Path = path.resolve()
        found:list[str] = []

        if (real.suffix != MODULE_SUFFIX):
            raise ValueError(
                f"{path.name}: a file of bodies ends in {MODULE_SUFFIX}"
            )

        for root in self.roots():
            if (real.is_relative_to(root)):
                parts:tuple[str, ...] = real.relative_to(root).parts
                found.append(".".join(parts)[:-len(MODULE_SUFFIX)])

        if (len(found) == 0):
            raise ValueError(
                f"{path}: is under no source root. They are " +
                ", ".join(str(root) for root in self.roots())
            )

        # The deepest root is the one meant: sources may nest.
        ret:str = min(found, key=len)

        return ret

    def find_module(self, module:str) -> pathlib.Path|None:
        """
        Find the file of a module under the roots.

        Args:
            module: its full name

        Returns:
            the file, or None where no root has it

        Raises:
            ValueError: when two roots have it
        """
        found:list[pathlib.Path] = []
        relative:pathlib.Path = pathlib.Path(
            *module.split(".")
        ).with_suffix(MODULE_SUFFIX)

        for root in self.roots():
            candidate:pathlib.Path = (root / relative).resolve()

            if ((candidate in self._texts) or (candidate.is_file())):
                found.append(candidate)

        if (len(found) > 1):
            raise ValueError(
                f"{module} is in two source roots: " +
                ", ".join(str(path) for path in found)
            )

        ret:pathlib.Path|None = None

        if (len(found) == 1):
            ret = found[0]

        return ret

def _included(path:pathlib.Path, written:str) -> pathlib.Path:
    """
    Find a file that another includes.

    Args:
        path: the file that includes it
        written: what it wrote: a path from its own folder, or one that
                 ships with glorp, after LIBRARY_PREFIX

    Returns:
        the file
    """
    ret:pathlib.Path = path.parent / written

    if (written.startswith(LIBRARY_PREFIX)):
        ret = LIBRARY / written[len(LIBRARY_PREFIX):]

    return ret

def _read_yaml(path:pathlib.Path, text:str) -> Any:
    """
    Read one file of YAML, building nothing but plain values.

    Args:
        path: the file, for a message
        text: what is in it

    Returns:
        what is in it

    Raises:
        ValueError: when it is not YAML
    """
    yaml:YAML = YAML(typ="safe", pure=True)
    ret:Any = None

    # The library's errors are not ValueErrors, and do not name the file.
    try:
        ret = yaml.load(text)
    except YAMLError as error:
        raise ValueError(f"{path}: {error}") from error

    return ret

def _give_namespace(entries:list, meta:Any) -> None:
    """
    Put a file's own namespace on each of its entries that says none.

    Args:
        entries: the entries, which are changed
        meta: the file's meta, or None
    """
    if (isinstance(meta, dict) and (meta.get("namespace") is not None)):
        for entry in entries:
            block:Any = entry["value"]

            if (isinstance(block, dict) and ("namespace" not in block)):
                entry["value"] = {**block, "namespace": meta["namespace"]}


def _entries(value:Any, where:str) -> list[Entry]:
    """
    Take a list, noting where each thing in it was.

    Args:
        value: what was written
        where: where it was written

    Returns:
        the entries
    """
    ret:list[Entry] = []

    for number, item in enumerate(fields.listing(value, where), start=1):
        place:str = f"{where} {number}"

        # A name finds an entry quicker than its number does.
        if (isinstance(item, dict)):
            if ("name" in item):
                place = f"{place} ({item['name']})"

        ret.append(Entry(value=item, where=place))

    return ret

def _agreed(held:str, found:str, where:str) -> str:
    """
    Take a fact that every file has to agree on.

    Args:
        held: what the files before said, or nothing
        found: what this one says
        where: where it says it

    Returns:
        the fact

    Raises:
        ValueError: when they differ
    """
    if ((held != "") and (held != found)):
        raise ValueError(
            f"{where}: this says {found!r} and another file says {held!r}"
        )

    ret:str = found

    return ret
