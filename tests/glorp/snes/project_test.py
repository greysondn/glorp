"""
Tests of bodies patched into a made-up SNES game with the command.

M5 is done when a body runs in a SNES game. It runs here on the tests' own
trace. Every address, name and instruction is invented.
"""

import pathlib
import sys
from typing import Any

import pytest

from ... import context
from .. import (
    cli_test,
    w65816_trace,
)

glorp = context.glorp

MAIN:int = 0x808000
"""
Where the game's first function is.
"""

DOUBLED:int = 0x808200
"""
Where the one called by jsr is.
"""

BUMPED:int = 0x808400
"""
Where the one called by jsl is.
"""

AFTER_PLP:int = 0x808019
"""
Where main's widths are only known by being said.
"""

SEEN:int = 0x7E0010
"""
Where the game's variable is.
"""

RETURN_TO:int = 0x80F004
"""
Where a trace's caller is.
"""

SPAN:int = 0x100
"""
How long each function is, with what pads it.
"""

ORIGINAL:str = """
def main():
    asm.php()
    asm.rep(imm8(0x30))
    asm.lda(imm16(0x1234))
    asm.jsr(absolute(doubled))
    asm.sep(imm8(0x20))
    asm.jsl(long(bumped))
    asm.rep(imm8(0x20))
    asm.and_(imm16(0xFF))
    asm.sta(long(seen))
    asm.plp()
    asm.assume(m(1))
    asm.lda(imm8(5))
    asm.rts()

def doubled():
    asm.asl(reg.a)
    asm.rts()

def bumped():
    asm.pha()
    asm.lda(long(0x80044C))
    asm.pla()
    asm.clc()
    asm.adc(imm8(1))
    asm.rtl()
"""
"""
The whole game. The operand of bumped's lda would be a jump into main's
middle, were an instruction to start there. It is reached, so none does.
"""

BODIES:str = """
from main import bumped, doubled, seen

def twice(value:UInt16) -> UInt16:
    return value + value

def by_more():
    asm.clc()
    asm.adc(imm8(2))
    asm.rtl()

def rewritten():
    total:UInt16 = doubled(0x1234)
    seen = UInt16(bumped(UInt8(total)))
"""
"""
What is put in it: portable, machine, and portable that calls both.
"""

MAP:str = """
meta:
    game: made up
    platform: snes
    versions:
        usa:
            files:
                main: {sha1}
variables:
    -   name: seen
        namespace: main
        address: 0x7E0010
        length: 2
functions:
    -   name: main
        namespace: main
        address: 0x808000
        length: 0x100
        convention: jsr
    -   name: doubled
        namespace: main
        address: 0x008200
        length: 0x100
        convention: jsr
        args:
            - {{name: value, length: 2}}
        returns: {{length: 2}}
    -   name: bumped
        namespace: main
        address: 0x808400
        length: 0x100
        convention: jsl
        args:
            - {{name: value, length: 1}}
        returns: {{length: 1}}
annotations:
{said}
"""
"""
Its map, with a mirror as a person would paste one.
"""

SAID:str = """
    - {address: 0x808019, kind: entry_state, state: {m: 1}}
    - {address: 0x808200, kind: entry_state, state: {m: 0, x: 0}}
    - {address: 0x808400, kind: entry_state, state: {m: 1, x: 0}}
"""
"""
What is said of the widths.
"""

PORTABLE_PATCH:str = (
    "    - {name: twice, what: 'main::doubled', to: 'better::twice'}\n"
)
"""
A portable body over the function called by jsr.
"""

MACHINE_PATCH:str = (
    "    - {name: more, what: 'main::bumped', to: 'better::by_more'}\n"
)
"""
A machine body over the function called by jsl.
"""

CALLING_PATCH:str = (
    "    - {name: again, what: 'main::main', to: 'better::rewritten'}\n"
)
"""
A portable body over the function that calls both.
"""

QUIET:str = """
def quiet():
    pass
"""
"""
A body with nothing in it.
"""

QUIET_PATCH:str = (
    "    - {name: quiet, what: 'main::main', to: 'better::quiet'}\n"
)
"""
It over the game's first function, which makes that function's middle fill.
"""


