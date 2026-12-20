"""
Output: patched copies in a folder of their own, and their receipt.

The receipt says what was done and where. It never holds a byte of the game.
The copies do, so both stay on the user's machine. An original is never written
to. See docs/reference/command.md.
"""

import io
import pathlib
from collections.abc import Iterable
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
    patcher,
)
from glorp.snes import header
from glorp.address import (
    Address,
    AddressRange,
)

RECEIPT:str = "glorp.receipt.yaml"
"""
What a receipt's file is called.
"""

RECEIPT_FORMAT:int = 1
"""
The receipt's format, so that a later one can tell.
"""

RECEIPT_NOTE:str = (
    "The files beside this hold the game's own code. They are for this " +
    "machine only: share the project, not these."
)
"""
What every receipt says at its top.
"""

ENCODING:str = "utf-8"
"""
How a receipt is written.
"""

RANGE_PARTS:int = 4
"""
How many parts a range has in a receipt.
"""

PLACE_PARTS:int = 2
"""
How many parts a place in a file has there.
"""

UNFINISHED:str = ".glorp-new"
"""
What a file's name ends with while it is being written.
"""


class GameFile(TypedDict):
    """
    One of the game's files.

    Keys:
        name: what its copy is called
        source: where the original is
        sha1: the original's checksum
    """

    name:str
    source:pathlib.Path
    sha1:str


class MadeFile(TypedDict):
    """
    An image a project makes, which no file of the user's is.

    Keys:
        name: what its file is called
        sha1: its checksum as made
        size: how many bytes it is made
        fill: the byte it is made of
        header: where its cartridge header is, the header's bytes and its
                layout's word, or None
    """

    name:str
    sha1:str
    size:int
    fill:int
    header:tuple[int, bytes, str]|None


