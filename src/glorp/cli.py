"""
The glorp command.

It is the edge of the program: the one place that knows every machine. See
docs/how/apply.md.
"""

import argparse
import io
import logging
import pathlib
import sys
from collections.abc import (
    Mapping,
    Sequence,
)
from typing import Optional

from glorp import (
    decoder,
    diagnostic,
    entries,
    gbc,
    image,
    lexparse,
    modules,
    nes,
    output,
    patcher,
    project,
    psx,
    snes,
)
from glorp.address import AddressRange
from glorp.contract import Platform
from glorp.lexparse.ast import ASTFunctionDef
from glorp.loader import Loader

LOG:logging.Logger = logging.getLogger("glorp")
"""
Where warnings and errors go.
"""

PLATFORMS:dict[str, type[Platform]] = {
    psx.platform.NAME: psx.platform.Platform,
    snes.platform.NAME: snes.platform.Platform,
    snes.apu.NAME: snes.apu.Platform,
}
"""
Each machine a build may be for, by what meta's platform calls it.
"""

MACHINES:dict[str, type[Platform]] = {
    **PLATFORMS,
    nes.platform.NAME: nes.platform.Platform,
    gbc.platform.NAME: gbc.platform.Platform,
}
"""
Each machine an image may be of: those a build may be for, and those code
is only read from to be translated, as the NES and the Game Boy.
"""

FAILED:int = 1
"""
The exit status when nothing was done because something was wrong.
"""

MAIN_FILE:str = "main"
"""
The key identify suggests for a file that says where it loads.
"""

DECODED_NOTE:str = (
    "This records the game's own code, so keep it on this machine"
)
"""
What decode says each time.
"""

NOT_RAISED_NOTE:str = (
    "Not all of the function is sums and copies of variables, so it is " +
    "left as instructions"
)
"""
What decode says when it was asked for portable statements and could not
give them.
"""

BYTE_BITS:int = 8
"""
Bits in a byte.
"""


def apply_command(options:argparse.Namespace) -> None:
    """
    Apply patches and projects, in order, and write all or nothing.

    Args:
        options: the arguments

    Raises:
        ValueError: when they do not say enough
    """
    if ((len(options.patch) > 0) and (len(options.project) > 1)):
        raise ValueError("--patch picks from one project, so give one")

    if ((options.output is None) and (not options.dry_run)):
        raise ValueError("Say where the copies go with --output")

    sources:list[Loader] = []

    for path in options.project:
        sources.append(Loader(path))

    build:output.Build = _build_for(options, sources)
    before:int = len(build.state.steps)
    chosen:list[str]|None = None

    if (len(options.patch) > 0):
        chosen = options.patch

    # Each is read against the files as they came, and applied over the last.
    for source in sources:
        opened:project.Project = _opened(
            source,
            build.state.originals,
            options.release,
            options.warnings,
        )

        # A made image is written beside the copies, named for the image.
        for name, sha1 in opened.images.items():
            if (sha1 in opened.made):
                build.add_made(
                    name + opened.platform.made_extension,
                    opened.made[sha1],
                    opened.headers.get(sha1),
                )

        build.state = patcher.Patcher(opened, build.state).apply(chosen)

    steps:list[patcher.Step] = build.state.steps[before:]
    changed:bool = False

    for step in steps:
        _print_step(step)

        if (step["outcome"] == patcher.APPLIED):
            changed = True

    if (len(steps) == 0):
        LOG.warning("there was nothing to apply")

    if (options.dry_run):
        print("dry run: nothing was written")
    elif ((not changed) and (not build.is_new)):
        print(f"{options.output} was like that already")
    else:
        build.save(options.output)
        print(f"wrote {options.output}")

def identify_command(options:argparse.Namespace) -> None:
    """
    Print what files are known by, as meta's versions takes it.

    Args:
        options: the arguments
    """
    print("versions:")
    print("    <release>:")
    print("        files:")
    loading:list[str] = []

    for path in options.file:
        sha1, data = image.read_file(path)
        key:str = path.name

        for platform_class in PLATFORMS.values():
            # Any file that fits could be a copy of sound RAM, so none says
            # it is one, and a larger file is not one.
            if (platform_class is snes.apu.Platform):
                continue

            try:
                for _, span in platform_class().loaded(data):
                    key = MAIN_FILE
                    loading.append(f"# {path.name} loads at {span}")
            except NotImplementedError as error:
                # Its checksum is still what was asked.
                loading.append(f"# {path.name}: {error}")

        # JSON's quoting is YAML's too, and takes any file name.
        print(f"            {_quoted(key)}: \"{sha1}\"")

    for line in loading:
        print(line)