def cartridge(map_mode:int=0x20) -> bytes:
    """
    Make the game's image.

    Args:
        map_mode: what its header says of how it is wired

    Returns:
        one bank of LoROM
    """
    tree:Any = glorp.lexparse.Parser().parse(
        glorp.lexparse.Lexer().tokenize(ORIGINAL),
        namespace="main",
        main_isa="w65816",
    )
    isa:Any = glorp.snes.platform.Platform().instruction_set
    symbols:dict[str, Any] = {
        "main.seen": glorp.address.Address("snes", None, SEEN),
        "main.doubled": glorp.address.Address("snes", None, DOUBLED),
        "main.bumped": glorp.address.Address("snes", None, BUMPED),
    }
    image:bytearray = bytearray(b"\xdb" * 0x8000)
    entries:tuple[tuple[int, dict[str, int]|None], ...] = (
        (MAIN, None),
        (DOUBLED, {"m": 0, "x": 0}),
        (BUMPED, {"m": 1, "x": 0}),
    )

    for body, (start, facts) in zip(tree.body, entries):
        layout:Any = glorp.layout.Layout([isa], symbols)

        layout.add(
            body,
            glorp.address.Address("snes", None, start),
            entry=facts,
        )

        code:bytes = layout.build()[0]["code"]
        offset:int = start - MAIN
        image[offset:offset + len(code)] = code

    header:int = 0x7FC0
    image[header:header + 0x40] = bytes(0x40)
    image[header:header + 21] = b"MADE UP".ljust(21)
    image[header + 0x15] = map_mode
    image[header + 0x17] = 5

    glorp.snes.header.write_checksum(
        image,
        glorp.snes.header.MapLayout.LOROM,
    )
    ret:bytes = bytes(image)

    return ret

def written(
    folder:pathlib.Path,
    patches:str,
    said:str=SAID,
    bodies:str=BODIES,
    data:bytes|None=None,
) -> tuple[pathlib.Path, pathlib.Path]:
    """
    Write the game, its map, the bodies and a project.

    Args:
        folder: the folder
        patches: the list of patches
        said: what is said of the widths
        bodies: the bodies
        data: the game, or None for the made-up one

    Returns:
        the project and the game
    """
    if (data is None):
        data = cartridge()

    game:pathlib.Path = folder / "game.sfc"

    game.write_bytes(data)
    (folder / "game.yaml").write_text(
        MAP.format(sha1=glorp.image.checksum(data), said=said),
        encoding="utf-8",
    )
    (folder / "better.glorp").write_text(bodies, encoding="utf-8")

    project:pathlib.Path = folder / "patch.yaml"

    project.write_text(
        "include: [game.yaml]\n" +
        "bodies:\n" +
        "    - file: better.glorp\n" +
        f"patches:\n{patches}",
        encoding="utf-8",
    )
    ret:tuple[pathlib.Path, pathlib.Path] = (project, game)

    return ret

def applied(folder:pathlib.Path, patches:str, bodies:str=BODIES) -> bytes:
    """
    Apply patches with the command.

    Args:
        folder: where to work
        patches: the list of them
        bodies: the bodies

    Returns:
        the patched image
    """
    project, game = written(folder, patches, bodies=bodies)
    out:pathlib.Path = folder / "out"

    assert cli_test.run(
        "apply", project, "--game", game, "--out", out,
    ) == 0

    ret:bytes = (out / "game.sfc").read_bytes()

    return ret

def outcome(image:bytes) -> list[int]:
    """
    Run the game's first function and say what can be told of it.

    Args:
        image: the game

    Returns:
        what it stores, and all that a caller counts on
    """
    trace:w65816_trace.Trace = w65816_trace.Trace(MAIN, 0x1FF0)

    trace.poke(MAIN, image)
    # Bumped reads the mirror of this, and has no use for it.
    trace.poke(0x7E044C, bytes(2))
    trace.x = 0x2345
    trace.y = 0x6789
    trace.db = 0x83
    trace.d = 0x300
    trace.set_status(w65816_trace.M)
    trace.push((RETURN_TO - 1) & 0xFFFF, 2)
    trace.run(RETURN_TO)

    ret:list[int] = [
        trace.peek(SEEN, 2),
        trace.x,
        trace.y,
        trace.s,
        trace.db,
        trace.d,
        trace.p & (w65816_trace.M | w65816_trace.X),
    ]

    return ret