class Build:
    """
    A folder of patched copies, or one that is to be.
    """

    def __init__(
        self,
        files:list[GameFile],
        state:patcher.State,
        is_new:bool,
        made:Iterable[MadeFile]=(),
    ) -> None:
        """
        Describe a build.

        Args:
            files: the game's files
            state: them as patched so far
            is_new: whether its folder has no receipt yet
            made: the images made so far
        """
        self.files:list[GameFile] = files
        self.state:patcher.State = state
        self.is_new:bool = is_new
        self.made:list[MadeFile] = list(made)

    def add_made(
        self,
        name:str,
        data:bytes,
        stamp:tuple[int, bytes, str]|None=None,
    ) -> None:
        """
        Take an image a project makes, to be written beside the copies.

        One made already, by its checksum, is kept as it is.

        Args:
            name: what its file is to be called
            data: its bytes as made: all one byte but for the header
            stamp: where its header is, the header and its layout's word

        Raises:
            ValueError: when the name is taken, or it is not all one byte
        """
        sha1:str = image.checksum(data)
        known:bool = False
        taken:set[str] = {RECEIPT.casefold()}

        for game_file in self.files:
            taken.add(game_file["name"].casefold())

        for made in self.made:
            if (made["sha1"] == sha1):
                known = True

            taken.add(made["name"].casefold())

        if (not known):
            plain:bytes = data

            if (stamp is not None):
                plain = (
                    data[:stamp[0]] +
                    (data[:1] * len(stamp[1])) +
                    data[stamp[0] + len(stamp[1]):]
                )

            if ((len(plain) == 0) or (plain.count(plain[0]) != len(plain))):
                raise ValueError(f"{name} is not made all of one byte")

            if (name.casefold() in taken):
                raise ValueError(f"{name} would be two files in the output")

            self.made.append(MadeFile(
                name=_plain_name(name),
                sha1=sha1,
                size=len(data),
                fill=plain[0],
                header=stamp,
            ))

    def save(self, folder:pathlib.Path) -> None:
        """
        Write the copies and the receipt, the receipt last.

        Args:
            folder: where to

        Raises:
            FileExistsError: when a file there is not this build's
            OSError: when they cannot be written
        """
        targets:list[tuple[pathlib.Path, bytes]] = []

        for game_file in self.files:
            targets.append((
                folder / game_file["name"],
                bytes(self.state.current[game_file["sha1"]]),
            ))

        for made in self.made:
            targets.append((folder / made["name"], self._finished(made)))

        targets.append((folder / RECEIPT, self._receipt()))

        if (self.is_new):
            for path, _ in targets:
                if (path.exists()):
                    raise FileExistsError(
                        f"{path} is there already and is not from this " +
                        "build, so nothing was written. Give an empty folder"
                    )

        folder.mkdir(parents=True, exist_ok=True)
        _write_all(targets)
        self.is_new = False

    def _finished(self, made:MadeFile) -> bytes:
        """
        Give a made image as it is written out: with its header's checksum,
        which only the whole image can say.

        Args:
            made: the image

        Returns:
            its bytes

        Raises:
            ValueError: when something was written over the header
        """
        ret:bytes = bytes(self.state.current[made["sha1"]])
        stamp:tuple[int, bytes, str]|None = made["header"]

        if (stamp is not None):
            offset, data, word = stamp
            kept:int = len(data) - len(header.CHECKSUM_FILL)

            if (ret[offset:offset + kept] != data[:kept]):
                raise ValueError(
                    f"something was put over the header of {made['name']}: " +
                    f"end the free space {offset:#x} bytes into the image, " +
                    "or before"
                )

            whole:bytearray = bytearray(ret)
            header.write_checksum(whole, header.MapLayout(word))
            ret = bytes(whole)

        return ret

    def _receipt(self) -> bytes:
        """
        Write out the receipt.

        Returns:
            its bytes
        """
        files:list[dict[str, Any]] = []
        made_files:list[dict[str, Any]] = []
        segments:list[dict[str, Any]] = []
        written:list[dict[str, Any]] = []
        steps:list[dict[str, Any]] = []

        for game_file in self.files:
            files.append({
                "name": game_file["name"],
                "source": str(game_file["source"]),
                "original": game_file["sha1"],
                "patched": image.checksum(
                    self.state.current[game_file["sha1"]]
                ),
            })

        for made in self.made:
            said:dict[str, Any] = {
                "name": made["name"],
                "size": hex(made["size"]),
                "fill": hex(made["fill"]),
                "original": made["sha1"],
                "patched": image.checksum(self._finished(made)),
            }

            if (made["header"] is not None):
                offset, data, word = made["header"]
                said["header"] = {
                    "at": hex(offset),
                    "bytes": data.hex(),
                    "layout": word,
                }

            made_files.append(said)

        for segment in self.state.segments:
            segments.append({
                "file": segment["sha1"],
                "position": hex(segment["position"]),
                "span": _range_out(segment["span"]),
            })

        for record in self.state.written:
            written.append(_written_out(record))

        for step in self.state.steps:
            if (step["outcome"] != patcher.UNCHANGED):
                kept:dict[str, Any] = dict(step)

                # Only written where a patch had some to accept.
                if (step["possible_jumps"] == 0):
                    del kept["possible_jumps"]

                if (step["possible_pointers"] == 0):
                    del kept["possible_pointers"]

                steps.append(kept)

        stream:io.BytesIO = io.BytesIO()
        YAML().dump(
            {
                "glorp_receipt": RECEIPT_FORMAT,
                "note": RECEIPT_NOTE,
                "files": files,
                "made": made_files,
                "steps": steps,
                "written": written,
                "segments": segments,
            },
            stream,
        )
        ret:bytes = stream.getvalue()

        return ret

def started(paths:Iterable[pathlib.Path]) -> Build:
    """
    Start a build from the user's own files.

    Args:
        paths: the files

    Returns:
        the build, with nothing patched

    Raises:
        OSError: when one cannot be read
        ValueError: when two are one file or would have one name
    """
    files:list[GameFile] = []
    originals:dict[str, bytes] = {}
    taken:set[str] = {RECEIPT.casefold()}

    for path in paths:
        sha1, data = image.read_file(path)

        if (sha1 in originals):
            raise ValueError(f"{path} is the same as another file given")

        if (path.name.casefold() in taken):
            raise ValueError(f"{path.name} would be two files in the output")

        taken.add(path.name.casefold())
        originals[sha1] = data
        files.append(GameFile(
            name=path.name,
            source=path.resolve(),
            sha1=sha1,
        ))

    ret:Build = Build(files, patcher.State(originals), True)

    return ret

