"""
The loader: gathers a project's files, before any release is chosen.

It knows the shape of a file and nothing of what is in one. glorp.project
reads the entries, as what they mean depends on the release. See
docs/data-formats.md.
"""

import pathlib
from typing import (
    Any,
    TypedDict,
)

from ruamel.yaml import (
    YAML,
    YAMLError,
)

from glorp import (
    fields,
    image,
)

FILE_KEYS:tuple[str, ...] = (
    "annotations",
    "bodies",
    "functions",
    "include",
    "meta",
    "patches",
    "settings",
    "variables",
)
"""
What may be at the top of a file.
"""

ENTRY_LISTS:tuple[str, ...] = (
    "annotations",
    "functions",
    "patches",
    "variables",
)
"""
The lists that projects are made of.
"""

META_KEYS:tuple[str, ...] = (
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

ENCODING:str = "utf-8-sig"
"""
How the files are read: UTF-8, with or without a mark at the start.
"""


class Entry(TypedDict):
    """
    One entry, as written.

    Keys:
        value: what was written
        where: where, for a message
    """

    value:Any
    where:str


class BodyFile(TypedDict):
    """
    One file of bodies.

    Keys:
        path: the file
        namespace: what its functions are in
    """

    path:pathlib.Path
    namespace:str


class Loader:
    """
    Gathers a project: a data file and all that it includes.
    """

    def __init__(self, path:pathlib.Path) -> None:
        """
        Gather a project.

        Args:
            path: the project's file

        Raises:
            OSError: when a file cannot be read
            ValueError: when one is not shaped as a data file is
        """
        self.path:pathlib.Path = path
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
        self.entries:dict[str, list[Entry]] = {}
        self.settings:dict[str, int] = {}
        self._seen:set[pathlib.Path] = set()

        for name in ENTRY_LISTS:
            self.entries[name] = []

        self._take_file(path)

        if (self.platform == ""):
            raise ValueError(
                f"{path}: no file here says the platform, in meta. Does " +
                "it need to include the game's map?"
            )

        if (len(self.releases) == 0):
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
            block:dict[Any, Any] = fields.mapping(_read_yaml(path), where)
            fields.known_keys(block, FILE_KEYS, where)

            # What is included is read first, so this file can build on it.
            for other in fields.listing(block.get("include"), where):
                self._take_file(
                    path.parent / fields.text(other, f"{where}, include")
                )

            if (block.get("meta") is not None):
                self._take_meta(block["meta"], f"{where}, meta")

            self._take_bodies(path, block.get("bodies"), where)
            self._take_settings(block.get("settings"), f"{where}, settings")

            for name in ENTRY_LISTS:
                self.entries[name].extend(
                    _entries(block.get(name), f"{where}, {name}")
                )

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
            fields.known_keys(held, ("file", "namespace"), place)
            namespace:str = ""

            if (held.get("namespace") is not None):
                namespace = fields.text(held["namespace"], place)

            body:BodyFile = BodyFile(
                path=(
                    path.parent /
                    fields.text(fields.needed(held, "file", place), place)
                ).resolve(),
                namespace=namespace,
            )

            if (body not in self.bodies):
                self.bodies.append(body)

def _read_yaml(path:pathlib.Path) -> Any:
    """
    Read one file of YAML, building nothing but plain values.

    Args:
        path: the file

    Returns:
        what is in it

    Raises:
        ValueError: when it is not YAML
    """
    yaml:YAML = YAML(typ="safe", pure=True)
    ret:Any = None

    # The library's errors are not ValueErrors, and do not name the file.
    try:
        ret = yaml.load(path.read_text(encoding=ENCODING))
    except YAMLError as error:
        raise ValueError(f"{path}: {error}") from error

    return ret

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