def test_original_runs_on_the_trace() -> None:
    """
    The made-up game is one that works, and the mark is after its plp.
    """
    image:bytes = cartridge()

    assert image[AFTER_PLP - MAIN - 1] == 0x28
    assert outcome(image)[0] == 0x69

def test_portable_body_runs_in_the_game(tmp_path:pathlib.Path) -> None:
    """
    It cannot be told from the original, by the game that calls it.
    """
    image:bytes = applied(tmp_path, PORTABLE_PATCH)

    assert image != cartridge()
    assert outcome(image) == outcome(cartridge())

def test_machine_body_runs_in_the_game(tmp_path:pathlib.Path) -> None:
    """
    Its widths are checked by what the map says of the function.
    """
    image:bytes = applied(tmp_path, MACHINE_PATCH)

    assert outcome(image)[0] == 0x6A

def test_portable_body_calls_into_the_game(tmp_path:pathlib.Path) -> None:
    """
    It calls by jsr and by jsl, each in the widths that it was told.
    """
    image:bytes = applied(tmp_path, CALLING_PATCH)

    assert outcome(image) == outcome(cartridge())

def test_all_three_run_together(tmp_path:pathlib.Path) -> None:
    """
    What is lowered can call what else is lowered, and what is asm.
    """
    image:bytes = applied(
        tmp_path,
        PORTABLE_PATCH + MACHINE_PATCH + CALLING_PATCH,
    )

    assert outcome(image)[0] == 0x6A

def test_one_at_a_time_matches_all_at_once(tmp_path:pathlib.Path) -> None:
    """
    Applying is one fold on the SNES too.
    """
    project, game = written(tmp_path, PORTABLE_PATCH + MACHINE_PATCH)
    once:pathlib.Path = tmp_path / "once"
    serial:pathlib.Path = tmp_path / "serial"

    assert cli_test.run("apply", project, "-g", game, "-o", once) == 0
    assert cli_test.run(
        "apply", project, "-g", game, "-o", serial, "-p", "twice",
    ) == 0
    assert cli_test.run("apply", project, "-o", serial, "-p", "more") == 0

    assert (
        (once / "game.sfc").read_bytes() ==
        (serial / "game.sfc").read_bytes()
    )

@pytest.mark.parametrize("order", ("before", "after"))
def test_operand_in_a_body_is_no_jump(
    tmp_path:pathlib.Path,
    order:str,
) -> None:
    """
    Bytes inside a written instruction are not read as a jump.

    Args:
        tmp_path: a folder
        order: when that body is written
    """
    bodies:str = BODIES.replace(
        "imm8(2))\n    asm.rtl()",
        "imm8(2))\n    asm.rtl()\n    asm.lda(long(0x80044C))",
    )
    patches:str = CALLING_PATCH + MACHINE_PATCH

    if (order == "before"):
        patches = MACHINE_PATCH + CALLING_PATCH

    assert outcome(applied(tmp_path, patches, bodies))[0] == 0x6A

def test_what_may_be_a_jump_is_refused(
    tmp_path:pathlib.Path,
    capsys:pytest.CaptureFixture[str],
) -> None:
    """
    Where a function cannot all be followed, an operand may be a jump.
    """
    project, game = written(tmp_path, QUIET_PATCH, bodies=QUIET)
    map_file:pathlib.Path = tmp_path / "game.yaml"
    text:str = map_file.read_text(encoding="utf-8")

    # Without its width, bumped cannot be followed all the way.
    map_file.write_text(
        text.replace(
            "entry_state, state: {m: 1, x: 0}",
            "entry_state, state: {x: 0}",
        ),
        encoding="utf-8",
    )
    out:pathlib.Path = tmp_path / "out"

    assert cli_test.run("apply", project, "-g", game, "-o", out) == 1
    assert "may be jumps" in capsys.readouterr().err
    assert not out.exists()