def resumed(
    folder:pathlib.Path,
    paths:Iterable[pathlib.Path]=(),
) -> Build:
    """
    Carry on from a folder that has a receipt.

    Args:
        folder: the folder
        paths: where the originals are now, if they have moved

    Returns:
        the build as it was left

    Raises:
        LookupError: when an original cannot be found
        OSError: when a file cannot be read
        ValueError: when something has changed since it was left
    """
    receipt:dict[Any, Any] = read_receipt(folder)
    where:str = RECEIPT
    given:dict[str, pathlib.Path] = {}

    for path in paths:
        given[image.read_file(path)[0]] = path

    files:list[GameFile] = []
    originals:dict[str, bytes] = {}
    current:dict[str, bytes] = {}

    for value in fields.listing(fields.needed(receipt, "files", where), where):
        block:dict[Any, Any] = fields.mapping(value, where)
        sha1:str = fields.text(fields.needed(block, "original", where), where)
        game_file:GameFile = GameFile(
            name=_plain_name(fields.needed(block, "name", where)),
            source=given.pop(
                sha1,
                pathlib.Path(
                    fields.text(fields.needed(block, "source", where), where)
                ),
            ),
            sha1=sha1,
        )

        originals[sha1] = _original_of(game_file)
        _check_apart(folder / game_file["name"], game_file["source"])
        current[sha1] = _patched_of(
            folder / game_file["name"],
            fields.needed(block, "patched", where),
        )
        files.append(game_file)

    made_files:list[MadeFile] = []

    for value in fields.listing(receipt.get("made", []), where):
        made:MadeFile = _made_in(fields.mapping(value, where))
        originals[made["sha1"]] = _as_made(made)
        current[made["sha1"]] = _patched_of(
            folder / made["name"],
            fields.needed(value, "patched", where),
        )
        made_files.append(made)

    if (len(given) > 0):
        strangers:list[str] = []

        for path in given.values():
            strangers.append(str(path))

        raise ValueError(
            f"{folder} was not built from {', '.join(strangers)}" +
            ". A build starts with all of the files it is to have"
        )

    state:patcher.State = patcher.State(originals, current)
    _take_history(receipt, state)

    ret:Build = Build(files, state, False, made_files)

    return ret

def has_receipt(folder:pathlib.Path) -> bool:
    """
    Say whether a folder is a build already.

    Args:
        folder: the folder

    Returns:
        True when it has a receipt
    """
    ret:bool = (folder / RECEIPT).is_file()

    return ret

def read_receipt(folder:pathlib.Path) -> dict[Any, Any]:
    """
    Read a folder's receipt.

    Args:
        folder: the folder

    Returns:
        it

    Raises:
        OSError: when it cannot be read
        ValueError: when it is not a receipt
    """
    path:pathlib.Path = folder / RECEIPT
    value:Any = None

    # The library's errors are not ValueErrors.
    try:
        value = YAML(typ="safe", pure=True).load(
            path.read_text(encoding=ENCODING)
        )
    except YAMLError as error:
        raise ValueError(f"{path}: {error}") from error

    ret:dict[Any, Any] = fields.mapping(value, str(path))

    if (ret.get("glorp_receipt") != RECEIPT_FORMAT):
        raise ValueError(f"{path} is not a receipt this glorp can read")

    return ret

def _write_all(targets:list[tuple[pathlib.Path, bytes]]) -> None:
    """
    Write every file aside, then put each in place in order.

    Args:
        targets: the files and their bytes

    Raises:
        OSError: when one cannot be written
    """
    waiting:list[tuple[pathlib.Path, pathlib.Path]] = []

    # A replace never writes into what a hard link shares.
    try:
        for path, data in targets:
            aside:pathlib.Path = path.with_name(path.name + UNFINISHED)

            with aside.open("xb") as stream:
                waiting.append((aside, path))
                stream.write(data)

        for aside, path in waiting:
            aside.replace(path)
    finally:
        for aside, _ in waiting:
            aside.unlink(missing_ok=True)

def _plain_name(value:Any) -> str:
    """
    Take a file's name from a receipt, which cannot be a path.

    Args:
        value: what was written

    Returns:
        the name

    Raises:
        ValueError: when it would lead out of the folder
    """
    ret:str = fields.text(value, RECEIPT)

    if (
        (ret in (".", "..")) or
        (ret.casefold() == RECEIPT.casefold()) or
        (pathlib.PureWindowsPath(ret).name != ret) or
        (pathlib.PurePosixPath(ret).name != ret)
    ):
        raise ValueError(f"{RECEIPT}: {ret!r} is not a plain file name")

    return ret