def list_command(options:argparse.Namespace) -> None:
    """
    Print what a project has: both names of each thing, and the patches.

    Args:
        options: the arguments

    Raises:
        LookupError: when the release has to be said
    """
    source:Loader = Loader(options.project)
    originals:dict[str, bytes] = _read_games(options.game)
    release:str|None = options.release

    if (len(originals) > 0):
        release = project.release_of(source, set(originals), release)
    elif ((release is None) and (len(source.releases) == 1)):
        release = next(iter(source.releases))
    else:
        release = options.release

    if (release not in source.releases):
        raise LookupError(
            "Say which release with --release: " + ", ".join(source.releases)
        )

    found:project.Project = project.Project(
        source,
        _platform_of(source),
        release,
        originals,
        options.warnings,
    )
    _warn(found)
    print(f"{source.game or source.path.stem} ({release})")

    print("variables:")

    for variable in found.variables:
        print(f"    {variable['name']} = {variable['symbol']}")

    print("functions:")

    for function in found.functions:
        print(
            f"    {function['name']} = {function['symbol']} " +
            f"({function['action']})"
        )

    print("patches:")

    for patch in found.patches:
        print(f"    {patch['name']}")

def status_command(options:argparse.Namespace) -> None:
    """
    Print what a folder was built from and has had done to it.

    Args:
        options: the arguments
    """
    build:output.Build = output.resumed(options.folder, options.game)

    for game_file in build.files:
        print(f"{game_file['name']}: from {game_file['sha1']}, as left")

    for step in build.state.steps:
        _print_step(step)

def decode_command(options:argparse.Namespace) -> None:
    """
    Turn a function of the user's copy into a body to edit.

    Args:
        options: the arguments

    Raises:
        ValueError: when the map does not say where it is
    """
    source:Loader = Loader(options.project)
    found:project.Project = _opened(
        source,
        _read_games(options.game),
        options.release,
        options.warnings,
    )
    function:entries.Function = found.function_named(options.function)
    extent:AddressRange|None = function["found"]

    if (extent is None):
        raise ValueError(f"{options.function} has no address to decode")

    data:list[AddressRange] = []

    for annotation in found.annotations:
        if (annotation["kind"] in ("inline_data", "jump_table")):
            if (extent.contains(annotation["span"].start)):
                data.append(annotation["span"])

    namespace, _, name = function["symbol"].rpartition(".")
    body:ASTFunctionDef = decoder.Decoder(
        found.platform.instruction_set,
        found.original.read,
        found.names_by_address(),
        found.array_elements(),
    ).decode(name, extent, namespace, data, found.entry_states)

    decoder.lift_jumps(body, found.platform.instruction_set)

    if (options.portable):
        widths:dict[str, int] = {
            variable["symbol"]: variable["span"].length * BYTE_BITS
            for variable in found.variables
        }

        for symbol, bits in found.field_variables().values():
            widths[symbol] = bits

        arrays:dict[str, tuple[int, int]] = found.array_variables()
        unsigned:frozenset[str] = frozenset(
            variable["symbol"] for variable in found.variables
            if (variable.get("format") == "uint")
        )

        if (not decoder.raise_function(
            body,
            found.platform.instruction_set,
            widths,
            found.names_by_address(),
            arrays,
            unsigned,
        )):
            LOG.warning(NOT_RAISED_NOTE)

    tree:lexparse.ast.AST = lexparse.ast.AST()
    tree.add_node(body)
    tree.imports.extend(modules.imports_for(body, found.namespaces()))
    text:str = lexparse.Printer().print_tree(tree)

    LOG.warning(DECODED_NOTE)

    if (options.output is None):
        print(text)
    else:
        # What is there may be a body someone has worked on.
        with options.output.open("x", encoding="utf-8") as stream:
            stream.write(text)

        print(f"wrote {options.output}")