def test_what_follows_a_return_is_not_known_code(
    tmp_path:pathlib.Path,
    capsys:pytest.CaptureFixture[str],
) -> None:
    """
    A real jump behind a byte of data is not taken for an operand.

    Decoded from the rtl on it is one lda long, but nothing goes that way.
    """
    image:bytearray = bytearray(cartridge())
    hidden:int = image.index(b"\x6b", BUMPED - MAIN) + 1

    image[hidden:hidden + 4] = b"\xaf\x4c\x04\x80"
    project, game = written(
        tmp_path,
        QUIET_PATCH,
        bodies=QUIET,
        data=bytes(image),
    )
    out:pathlib.Path = tmp_path / "out"

    assert cli_test.run("apply", project, "-g", game, "-o", out) == 1
    assert "may be jumps" in capsys.readouterr().err
    assert not out.exists()

def test_what_follows_a_call_proves_no_operand(
    tmp_path:pathlib.Path,
    capsys:pytest.CaptureFixture[str],
) -> None:
    """
    A call can take what follows for a table, and code can be behind it.

    Read as code that comes back, it is an lda long and an rtl.
    """
    image:bytearray = bytearray(cartridge())
    at:int = BUMPED - MAIN

    image[at:at + 9] = b"\x22\x00\x82\x80\xaf\x4c\x04\x80\x6b"
    project, game = written(
        tmp_path,
        QUIET_PATCH,
        bodies=QUIET,
        data=bytes(image),
    )
    out:pathlib.Path = tmp_path / "out"

    assert cli_test.run("apply", project, "-g", game, "-o", out) == 1
    assert "may be jumps" in capsys.readouterr().err
    assert not out.exists()

def test_width_is_never_guessed(
    tmp_path:pathlib.Path,
    capsys:pytest.CaptureFixture[str],
) -> None:
    """
    With nothing said of m, the body is refused and nothing is written.
    """
    project, game = written(
        tmp_path,
        MACHINE_PATCH,
        said="    - {address: 0x808200, kind: entry_state, state: {m: 0}}",
    )
    out:pathlib.Path = tmp_path / "out"

    assert cli_test.run("apply", project, "-g", game, "-o", out) == 1
    assert "m is not known" in capsys.readouterr().err
    assert not out.exists()

@pytest.mark.parametrize("function", ("main", "doubled", "bumped"))
def test_decoded_function_goes_back_the_same(
    tmp_path:pathlib.Path,
    function:str,
) -> None:
    """
    Decode, print, parse and layout give the game's own bytes back.

    Args:
        tmp_path: a folder
        function: which is decoded
    """
    project, game = written(tmp_path, PORTABLE_PATCH)
    decoded:pathlib.Path = tmp_path / "decoded.glorp"

    assert cli_test.run(
        "decode",
        project,
        f"main::{function}",
        "-g",
        game,
        "-o",
        decoded,
    ) == 0

    text:str = decoded.read_text(encoding="utf-8")
    again:pathlib.Path = tmp_path / "again"
    renamed:str = text.replace(f"def {function}(", "def as_it_was(")
    patches:str = (
        f"    - {{name: same, what: 'main::{function}', "
        "to: 'better::as_it_was'}\n"
    )

    again.mkdir()

    assert applied(again, patches, renamed) == cartridge()

def hirom_cartridge(size:int=0x20000) -> bytes:
    """
    Make a HiROM cartridge of nothing but its header.

    Args:
        size: how long it is

    Returns:
        its bytes
    """
    image:bytearray = bytearray(size)

    image[0xFFC0 + 0x15] = 0x21
    glorp.snes.header.write_checksum(
        image,
        glorp.snes.header.MapLayout.HIROM,
    )
    ret:bytes = bytes(image)

    return ret

