"""
Tests of a build run from Python: a project held in memory, with names
imported from a plain file, built many times over one analysis.

Every address, name and byte is invented.
"""

import pathlib
from typing import Any

import pytest

from ... import context
from . import project_test

glorp = context.glorp

# Nothing else brings it in: it is for programs, not the command.
import glorp.analysis  # noqa: E402

LOAD:int = 0x808401
"""
Where bumped's lda long is, in the source.
"""

MAP:str = """
meta:
    game: made up
    platform: snes
    versions:
        usa:
            files:
                main: {sha1}
    images:
        -   name: source
            file: main
        -   name: target
            made: {{size: 0x20000, fill: 0xFF, layout: HiROM}}
    regions:
        rom:
            free:
                -   start: 0xC10000
                    end: 0xC20000
                    bank: target
                    grade: certain
                    evidence: it is made empty
imports:
    - api.txt
functions:
    -   name: main
        namespace: main
        address: 0x808000
        bank: source
        length: 0x100
        convention: jsr
    -   name: bumped
        namespace: main
        address: 0x808400
        bank: source
        length: 0x100
        convention: jsl
annotations:
    - {{address: 0x808400, bank: source, kind: entry_state, state: {{m: 1}}}}
patches:
    -   name: engine
        copy:
            from: {{address: 0x808000, bank: source}}
            length: 0x1000
            to: {{address: 0xC11000, bank: target}}
    -   name: start
        site:
            address: {load:#x}
            bank: source
            state: {{m: 1, x: 0}}
            expect: lda
            change: load
            value: start
"""
"""
The project: a copy into the made target, and a site that takes a value.
"""

IMPORTS:str = """
# Names another tool wrote.
api.slot  0xC10000  target
api.work  0x7E0200
"""
"""
The plain file of names.
"""


def analysed(folder:pathlib.Path, imports:str=IMPORTS) -> Any:
    """
    Read the project from memory, against the made-up cartridge.

    Args:
        folder: where the project says it is, which holds nothing
        imports: the plain file of names

    Returns:
        the analysis
    """
    data:bytes = project_test.cartridge()
    path:pathlib.Path = folder / "game.yaml"
    texts:dict[pathlib.Path, str] = {
        path: MAP.format(sha1=glorp.image.checksum(data), load=LOAD),
        folder / "api.txt": imports,
    }
    ret:Any = glorp.analysis.Analysis(path, [data], texts=texts)

    return ret

def test_a_build_gives_runs_by_image(tmp_path:pathlib.Path) -> None:
    """
    Each image's runs come back, with this build's value in them.
    """
    analysis:Any = analysed(tmp_path)
    data:bytes = project_test.cartridge()
    runs:dict[str, Any] = analysis.build({"start": 0x2A})
    at:int = LOAD - project_test.MAIN

    assert runs["target"] == [(0x11000, data[:0x1000])]
    assert runs["source"] == [(at, b"\xa9\x2a\xea\xea")]
    assert not any(path.exists() for path in tmp_path.iterdir())

def test_builds_share_one_analysis(
    tmp_path:pathlib.Path,
    monkeypatch:pytest.MonkeyPatch,
) -> None:
    """
    Known code in the originals is followed once, however many builds
    there are, and each build has its own values.
    """
    followed:list[int] = []
    real:Any = glorp.jumps.KnownCode

    def counted(*arguments:Any) -> Any:
        """
        Follow known code, counting each time.

        Args:
            arguments: what KnownCode takes

        Returns:
            the graph
        """
        followed.append(1)
        ret:Any = real(*arguments)

        return ret

    monkeypatch.setattr(glorp.jumps, "KnownCode", counted)
    analysis:Any = analysed(tmp_path)
    outputs:list[bytes] = []

    for value in (1, 2, 3):
        before:int = len(followed)
        outputs.append(analysis.build({"start": value})["source"][0].data)

        if (value > 1):
            # Only the bytes this build wrote are followed again.
            assert len(followed) - before <= 1

    assert outputs == [
        b"\xa9\x01\xea\xea",
        b"\xa9\x02\xea\xea",
        b"\xa9\x03\xea\xea",
    ]

def test_a_value_left_out_is_refused(tmp_path:pathlib.Path) -> None:
    """
    A build that does not give a value a site needs is refused.
    """
    with pytest.raises(ValueError, match="not given"):
        analysed(tmp_path).build()

def test_imported_names_are_bound(tmp_path:pathlib.Path) -> None:
    """
    The plain file's names are names in source, in the image they say.
    """
    symbols:dict[str, Any] = analysed(tmp_path).project.symbols

    assert symbols["api.slot"] == glorp.address.Address(
        "snes",
        "target",
        0xC10000,
    )
    assert symbols["api.work"].offset == 0x7E0200

@pytest.mark.parametrize("imports, says", [
    ("api.slot\n", "a name, an address"),
    ("api.slot 0xC10000 target extra\n", "a name, an address"),
    ("api.slot 12\n", "expected a whole number"),
    ("api.rom 0x808000\n", "has to say bank: source"),
    ("main.main 0x7E0300\n", "both main.main"),
])
def test_misshapen_imports_are_refused(
    tmp_path:pathlib.Path,
    imports:str,
    says:str,
) -> None:
    """
    A line of the plain file is a name, an address and maybe an image,
    where an image loads it says which, and a name is bound once.

    Args:
        tmp_path: where the project says it is
        imports: the plain file
        says: what the refusal says
    """
    with pytest.raises(ValueError, match=says):
        analysed(tmp_path, imports)
