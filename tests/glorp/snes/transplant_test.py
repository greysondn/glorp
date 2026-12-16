"""
The transplant of transplant-needs.md, on made-up data, built from Python.

A made-up three bank LoROM source (an engine, a bank of its own, and a
sound program for another processor) goes into a made HiROM target: banks
copied, one renumbered, sites of all ten kinds in the copied engine (each
saying overwrite, as it changes what a copy wrote), and a stage the build
is given written into a new bank, which the engine is pointed at. The
runs that come out are checked against runs worked out here by hand, and
the coverage gate refuses an access to battery RAM that the site list
misses.

Every address, name and byte is invented.
"""

import pathlib
from typing import Any

import pytest

from ... import context

glorp = context.glorp

# Nothing else brings it in.
import glorp.analysis  # noqa: E402

ENGINE:str = """
def main():
    asm.lda(long(0x700010))
    asm.sta(long(0x7E0100))
    asm.lda(long(0x7E0200))
    asm.beq(relative("skip"))
    asm.jsl(long(0x818000))
    label("skip")
    asm.jmp(absolute(0x8020))

def tail():
    asm.lda(long(0x7E0300))
    asm.sta(long(0x7E0301))
    asm.rts()

def alt():
    {alt}
    asm.rts()

def quitter():
    asm.php()
    asm.plp()
    asm.rtl()

def reader():
    asm.lda(long(0x7F8010))
    asm.rtl()

def far():
    asm.lda(imm8(1))
    asm.rtl()
"""
"""
The source's code. Alt may be given an access nobody lists.
"""

STARTS:dict[str, int] = {
    "main": 0x808000,
    "tail": 0x808020,
    "alt": 0x808030,
    "quitter": 0x808040,
    "reader": 0x808060,
    "far": 0x818000,
}
"""
Where each function is.
"""

DATA_BYTE:int = 0x808050
"""
A byte of the engine's data.
"""

SOUND:int = 0x828000
"""
Where the sound program is, for the SPC700, which no walk may read.
"""

PROJECT:str = """
meta:
    game: made up transplant
    platform: snes
    versions:
        usa: {{files: {{main: {sha1}}}}}
    images:
        -   name: source
            file: main
        -   name: target
            made: {{size: 0x80000, fill: 0x00, layout: HiROM}}
    regions:
        rom:
            free:
                - {{start: 0xC08000, end: 0xC10000, bank: target,
                    grade: certain, evidence: made empty}}
                - {{start: 0xC28000, end: 0xC30000, bank: target,
                    grade: certain, evidence: made empty}}
                - {{start: 0xC58000, end: 0xC70000, bank: target,
                    grade: certain, evidence: made empty}}
settings:
    lives: 3
functions:
{functions}
annotations:
{states}
    - {{address: 0x808050, bank: source, kind: inline_data, length: 1}}
    - {{address: 0x828000, bank: source, kind: processor, isa: spc700,
        length: 0x1000}}
    - {{address: 0x700000, kind: watched, length: 0x100,
        label: battery ram}}
patches:
    -   name: engine
        copy:
            from: {{address: 0x808000, bank: source}}
            length: 0x8000
            to: {{address: 0x808000, bank: target}}
            checksum: {engine}
    -   name: renumbered
        copy:
            from: {{address: 0x818000, bank: source}}
            length: 0x8000
            to: {{address: 0xC58000, bank: target}}
    -   name: sound
        copy:
            from: {{address: 0x828000, bank: source}}
            length: 0x1000
            to: {{address: 0xC28000, bank: target}}
            checksum: {sound}
    -   name: stage
        write: {{to: {{address: 0xC60000, bank: target}}, value: stage,
                 length: 0x10000, fill: 0xFF}}
{sites}
"""
"""
The project, as snesai might write it.
"""