def _as_made(made:MadeFile) -> bytes:
    """
    Give a made image's bytes as they were made.

    Args:
        made: the image

    Returns:
        them
    """
    ret:bytes = bytes([made["fill"]]) * made["size"]

    if (made["header"] is not None):
        offset, data, _ = made["header"]
        ret = ret[:offset] + data + ret[offset + len(data):]

    return ret

def _made_in(block:dict[Any, Any]) -> MadeFile:
    """
    Read a made image from a receipt, and make it again to check it.

    Args:
        block: what the receipt says of it

    Returns:
        it

    Raises:
        ValueError: when it is misshapen or is not what it says
    """
    size:int = fields.number(fields.needed(block, "size", RECEIPT), RECEIPT)
    fill:int = fields.number(fields.needed(block, "fill", RECEIPT), RECEIPT)
    sha1:str = fields.text(
        fields.needed(block, "original", RECEIPT),
        RECEIPT,
    )

    if ((size <= 0) or (fill < 0) or (fill > 0xFF)):
        raise ValueError(f"{RECEIPT}: a made image is a byte, some times")

    stamp:tuple[int, bytes, str]|None = None

    if ("header" in block):
        said:dict[Any, Any] = fields.mapping(block["header"], RECEIPT)
        stamp = (
            fields.number(fields.needed(said, "at", RECEIPT), RECEIPT),
            bytes.fromhex(
                fields.text(fields.needed(said, "bytes", RECEIPT), RECEIPT)
            ),
            fields.text(fields.needed(said, "layout", RECEIPT), RECEIPT),
        )

    ret:MadeFile = MadeFile(
        name=_plain_name(fields.needed(block, "name", RECEIPT)),
        sha1=sha1,
        size=size,
        fill=fill,
        header=stamp,
    )

    if (image.checksum(_as_made(ret)) != sha1):
        raise ValueError(
            f"{RECEIPT}: {hex(size)} bytes of {hex(fill)} are not {sha1}"
        )

    return ret

def _check_apart(copy:pathlib.Path, original:pathlib.Path) -> None:
    """
    Refuse a receipt whose copy is the original itself.

    Args:
        copy: where the copy is
        original: where the original is

    Raises:
        ValueError: when they are one file
    """
    if (copy.is_file()):
        if (copy.samefile(original)):
            raise ValueError(f"{copy} is the original, which is never written")

def _original_of(game_file:GameFile) -> bytes:
    """
    Read an original, which has to be the one it was.

    Args:
        game_file: the file

    Returns:
        its bytes

    Raises:
        LookupError: when it is not there or is not that one
    """
    path:pathlib.Path = game_file["source"]

    if (not path.is_file()):
        raise LookupError(
            f"The original of {game_file['name']} is not at {path}. Give " +
            "it with --game"
        )

    sha1, data = image.read_file(path)

    if (sha1 != game_file["sha1"]):
        raise LookupError(
            f"{path} is no longer the original of {game_file['name']}. " +
            "Give that with --game"
        )

    ret:bytes = data

    return ret

def _patched_of(path:pathlib.Path, expected:Any) -> bytes:
    """
    Read a patched copy, which has to be as it was left.

    Args:
        path: the copy
        expected: its checksum then

    Returns:
        its bytes

    Raises:
        ValueError: when something else has changed it
    """
    sha1, data = image.read_file(path)

    if (sha1 != expected):
        raise ValueError(
            f"{path} has changed since glorp wrote it, so its receipt no " +
            "longer says what it is. Build again into an empty folder"
        )

    ret:bytes = data

    return ret