def _build_for(
    options:argparse.Namespace,
    sources:list[Loader],
) -> output.Build:
    """
    Carry on a build, or start one from the files given.

    Args:
        options: the arguments
        sources: the projects

    Returns:
        the build

    Raises:
        ValueError: when there are no files, or one is no project's
    """
    carries_on:bool = False

    if (options.output is not None):
        carries_on = output.has_receipt(options.output)

    ret:output.Build

    if (carries_on):
        ret = output.resumed(options.output, options.game)
    else:
        if ((len(options.game) == 0) and (not _all_made(sources))):
            raise ValueError("Give the game's files with --game")

        ret = output.started(options.game)
        known:set[str] = set()

        for source in sources:
            for files in source.releases.values():
                known.update(files.values())

        for game_file in ret.files:
            if (game_file["sha1"] not in known):
                raise ValueError(
                    f"{game_file['source']} is no file of these projects. " +
                    f"Its SHA-1 is {game_file['sha1']}"
                )

    return ret

def _all_made(sources:list[Loader]) -> bool:
    """
    Say whether the projects have a release of no files, all made.

    Args:
        sources: the projects

    Returns:
        True when each has one
    """
    ret:bool = True

    for source in sources:
        has_one:bool = False

        for files in source.releases.values():
            if (len(files) == 0):
                has_one = True

        ret = ((ret) and (has_one))

    return ret

def _opened(
    source:Loader,
    originals:Mapping[str, bytes],
    wanted:str|None,
    warning_levels:Sequence[str],
) -> project.Project:
    """
    Read a project for the files there are.

    Args:
        source: the project
        originals: the files
        wanted: the release asked for, or None
        warning_levels: the levels of warning chosen

    Returns:
        it
    """
    release:str = project.release_of(source, set(originals), wanted)
    ret:project.Project = project.Project(
        source,
        _platform_of(source),
        release,
        originals,
        warning_levels,
        MACHINES,
    )
    _warn(ret)

    return ret

def _platform_of(source:Loader) -> Platform:
    """
    Find a project's machine.

    Args:
        source: the project

    Returns:
        the machine

    Raises:
        NotImplementedError: when it is not built
    """
    if (source.platform not in PLATFORMS):
        raise NotImplementedError(
            f"The platform {source.platform!r} is not built. These are: " +
            ", ".join(PLATFORMS)
        )

    ret:Platform = PLATFORMS[source.platform]()

    return ret

def _read_games(paths:list[pathlib.Path]) -> dict[str, bytes]:
    """
    Read the game's files.

    Args:
        paths: where they are

    Returns:
        each by its checksum
    """
    ret:dict[str, bytes] = {}

    for path in paths:
        sha1, data = image.read_file(path)
        ret[sha1] = data

    return ret

def _quoted(word:str) -> str:
    """
    Quote a key for YAML.

    Args:
        word: the key

    Returns:
        it in double quotes
    """
    escaped:str = word.replace("\\", "\\\\").replace("\"", "\\\"")
    ret:str = f"\"{escaped}\""

    return ret

def _warn(found:project.Project) -> None:
    """
    Say what a project only warns of.

    Args:
        found: the project
    """
    for warning in found.warnings:
        LOG.warning(warning)

def _print_step(step:patcher.Step) -> None:
    """
    Print what became of one patch.

    Args:
        step: the step
    """
    note:str = ""

    if (step["grade"] is not None):
        note = f", in free space graded {step['grade']}"

    if (step["possible_jumps"] == 1):
        note += ", accepting 1 possible jump"
    elif (step["possible_jumps"] > 1):
        note += f", accepting {step['possible_jumps']} possible jumps"
    else:
        # It had none to accept.
        pass

    if (step["possible_pointers"] > 0):
        note += (
            f", accepting {step['possible_pointers']} number(s) that may " +
            "point into what moved"
        )

    print(f"{step['outcome']}: {step['patch']} ({step['release']}){note}")