SITES:tuple[tuple[str, str], ...] = (
    ("sram moved", "address: 0x808000, expect: lda, change: operand, "
     "to: 0x306000"),
    ("quiet", "address: 0x808004, expect: sta, change: no_op"),
    ("lives", "address: 0x808008, expect: lda, change: load, value: lives"),
    ("always", "address: 0x80800C, expect: beq, goes_to: 0x808012, "
     "change: always"),
    ("renumbered call", "address: 0x80800E, expect: jsl, goes_to: 0x818000, "
     "change: call, to: 0xC58000"),
    ("elsewhere", "address: 0x808012, expect: jmp, goes_to: 0x808020, "
     "change: retarget, to: 0x808030"),
    ("hooked", "address: 0x808020, expect: [lda, sta], change: hook, "
     "to: 0xC5A000, label: main::hooked"),
    ("known", "address: 0x808028, expect: rts, change: track"),
    ("quit", "address: 0x808040, expect: [php, plp], change: return, "
     "returns: rtl"),
    ("data", "address: 0x808050, change: byte, byte: 0x07, value: 0x09"),
    ("stage read", "address: 0x808060, expect: lda, change: operand, "
     "to: 0xC60010"),
)
"""
One site of each kind, in the copied engine, and one that points the
engine at the stage.
"""

EDITS:tuple[tuple[int, bytes], ...] = (
    (0x00, bytes.fromhex("af006030")),
    (0x04, bytes.fromhex("eaeaeaea")),
    (0x08, bytes.fromhex("a903eaea")),
    (0x0C, bytes.fromhex("80")),
    (0x0E, bytes.fromhex("220080c5")),
    (0x12, bytes.fromhex("4c3080")),
    (0x20, bytes.fromhex("5c00a0c5eaeaeaea")),
    (0x40, bytes.fromhex("6bea")),
    (0x50, bytes.fromhex("09")),
    (0x60, bytes.fromhex("af1000c6")),
)
"""
What the sites leave, worked out by hand from the manual: where in the
engine's bank, and the bytes.
"""


def source(alt:str="pass") -> bytes:
    """
    Make the source cartridge: three banks of LoROM.

    Args:
        alt: what alt does before it returns

    Returns:
        its bytes
    """
    tree:Any = glorp.lexparse.Parser().parse(
        glorp.lexparse.Lexer().tokenize(ENGINE.format(alt=alt)),
        namespace="main",
        main_isa="w65816",
    )
    isa:Any = glorp.snes.platform.Platform().instruction_set
    image:bytearray = bytearray(b"\xdb" * 0x18000)

    for body, start in zip(tree.body, STARTS.values()):
        layout:Any = glorp.layout.Layout([isa], {})
        layout.add(
            body,
            glorp.address.Address("snes", None, start),
            entry={"m": 1, "x": 1},
        )
        code:bytes = layout.build()[0]["code"]
        offset:int = _offset(start)
        image[offset:offset + len(code)] = code

    image[_offset(DATA_BYTE)] = 0x07

    # The sound program starts with what would be a write to battery RAM.
    sound:bytearray = bytearray()

    for number in range(0x1000):
        sound.append((number * 7) & 0xFF)

    sound[0:4] = bytes.fromhex("8f200070")
    image[_offset(SOUND):_offset(SOUND) + 0x1000] = sound

    header:int = 0x7FC0
    image[header:header + 0x40] = bytes(0x40)
    image[header:header + 21] = b"MADE UP SOURCE".ljust(21)
    image[header + 0x15] = 0x20
    image[header + 0x17] = 7
    glorp.snes.header.write_checksum(
        image,
        glorp.snes.header.MapLayout.LOROM,
    )
    ret:bytes = bytes(image)

    return ret

def _offset(address:int) -> int:
    """
    Find where a LoROM address is in the source.

    Args:
        address: it

    Returns:
        its offset in the file
    """
    ret:int = ((address >> 16) & 0x7F) * 0x8000 + (address & 0x7FFF)

    return ret

def project_text(data:bytes) -> str:
    """
    Write the project for a source.

    Args:
        data: the source

    Returns:
        the project, as YAML
    """
    functions:str = ""
    states:str = ""
    sites:str = ""

    for name, start in STARTS.items():
        functions += (
            f"    - {{name: {name}, namespace: main, address: {start:#x}, " +
            "bank: source, length: 0x10}\n"
        )
        states += (
            f"    - {{address: {start:#x}, bank: source, " +
            "kind: entry_state, state: {m: 1, x: 1}}\n"
        )

    for name, said in SITES:
        sites += (
            f"    -   name: {name}\n"
            f"        site: {{bank: target, state: {{m: 1, x: 1}}, {said}}}\n"
            "        overwrite: true\n"
        )

    ret:str = PROJECT.format(
        sha1=glorp.image.checksum(data),
        functions=functions,
        states=states,
        engine=glorp.image.checksum(data[0:0x8000]),
        sound=glorp.image.checksum(
            data[_offset(SOUND):_offset(SOUND) + 0x1000]
        ),
        sites=sites,
    )

    return ret

