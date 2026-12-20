"""
Tests for what reads a project: identity, names, places and the loader.
"""

import functools
import pathlib
from typing import Any

import pytest

from .. import context
from . import made_up

from glorp import (
    cli,
    loader,
    project,
)

glorp = context.glorp
Address = glorp.address.Address


def opened(folder:pathlib.Path, name:str="game.yaml") -> project.Project:
    """
    Read a project from a folder that has the made-up game.

    Args:
        folder: the folder
        name: the project's file

    Returns:
        the project
    """
    data:bytes = (folder / "GAME.EXE").read_bytes()
    sha1:str = glorp.image.checksum(data)
    source:loader.Loader = loader.Loader(folder / name)
    release:str = project.release_of(source, {sha1})
    ret:project.Project = project.Project(
        source,
        glorp.psx.platform.Platform(),
        release,
        {sha1: data},
    )

    return ret

def given(code:bytes, wanted:glorp.address.AddressRange) -> bytes:
    """
    Read what is only those bytes.

    Args:
        code: the bytes
        wanted: what is asked, which is all of them

    Returns:
        them
    """
    ret:bytes = code

    return ret

@pytest.mark.parametrize("name, symbol", [
    ("game state", "game_state"),
    ("Level 2 - Egg 1 (Upper Area)", "Level_2_Egg_1_Upper_Area"),
    ("already_fine__here", "already_fine__here"),
    ("_private", "_private"),
    ("1up", "_1up"),
    ("def", "def_"),
    ("asm", "asm_"),
    ("reg", "reg_"),
    ("café count", "café_count"),
])
def test_map_name_becomes_a_name_in_source(name:str, symbol:str) -> None:
    """
    One rule makes a person's words a name.
    """
    assert (glorp.names.symbol_for(name) == symbol)
    assert (glorp.lexparse.lexer.is_name(symbol))

def test_name_of_nothing_is_refused() -> None:
    """
    It asks for a symbol rather than making one up.
    """
    with pytest.raises(ValueError, match="symbol"):
        glorp.names.symbol_for(" - ")

@pytest.mark.parametrize("pasted, offset", [
    (0x012340, 0x80012340),
    (0x80012340, 0x80012340),
    (0xA0012340, 0x80012340),
    (0x200000, 0x80200000),
    (0x9F800010, 0x1F800010),
    (0x1F801810, 0x1F801810),
])
def test_pasted_addresses_become_one_spelling(pasted:int, offset:int) -> None:
    """
    Overlap is about the place, so mirrors are one.
    """
    found:Address = glorp.psx.platform.Platform().address(pasted)

    assert (found == Address("psx", None, offset))

def test_executable_says_where_it_loads() -> None:
    """
    The header's mapping is the one used.
    """
    loaded:list[Any] = glorp.psx.platform.Platform().loaded(
        made_up.executable()
    )

    assert (loaded[0][0] == 0x800)
    assert (loaded[0][1].start.offset == made_up.LOAD)
    assert (loaded[0][1].length == made_up.GAME_BYTES)

def test_short_executable_is_refused() -> None:
    """
    A header that claims more than there is cannot be trusted.
    """
    with pytest.raises(ValueError, match="shorter"):
        glorp.psx.platform.Platform().loaded(made_up.executable()[:-1])

def test_image_reads_by_address(tmp_path:pathlib.Path) -> None:
    """
    An address in the executable is a place in the file.
    """
    made_up.written(tmp_path)
    found:project.Project = opened(tmp_path)
    start:Address = Address("psx", None, made_up.LOAD)
    span:Any = glorp.address.AddressRange(start, start.offset + 0x20)

    assert (found.original.read(span) == made_up.assembled(
        made_up.CODE,
        made_up.LOAD,
    ))

def test_map_gives_names_in_source(tmp_path:pathlib.Path) -> None:
    """
    A space in a map's name is no longer in the way.
    """
    made_up.written(tmp_path)
    found:project.Project = opened(tmp_path)

    assert (found.symbols["game_state"].offset == 0x80100040)
    assert (found.symbols["main.second"].offset == 0x80100010)
    assert (found.functions[0]["fixed_entry"] is True)

def test_another_revision_is_refused(tmp_path:pathlib.Path) -> None:
    """
    The error shows the checksum the file has.
    """
    made_up.written(tmp_path)
    other:str = glorp.image.checksum(b"another revision")

    with pytest.raises(LookupError, match=other):
        project.release_of(loader.Loader(tmp_path / "game.yaml"), {other})

@pytest.mark.parametrize("grade, expected", [
    ("certain", "CERTAIN"),
    ("doubtful", "DOUBTFUL"),
])
def test_free_space_has_a_grade(
    tmp_path:pathlib.Path,
    grade:str,
    expected:str,
) -> None:
    """
    The grade is the data's.
    """
    made_up.written(tmp_path, grade=grade)

    assert (opened(tmp_path).free[0]["grade"].name == expected)

def test_free_space_with_no_grade_is_doubtful(tmp_path:pathlib.Path) -> None:
    """
    Leaving it out cannot make space safer.
    """
    made_up.written(tmp_path)
    path:pathlib.Path = tmp_path / "game.yaml"
    path.write_text(
        path.read_text(encoding="utf-8").replace("grade: unreached", ""),
        encoding="utf-8",
    )

    assert (opened(tmp_path).free[0]["grade"].name == "DOUBTFUL")