def _add_apply(commands:argparse._SubParsersAction) -> None:
    """
    Describe apply.

    Args:
        commands: where to
    """
    command:argparse.ArgumentParser = commands.add_parser(
        "apply",
        help="apply patches or whole projects, in order",
        description=(
            "Apply projects in the order given, all or nothing. Run again " +
            "with the same --output to apply more on top."
        ),
    )
    command.add_argument("project", nargs="+", type=pathlib.Path)
    command.add_argument(
        "-g",
        "--game",
        action="append",
        default=[],
        type=pathlib.Path,
        help="one of the game's files, and again for each other",
    )
    command.add_argument(
        "-o",
        "--output",
        type=pathlib.Path,
        help="the folder for the patched copies",
    )
    command.add_argument(
        "-p",
        "--patch",
        action="append",
        default=[],
        help="apply only this patch, and again for each other",
    )
    command.add_argument("--release")
    command.add_argument("--dry-run", action="store_true")
    _add_warning_levels(command)
    command.set_defaults(run=apply_command)

def _add_others(commands:argparse._SubParsersAction) -> None:
    """
    Describe the commands that only look.

    Args:
        commands: where to
    """
    identify:argparse.ArgumentParser = commands.add_parser(
        "identify",
        help="print files' SHA-1s as a map takes them",
    )
    identify.add_argument("file", nargs="+", type=pathlib.Path)
    identify.set_defaults(run=identify_command)

    listing:argparse.ArgumentParser = commands.add_parser(
        "list",
        help="print a project's names and patches",
    )
    listing.add_argument("project", type=pathlib.Path)
    listing.add_argument(
        "-g", "--game", action="append", default=[], type=pathlib.Path,
    )
    listing.add_argument("--release")
    _add_warning_levels(listing)
    listing.set_defaults(run=list_command)

    status:argparse.ArgumentParser = commands.add_parser(
        "status",
        help="check a folder glorp built and print what was done",
    )
    status.add_argument("folder", type=pathlib.Path)
    status.add_argument(
        "-g", "--game", action="append", default=[], type=pathlib.Path,
    )
    status.set_defaults(run=status_command)

    decode:argparse.ArgumentParser = commands.add_parser(
        "decode",
        help="turn one of the game's functions into a body to edit",
    )
    decode.add_argument("project", type=pathlib.Path)
    decode.add_argument("function")
    decode.add_argument(
        "-g", "--game", action="append", required=True, type=pathlib.Path,
    )
    decode.add_argument("-o", "--output", type=pathlib.Path)
    decode.add_argument(
        "--portable",
        action="store_true",
        help=(
            "write the function as portable statements, where all of it " +
            "is sums and copies of variables; the bytes it builds to are " +
            "the compiler's and may differ"
        ),
    )
    decode.add_argument("--release")
    _add_warning_levels(decode)
    decode.set_defaults(run=decode_command)

def _add_warning_levels(command:argparse.ArgumentParser) -> None:
    """
    Let a command that reads a project be given levels of warning.

    Args:
        command: the command
    """
    command.add_argument(
        "-W",
        dest="warnings",
        action="append",
        default=[],
        choices=diagnostic.WORDS,
        help=(
            "give more warnings, or make them errors: all, extra, error, " +
            "pedantic; again for each other"
        ),
    )

def main(arguments:Optional[Sequence[str]]=None) -> None:
    """
    Run the command.

    Args:
        arguments: what was typed, or None for the process's own

    Raises:
        SystemExit: when it failed, or was typed wrong
    """
    parser:argparse.ArgumentParser = argparse.ArgumentParser(
        prog="glorp",
        description="Patch classic games from descriptions of them.",
    )
    commands:argparse._SubParsersAction = parser.add_subparsers(
        dest="command",
        required=True,
    )
    _add_apply(commands)
    _add_others(commands)
    options:argparse.Namespace = parser.parse_args(arguments)

    logging.basicConfig(format="glorp: %(message)s", force=True)

    # A map's names need not be in the console's code page.
    for stream in (sys.stdout, sys.stderr):
        # Whoever calls main may have put something else there.
        if (isinstance(stream, io.TextIOWrapper)):
            stream.reconfigure(errors="backslashreplace")

    # What is wrong with the input is said without a traceback.
    try:
        options.run(options)
    except (
        LookupError,
        NotImplementedError,
        OSError,
        SyntaxError,
        ValueError,
    ) as error:
        LOG.error("error: %s", error)

        raise SystemExit(FAILED) from error

# main guard
if (__name__ == "__main__"):
    main()