def analysed(folder:pathlib.Path, data:bytes) -> Any:
    """
    Read the project from memory against a source.

    Args:
        folder: where the project says it is, which holds nothing
        data: the source

    Returns:
        the analysis
    """
    path:pathlib.Path = folder / "transplant.yaml"
    ret:Any = glorp.analysis.Analysis(
        path,
        [data],
        texts={path: project_text(data)},
    )

    return ret

def stage() -> bytes:
    """
    Make the stage a build is given.

    Returns:
        its bytes, shorter than its bank
    """
    ret:bytes = bytes(range(256)) * 3

    return ret

def test_the_transplant_gives_the_runs_worked_out(
    tmp_path:pathlib.Path,
) -> None:
    """
    The target's runs are the engine with the sites' bytes, the sound
    program, and the renumbered bank joined to the stage and its fill.
    """
    data:bytes = source()
    runs:dict[str, Any] = analysed(tmp_path, data).build(
        given={"stage": stage()},
    )
    engine:bytearray = bytearray(data[0:0x8000])

    for at, edited in EDITS:
        engine[at:at + len(edited)] = edited

    renumbered:bytes = data[0x8000:0x10000]
    staged:bytes = stage() + b"\xff" * (0x10000 - len(stage()))
    sound:bytes = data[_offset(SOUND):_offset(SOUND) + 0x1000]

    assert runs["target"] == [
        (0x08000, bytes(engine)),
        (0x28000, sound),
        (0x58000, renumbered + staged),
    ]
    assert runs["source"] == []

def test_each_build_has_its_own_stage(tmp_path:pathlib.Path) -> None:
    """
    One analysis builds stage after stage, each with its own bytes and
    values.
    """
    analysis:Any = analysed(tmp_path, source())

    for number in range(3):
        runs:dict[str, Any] = analysis.build(
            {"lives": number},
            given={"stage": bytes([number]) * 16},
        )
        last:Any = runs["target"][-1]
        engine:bytes = runs["target"][0].data

        assert last.data[0x8000:0x8010] == bytes([number]) * 16
        assert engine[0x08:0x0A] == bytes((0xA9, number))

def test_a_stage_not_given_is_refused(tmp_path:pathlib.Path) -> None:
    """
    A build that is not given the stage's bytes does not guess them.
    """
    with pytest.raises(ValueError, match="not given"):
        analysed(tmp_path, source()).build()

def test_the_gate_refuses_an_access_the_list_misses(
    tmp_path:pathlib.Path,
) -> None:
    """
    An access to battery RAM in the engine that no site lists stops the
    build, while the one in the sound program, which is another
    processor's, is not looked at.
    """
    data:bytes = source("asm.sta(long(0x700020))")

    with pytest.raises(ValueError, match="nothing accounts for it"):
        analysed(tmp_path, data).build(given={"stage": stage()})

def test_a_write_over_the_copy_says_overwrite(
    tmp_path:pathlib.Path,
) -> None:
    """
    A build's bytes written over a table that the copy brought are refused
    unless the patch says overwrite, and then they replace what was copied,
    whatever the build gives.
    """
    data:bytes = source()
    path:pathlib.Path = tmp_path / "transplant.yaml"
    patch:str = (
        "    -   name: table\n"
        "        write: {to: {address: 0x808070, bank: target}, "
        "value: table, length: 4}\n"
    )

    with pytest.raises(ValueError):
        glorp.analysis.Analysis(
            path,
            [data],
            texts={path: project_text(data) + patch},
        ).build(given={"stage": stage(), "table": b"\x01\x02\x03\x04"})

    analysis:Any = glorp.analysis.Analysis(
        path,
        [data],
        texts={path: project_text(data) + patch + "        overwrite: true\n"},
    )

    for number in range(2):
        runs:dict[str, Any] = analysis.build(
            given={"stage": stage(), "table": bytes([number + 1]) * 4},
        )

        assert runs["target"][0].data[0x70:0x74] == bytes([number + 1]) * 4