@pytest.mark.parametrize("extra, message", [
    (
        "annotations:\n    - {address: 0x100024, kind: inner_entry}",
        "cannot be free",
    ),
    (
        "annotations:\n    - {address: 0x100004, kind: nonsense}",
        "is no kind",
    ),
    (
        "annotations:\n    - {address: 0x100004, kind: no_return, size: 2}",
        "is not a key",
    ),
    (
        "patches:\n    - {name: old, value: 2, guard: {type: always}}",
        "older shape",
    ),
    (
        "patches:\n    - {name: typo, what: lives, to: 1, when: " +
        "{type: sometimes}}",
        "no shape",
    ),
    (
        "patches:\n    - {name: unspaced, what: lives, to: 1, when: " +
        "\"type:always\"}",
        "space after its colon",
    ),
    (
        "patches:\n    - {name: big, what: lives, to: 0x100}",
        "does not fit",
    ),
    (
        "patches:\n    - {name: none, what: game state, to: flying}",
        "has no value",
    ),
])
def test_bad_data_is_refused_when_read(
    tmp_path:pathlib.Path,
    extra:str,
    message:str,
) -> None:
    """
    What can be known wrong is said before anything is written.
    """
    made_up.written(tmp_path, extra)

    with pytest.raises(ValueError, match=message):
        opened(tmp_path)

@pytest.mark.parametrize("old, new, message", [
    ('"paused": 0x20', '0x20: "paused"', "name first"),
    ("end: 0x100040", "end: 0x100010", "not after the start"),
    ("name: lives", "name: game-state", "both"),
    ("namespace: main\n", "namespace: main\n        fixed_enty: true\n",
     "is not a key"),
])
def test_bad_map_is_refused(
    tmp_path:pathlib.Path,
    old:str,
    new:str,
    message:str,
) -> None:
    """
    The faults found in existing maps are errors that say what to do.
    """
    made_up.written(tmp_path)
    path:pathlib.Path = tmp_path / "game.yaml"
    path.write_text(
        path.read_text(encoding="utf-8").replace(old, new, 1),
        encoding="utf-8",
    )

    with pytest.raises(ValueError, match=message):
        opened(tmp_path)

def test_second_release_needs_versions(tmp_path:pathlib.Path) -> None:
    """
    An address is never carried to another release silently.
    """
    made_up.written(tmp_path)
    path:pathlib.Path = tmp_path / "game.yaml"
    path.write_text(
        path.read_text(encoding="utf-8").replace(
            "    regions:",
            "        japan:\n" +
            "            files:\n" +
            f"                main: {'a' * 40}\n" +
            "    regions:",
        ),
        encoding="utf-8",
    )

    with pytest.raises(ValueError, match="more than one release"):
        opened(tmp_path)

@pytest.mark.parametrize("platform, register", [
    ("psx", "i_stat"),
    ("snes", "inidisp"),
])
def test_registers_are_for_every_release(
    tmp_path:pathlib.Path,
    platform:str,
    register:str,
) -> None:
    """
    A machine's registers are where they are in every release, so a project
    of two releases has them without saying which each is for.
    """
    path:pathlib.Path = tmp_path / "game.yaml"
    path.write_text(
        "meta:\n" +
        "    game: made up\n" +
        f"    platform: {platform}\n" +
        "    versions:\n" +
        "        usa:\n" +
        f"            files: {{main: {'a' * 40}}}\n" +
        "        japan:\n" +
        f"            files: {{main: {'b' * 40}}}\n",
        encoding="utf-8",
    )

    for release in ("usa", "japan"):
        read:project.Project = project.Project(
            loader.Loader(path),
            cli.PLATFORMS[platform](),
            release,
            {},
        )

        assert (register in [each["name"] for each in read.variables])

@pytest.mark.parametrize("shape, expected", [
    ({"type": "always"}, True),
    ({"type": "never"}, False),
    ({"type": "memory_equals", "params": {"name": "x", "value": 1}}, None),
    (
        {"type": "and", "params": {"next": [
            {"type": "never"},
            {"type": "memory_equals", "params": {"name": "x", "value": 1}},
        ]}},
        False,
    ),
    (
        {"type": "or", "params": {"next": [
            {"type": "always"},
            {"type": "memory_equals", "params": {"name": "x", "value": 1}},
        ]}},
        True,
    ),
    (
        {"type": "or", "params": {"next": [
            {"type": "never"},
            {"type": "never"},
        ]}},
        False,
    ),
])
def test_conditions_say_when_they_cannot_know(
    shape:dict[str, Any],
    expected:bool|None,
) -> None:
    """
    Unknown is an answer, and is never "always".
    """
    ask:Any = glorp.condition.unknown

    glorp.condition.check(shape, "a test")

    assert (glorp.condition.holds(shape, ask) is expected)

def test_fill_stops_loudly() -> None:
    """
    It is break, as zero would slide on.
    """
    mips:Any = glorp.psx.platform.Platform().instruction_set

    assert (mips.fill(8) == b"\x0d\x00\x00\x00" * 2)

def test_direct_targets_are_found() -> None:
    """
    Branches, jumps and calls say where they go, and jr does not.
    """
    mips:Any = glorp.psx.platform.Platform().instruction_set
    code:bytes = made_up.assembled(
        "def f():\n" +
        "    asm.beq(reg.a0, reg.zero, 0x80100020)\n" +
        "    asm.sll(reg.zero, reg.zero, 0)\n" +
        "    asm.jal(0x80100040)\n" +
        "    asm.sll(reg.zero, reg.zero, 0)\n" +
        "    asm.jr(reg.ra)\n" +
        "    asm.sll(reg.zero, reg.zero, 0)\n",
        made_up.LOAD,
    )
    start:Address = Address("psx", None, made_up.LOAD)
    span:Any = glorp.address.AddressRange(start, start.offset + len(code))
    found:list[Any] = mips.direct_targets(
        [span],
        functools.partial(given, code),
    )

    assert (found == [
        (start, start.plus(0x20)),
        (start.plus(8), start.plus(0x40)),
    ])