def test_hirom_shows_whole_banks() -> None:
    """
    A HiROM cartridge's banks are read whole, at 0xC0 and up, in the bank
    of the image named.
    """
    platform:Any = glorp.snes.platform.Platform()
    runs:list[tuple[int, Any]] = platform.loaded(hirom_cartridge(), "target")
    spans:list[tuple[int, int, int, str]] = []

    for position, span in runs:
        spans.append((position, span.start.offset, span.end, span.start.bank))

    assert spans == [
        (0x00000, 0xC00000, 0xC10000, "target"),
        (0x10000, 0xC10000, 0xC20000, "target"),
    ]

@pytest.mark.parametrize("number, place", [
    (0x008123, 0xC08123),
    (0x808123, 0xC08123),
    (0x400123, 0xC00123),
    (0xC10123, 0xC10123),
    (0x000010, 0x7E0010),
    (0x812100, 0x002100),
    (0x7E8000, 0x7E8000),
    (0x306000, 0x306000),
    (0xB07FFF, 0x307FFF),
])
def test_hirom_mirrors_are_one_place(number:int, place:int) -> None:
    """
    On a HiROM image every view of a ROM bank is one place, in that
    image's bank only.

    Args:
        number: as written
        place: its one spelling
    """
    platform:Any = glorp.snes.platform.Platform()
    platform.loaded(hirom_cartridge(), "target")

    assert platform.address(number, bank="target").offset == place
    assert platform.place(number, "target") == place

def test_a_made_image_says_its_layout() -> None:
    """
    An image with no header can say its layout, and one that is no layout
    is refused.
    """
    platform:Any = glorp.snes.platform.Platform()
    runs:list[tuple[int, Any]] = platform.loaded(
        bytes(0x10000),
        "made",
        "HiROM",
    )

    assert runs[0][1].start.offset == 0xC00000
    assert platform.place(0x008000, None) == 0x808000

    with pytest.raises(ValueError, match="no layout"):
        platform.loaded(bytes(0x10000), "made", "SuperROM")

def test_layouts_not_built_are_refused() -> None:
    """
    ExHiROM is not read as if it were another, and a file that is no game
    is no error.
    """
    platform:Any = glorp.snes.platform.Platform()
    image:bytearray = bytearray(0x410000)

    image[0x40FFC0 + 0x15] = 0x25
    glorp.snes.header.write_checksum(
        image,
        glorp.snes.header.MapLayout.EXHIROM,
    )

    with pytest.raises(NotImplementedError, match="ExHiROM"):
        platform.loaded(bytes(image))

    assert platform.loaded(b"not a game") == []

@pytest.mark.parametrize("number, place", [
    (0x008123, 0x808123),
    (0x808123, 0x808123),
    (0x000010, 0x7E0010),
    (0xBF1FFF, 0x7E1FFF),
    (0x812100, 0x002100),
    (0x7F8000, 0x7F8000),
    (0xF00123, 0x700123),
    (0x005FFF, 0x005FFF),
    (0x206000, 0x206000),
    (0xA06000, 0x206000),
])
def test_mirrors_are_one_place(number:int, place:int) -> None:
    """
    An address is read as one spelling of where it is.

    Args:
        number: as pasted
        place: what it is
    """
    platform:Any = glorp.snes.platform.Platform()

    assert platform.address(number).offset == place


def test_an_unbound_helper_is_placed_and_called(
    tmp_path:pathlib.Path,
    monkeypatch:pytest.MonkeyPatch,
) -> None:
    """
    Checks that functions that nothing binds, which call one another, are
    placed in free space and called there.
    """
    monkeypatch.setattr(sys.modules[__name__], "MAP", MAP.replace(
        "variables:\n",
        "    regions:\n        rom:\n            free:\n"
        "                -   {{start: 0x809000, end: 0x809400, " +
        "grade: certain, evidence: e}}\n"
        "variables:\n",
    ))

    image:bytes = applied(tmp_path, CALLING_PATCH, bodies=(
        "from main import seen\n\n"
        "def add(a:UInt16, b:UInt16) -> UInt16:\n    return a + b\n\n"
        "def keep():\n    seen = add(0x1000, 0x234)\n\n"
        "def rewritten():\n    keep()\n    seen = add(seen, 1)\n"
    ))

    assert outcome(image)[0] == 0x1235