def _take_history(receipt:dict[Any, Any], state:patcher.State) -> None:
    """
    Read what was done into a state.

    Args:
        receipt: the receipt
        state: the state, which is changed
    """
    where:str = RECEIPT

    for value in fields.listing(receipt.get("segments"), where):
        block:dict[Any, Any] = fields.mapping(value, where)
        state.segments.append(image.Segment(
            sha1=fields.text(fields.needed(block, "file", where), where),
            position=fields.number(
                fields.needed(block, "position", where),
                where,
            ),
            span=_range_in(fields.needed(block, "span", where)),
        ))

    for value in fields.listing(receipt.get("written"), where):
        state.written.append(_written_in(fields.mapping(value, where)))

    for value in fields.listing(receipt.get("steps"), where):
        step:dict[Any, Any] = fields.mapping(value, where)
        state.steps.append(patcher.Step(
            patch=fields.needed(step, "patch", where),
            release=fields.needed(step, "release", where),
            outcome=fields.needed(step, "outcome", where),
            grade=step.get("grade"),
            possible_jumps=fields.number(
                step.get("possible_jumps", 0),
                f"{where}, possible_jumps",
            ),
            possible_pointers=fields.number(
                step.get("possible_pointers", 0),
                f"{where}, possible_pointers",
            ),
        ))

def _range_out(span:AddressRange) -> list[Any]:
    """
    Write a range for a receipt.

    Args:
        span: the range

    Returns:
        its space, bank, start and end
    """
    start:Address = span.start
    ret:list[Any] = [start.space, start.bank, hex(start.offset), hex(span.end)]

    return ret

def _range_in(value:Any) -> AddressRange:
    """
    Read a range from a receipt.

    Args:
        value: what was written

    Returns:
        the range

    Raises:
        ValueError: when it is not one
    """
    parts:list[Any] = fields.listing(value, RECEIPT)

    if (len(parts) != RANGE_PARTS):
        raise ValueError(f"{RECEIPT}: a range has four parts")

    space, bank, start, end = parts
    ret:AddressRange = AddressRange(
        Address(space, bank, fields.number(start, RECEIPT)),
        fields.number(end, RECEIPT),
    )

    return ret

def _written_out(record:patcher.Written) -> dict[str, Any]:
    """
    Write what one patch wrote, which is where and never what.

    Args:
        record: the record

    Returns:
        it, as plain values
    """
    place:image.Place = record["place"]
    ret:dict[str, Any] = {
        "patch": record["patch"],
        "kind": record["kind"],
        "span": _range_out(record["span"]),
        "file": place["sha1"],
        "bytes": [hex(place["start"]), hex(place["end"])],
    }

    # A variable has no code to check again.
    if (record["kind"] == patcher.FUNCTION):
        ret["runs"] = []
        ret["entered"] = []
        ret["was"] = []

        for run in record["runs"]:
            ret["runs"].append(_range_out(run))

        for address in record["entered"]:
            ret["entered"].append(
                _range_out(AddressRange(address, address.offset))
            )

        for found in record["was"]:
            ret["was"].append(_range_out(found))

        if (len(record["starts"]) > 0):
            ret["starts"] = list(record["starts"])

    return ret

def _written_in(block:dict[Any, Any]) -> patcher.Written:
    """
    Read what one patch wrote.

    Args:
        block: what was written

    Returns:
        the record

    Raises:
        ValueError: when it is not one
    """
    where:str = RECEIPT
    kind:str = fields.text(fields.needed(block, "kind", where), where)
    place:list[Any] = fields.listing(
        fields.needed(block, "bytes", where),
        where,
    )
    lists:dict[str, list[AddressRange]] = {}

    if (kind not in (
        patcher.VARIABLE,
        patcher.FUNCTION,
        patcher.SITE,
        patcher.COPIED,
        patcher.MOVED,
        patcher.ENTRY_MOVED,
        patcher.PLACED,
        patcher.REPOINTED,
        patcher.DATA,
    )):
        raise ValueError(f"{where}: {kind!r} is no kind of write")

    if (len(place) != PLACE_PARTS):
        raise ValueError(f"{where}: a write has a start and an end")

    for key in ("runs", "entered", "was"):
        lists[key] = []

        for value in fields.listing(block.get(key), where):
            lists[key].append(_range_in(value))

    starts:list[int] = []

    for value in fields.listing(block.get("starts"), where):
        starts.append(fields.number(value, where))

    ret:patcher.Written = patcher.Written(
        patch=fields.needed(block, "patch", where),
        kind=kind,
        span=_range_in(fields.needed(block, "span", where)),
        place=image.Place(
            sha1=fields.needed(block, "file", where),
            start=fields.number(place[0], where),
            end=fields.number(place[1], where),
        ),
        runs=lists["runs"],
        entered=[point.start for point in lists["entered"]],
        was=lists["was"],
        starts=starts,
    )

    return ret
