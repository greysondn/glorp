"""
Tests of moving a function on a made-up two-bank LoROM game: a body moved
with a jump left at its entry, an entry moved with its callers written
again, and each thing that cannot be moved refused. The game is run on the
trace before and after.

Every address, name and byte is invented.
"""

import pathlib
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
Where the trace enters.
"""

WORKER:int = 0x808100
"""
A function called by jsr, with branches in it and a call out.
"""

HELPER:int = 0x808300
"""
What worker calls.
"""

FAR:int = 0x808400
"""
A function called by jsl, with a byte of its own data that it reads.
"""

FAR_DEAD:int = FAR + 13
"""
The stp that far's brl jumps over, which nothing reaches.
"""

POINTER:int = 0x80F800
"""
Where a pointer in data may be.
"""

SEEN:int = 0x7E0010
"""
Where main keeps what it worked out.
"""

COPIED:int = 0x7E0020
"""
Where far keeps the byte it read.
"""

RETURN_TO:int = 0x80F004
"""
Where a trace's caller is.
"""

GAME:str = """
def main():
    asm.php()
    asm.rep(imm8(0x30))
    asm.lda(imm16(3))
    asm.jsr(absolute(worker))
    asm.sep(imm8(0x20))
    asm.jsl(long(far))
    asm.rep(imm8(0x20))
    asm.sta(long(seen))
    asm.plp()
    asm.rts()

def worker():
    asm.cmp(imm16(0x10))
    asm.bcs(relative("big"))
    asm.clc()
    asm.adc(imm16(1))
    asm.jsr(absolute(helper))
    asm.bra(relative("done"))
    label("big")
    asm.lda(imm16({zero}))
    label("done")
    asm.rts()

def helper():
    asm.asl(reg.a)
    asm.rts()

def far():
    asm.pha()
    asm.lda(long(far_data))
    asm.sta(long(copied))
    asm.pla()
    asm.brl(relative("next"))
    asm.stp()
    label("next")
    asm.clc()
    asm.adc(imm8({step}))
    asm.rtl()
"""
"""
The game. Far's data byte comes right after its rtl.
"""

STATES:dict[int, dict[str, int]|None] = {
    MAIN: None,
    WORKER: {"m": 0, "x": 0},
    HELPER: {"m": 0, "x": 0},
    FAR: {"m": 1, "x": 0},
}
"""
What each function is entered in.
"""


def cartridge(
    step:int=1,
    zero:int=0,
    pointer:int|None=None,
) -> tuple[bytes, dict[int, int]]:
    """
    Make the game's image: two banks of LoROM.

    Args:
        step: what far adds, to make another game of the same shape
        zero: what worker loads where it is not reached
        pointer: what the pointer in data holds, or None for nothing

    Returns:
        the image, and each function's length with what is its own
    """
    tree:Any = glorp.lexparse.Parser().parse(
        glorp.lexparse.Lexer().tokenize(GAME.format(step=step, zero=zero)),
        namespace="main",
        main_isa="w65816",
    )
    isa:Any = glorp.snes.platform.Platform().instruction_set
    starts:list[int] = list(STATES)
    image:bytearray = bytearray(b"\xdb" * 0x10000)
    lengths:dict[int, int] = {}
    far_data:int = 0
    symbols:dict[str, Any] = {
        "main.seen": glorp.address.Address("snes", None, SEEN),
        "main.copied": glorp.address.Address("snes", None, COPIED),
    }

    for name, start in zip(("main", "worker", "helper", "far"), starts):
        symbols[f"main.{name}"] = glorp.address.Address("snes", None, start)

    # Far's data is after its code, so its code is laid out once to say where.
    for attempt in range(2):
        symbols["main.far_data"] = glorp.address.Address(
            "snes",
            None,
            far_data,
        )

        for body, start in zip(tree.body, starts):
            layout:Any = glorp.layout.Layout([isa], symbols)
            layout.add(
                body,
                glorp.address.Address("snes", None, start),
                entry=STATES[start],
            )
            code:bytes = layout.build()[0]["code"]
            image[start - MAIN:start - MAIN + len(code)] = code
            lengths[start] = len(code)

        far_data = FAR + lengths[FAR]

    image[far_data - MAIN] = 0x42

    if (pointer is not None):
        offset:int = POINTER - MAIN
        image[offset:offset + 3] = pointer.to_bytes(3, "little")
    lengths[FAR] += 1

    header:int = 0x7FC0
    image[header:header + 0x40] = bytes(0x40)
    image[header:header + 21] = b"MADE UP MOVES".ljust(21)
    image[header + 0x15] = 0x20
    image[header + 0x17] = 6

    glorp.snes.header.write_checksum(
        image,
        glorp.snes.header.MapLayout.LOROM,
    )
    ret:tuple[bytes, dict[int, int]] = (bytes(image), lengths)

    return ret

def outcome(image:bytes) -> list[int]:
    """
    Run the game's main and say what can be told of it.

    Args:
        image: the game

    Returns:
        what it stores, and what a caller counts on
    """
    trace:w65816_trace.Trace = w65816_trace.Trace(MAIN, 0x1FF0)

    trace.poke(0x808000, image[:0x8000])
    trace.poke(0x818000, image[0x8000:])
    trace.set_status(w65816_trace.M | w65816_trace.X)
    trace.push((RETURN_TO - 1) & 0xFFFF, 2)
    trace.run(RETURN_TO)

    ret:list[int] = [
        trace.peek(SEEN, 2),
        trace.peek(COPIED, 1),
        trace.s,
        trace.p & (w65816_trace.M | w65816_trace.X),
    ]

    return ret

def game_map(
    data:bytes,
    lengths:dict[int, int],
    worker_extra:str="",
    far_extra:str="",
    more:str="",
    free:str="",
    worker_at:int=WORKER,
    free_from:int=0x80C000,
) -> str:
    """
    Write the game's map.

    Args:
        data: the image
        lengths: each function's length
        worker_extra: lines to add to worker's entry
        far_extra: lines to add to far's entry
        more: annotations to add
        free: free stretches to add, besides the two empty ends of banks
        worker_at: where worker is
        free_from: where the free space of bank 0x80 starts

    Returns:
        the map, as YAML
    """
    far_data:int = FAR + lengths[FAR] - 1
    functions:str = ""

    for name, start in zip(("main", "worker", "helper", "far"), STATES):
        placed:int = start

        if (name == "worker"):
            placed = worker_at

        functions += (
            f"    -   name: {name}\n"
            "        namespace: main\n"
            f"        address: {placed:#x}\n"
            f"        length: {lengths[start]:#x}\n"
        )

        if (name == "worker"):
            functions += worker_extra

        if (name == "far"):
            functions += far_extra

    ret:str = (
        "meta:\n"
        "    game: made up moves\n"
        "    platform: snes\n"
        "    versions:\n"
        f"        usa: {{files: {{main: {glorp.image.checksum(data)}}}}}\n"
        "    regions:\n"
        "        rom:\n"
        "            free:\n"
        f"                - {{start: {free_from:#x}, end: 0x80F000, "
        "grade: certain, evidence: made empty}\n"
        "                - {start: 0x818000, end: 0x81F000, "
        "grade: certain, evidence: made empty}\n"
        f"{free}"
        "variables:\n"
        "    - {name: seen, namespace: main, address: 0x7E0010, length: 2}\n"
        "    - {name: copied, namespace: main, address: 0x7E0020, length: 1}\n"
        f"functions:\n{functions}"
        "annotations:\n"
        f"    - {{address: {far_data:#x}, kind: inline_data, length: 1}}\n"
        f"    - {{address: {FAR_DEAD:#x}, kind: inline_data, length: 1}}\n"
        f"    - {{address: {worker_at:#x}, kind: entry_state, "
        "state: {m: 0, x: 0}}\n"
        f"    - {{address: {HELPER:#x}, kind: entry_state, "
        "state: {m: 0, x: 0}}\n"
        f"    - {{address: {FAR:#x}, kind: entry_state, "
        "state: {m: 1, x: 0}}\n"
        f"{more}"
    )

    return ret

def moved(
    folder:pathlib.Path,
    patches:str,
    data:bytes|None=None,
    **written:Any,
) -> bytes:
    """
    Apply patches to the game, which have to apply.

    Args:
        folder: where to work
        patches: the patches
        data: the game, or None for the made-up one
        written: what else to put in the map

    Returns:
        the image that came out
    """
    lengths:dict[int, int] = cartridge()[1]

    if (data is None):
        data = cartridge()[0]

    game:pathlib.Path = folder / "game.sfc"
    project:pathlib.Path = folder / "game.yaml"
    out:pathlib.Path = folder / "out"

    game.write_bytes(data)
    project.write_text(
        game_map(data, lengths, **written) + f"patches:\n{patches}",
        encoding="utf-8",
    )

    assert (cli_test.run("apply", project, "-g", game, "-o", out) == 0)

    ret:bytes = (out / "game.sfc").read_bytes()

    return ret

def refused(
    folder:pathlib.Path,
    capsys:pytest.CaptureFixture[str],
    patches:str,
    data:bytes|None=None,
    **written:Any,
) -> str:
    """
    Apply patches to the game, which have to be refused.

    Args:
        folder: where to work
        capsys: what captures the command's output
        patches: the patches
        data: the game, or None for the made-up one
        written: what else to put in the map

    Returns:
        what was said to be wrong
    """
    lengths:dict[int, int] = cartridge()[1]

    if (data is None):
        data = cartridge()[0]

    game:pathlib.Path = folder / "game.sfc"
    project:pathlib.Path = folder / "game.yaml"

    game.write_bytes(data)
    project.write_text(
        game_map(data, lengths, **written) + f"patches:\n{patches}",
        encoding="utf-8",
    )

    assert (cli_test.run("apply", project, "-g", game, "--dry-run") != 0)

    ret:str = capsys.readouterr().err

    return ret

def at(image:bytes, address:int, length:int) -> bytes:
    """
    Read bytes of the image.

    Args:
        image: the image
        address: where, in bank 0x80 or 0x81
        length: how many

    Returns:
        them
    """
    offset:int = ((address >> 16) - 0x80) * 0x8000 + (address & 0x7FFF)
    ret:bytes = image[offset:offset + length]

    return ret

def test_the_game_runs() -> None:
    """
    The made-up game works on the trace, and what it works out is known.
    """
    data:bytes = cartridge()[0]

    assert outcome(data) == [0x0009, 0x42, 0x1FF0, 0x30]
    assert at(data, FAR_DEAD, 1) == b"\xdb"

def test_a_body_moves_in_its_bank(tmp_path:pathlib.Path) -> None:
    """
    Worker moves to free space in its own bank, a jmp is left at its entry
    and fill after it, and the game runs the same.
    """
    data, lengths = cartridge()
    image:bytes = moved(
        tmp_path,
        "    - {name: away, move: 'main::worker'}\n",
    )
    length:int = lengths[WORKER]

    assert at(image, WORKER, 3) == b"\x4c\x00\xc0"
    assert at(image, WORKER + 3, length - 3) == b"\xdb" * (length - 3)
    # Its branches are relative and its call stays in the bank.
    assert at(image, 0x80C000, length) == at(data, WORKER, length)
    assert outcome(image) == outcome(data)

def test_a_far_body_moves_to_another_bank(tmp_path:pathlib.Path) -> None:
    """
    Far moves into the next bank, its long read of its own byte and its
    brl go with it, and a jml is left at its entry.
    """
    data, lengths = cartridge()
    image:bytes = moved(
        tmp_path,
        "    - {name: away, move: 'main::far', to: 0x818000}\n",
    )

    assert at(image, FAR, 4) == b"\x5c\x00\x80\x81"
    assert at(image, 0x818000 + lengths[FAR] - 1, 1) == b"\x42"
    assert outcome(image) == outcome(data)

def test_what_returns_by_rts_stays_in_its_bank(
    tmp_path:pathlib.Path,
    capsys:pytest.CaptureFixture[str],
) -> None:
    """
    Worker ends in rts, so it is not moved out of its bank.
    """
    said:str = refused(
        tmp_path,
        capsys,
        "    - {name: away, move: 'main::worker', to: 0x818000}\n",
    )

    assert "not in the bank of 0x818" in said

def test_a_move_finds_room_in_its_own_bank_first(
    tmp_path:pathlib.Path,
) -> None:
    """
    With no place said, two moves go one after the other into the free
    space of the function's own bank.
    """
    data, lengths = cartridge()
    image:bytes = moved(
        tmp_path,
        "    - {name: first, move: 'main::far'}\n" +
        "    - {name: second, move: 'main::worker'}\n",
    )
    after:int = 0x80C000 + lengths[FAR]

    assert at(image, FAR, 3) == b"\x4c\x00\xc0"
    assert at(image, WORKER, 3) == b"\x4c" + (after & 0xFFFF).to_bytes(
        2,
        "little",
    )
    assert outcome(image) == outcome(data)

def test_a_body_too_short_for_a_jump_is_refused(
    tmp_path:pathlib.Path,
    capsys:pytest.CaptureFixture[str],
) -> None:
    """
    Helper is two bytes, with no room for the jump left at its entry.
    """
    said:str = refused(
        tmp_path,
        capsys,
        "    - {name: away, move: 'main::helper'}\n",
    )

    assert "too short for the 3 byte jump" in said

def test_moving_back_gives_the_original(tmp_path:pathlib.Path) -> None:
    """
    Worker, moved, and moved back by a map of the moved game, is the
    original's bytes where it was.
    """
    data, lengths = cartridge()
    length:int = lengths[WORKER]
    first:pathlib.Path = tmp_path / "first"
    second:pathlib.Path = tmp_path / "second"

    first.mkdir()
    second.mkdir()

    image:bytes = moved(
        first,
        "    - {name: away, move: 'main::worker', to: 0x80C000}\n",
    )
    back:bytes = moved(
        second,
        "    - {name: back, move: 'main::worker', to: 0x808100}\n",
        data=image,
        worker_at=0x80C000,
        free_from=0x80D000,
        free=(
            f"                - {{start: {WORKER:#x}, "
            f"end: {WORKER + length:#x}, grade: certain, "
            "evidence: moved away}\n"
        ),
    )

    assert at(back, WORKER, length) == at(data, WORKER, length)
    assert outcome(back) == outcome(data)

def test_an_entry_moves_with_its_callers(tmp_path:pathlib.Path) -> None:
    """
    Worker's entry may move, so main's jsr is written again to the new
    place and nothing but fill is left where worker was.
    """
    data, lengths = cartridge()
    length:int = lengths[WORKER]
    image:bytes = moved(
        tmp_path,
        "    - {name: away, move: 'main::worker', entry: true, " +
        "to: 0x80C000}\n",
        worker_extra="        fixed_entry: false\n",
    )

    assert at(image, MAIN + 6, 3) == b"\x20\x00\xc0"
    assert at(image, WORKER, length) == b"\xdb" * length
    assert outcome(image) == outcome(data)

def test_a_fixed_entry_does_not_move(
    tmp_path:pathlib.Path,
    capsys:pytest.CaptureFixture[str],
) -> None:
    """
    An entry the map does not free stays put.
    """
    said:str = refused(
        tmp_path,
        capsys,
        "    - {name: away, move: 'main::worker', entry: true}\n",
    )

    assert "entry is fixed" in said

def test_a_body_entered_in_its_middle_is_refused(
    tmp_path:pathlib.Path,
    capsys:pytest.CaptureFixture[str],
) -> None:
    """
    A place inside worker that the map says is entered cannot become fill.
    """
    said:str = refused(
        tmp_path,
        capsys,
        "    - {name: away, move: 'main::worker'}\n",
        more=(
            f"    - {{address: {WORKER + 5:#x}, kind: inner_entry, " +
            "name: halfway, namespace: main}\n" +
            f"    - {{address: {WORKER + 5:#x}, kind: entry_state, " +
            "state: {m: 0, x: 0}}\n"
        ),
    )

    assert "that place cannot become fill" in said

def test_a_number_that_may_point_in_is_refused(
    tmp_path:pathlib.Path,
    capsys:pytest.CaptureFixture[str],
) -> None:
    """
    An immediate that is an address inside worker may be one, so the move
    is refused, unless the patch says it is not.
    """
    data:bytes = cartridge(zero=0x8105)[0]
    patch:str = "    - {name: away, move: 'main::worker'"
    said:str = refused(tmp_path, capsys, patch + "}\n", data=data)

    assert "accept_possible_pointers" in said

    accepted:pathlib.Path = tmp_path / "accepted"

    accepted.mkdir()

    image:bytes = moved(
        accepted,
        patch + ", accept_possible_pointers: true}\n",
        data=data,
    )

    assert "number(s) that may point" in capsys.readouterr().out
    assert outcome(image) == outcome(data)

def test_a_pointer_to_the_entry_follows_it(tmp_path:pathlib.Path) -> None:
    """
    A pointer the map knows, to worker's entry, is written again when the
    entry moves.
    """
    data:bytes = cartridge(pointer=WORKER)[0]
    image:bytes = moved(
        tmp_path,
        "    - {name: away, move: 'main::worker', entry: true, " +
        "to: 0x80C000}\n",
        data=data,
        worker_extra="        fixed_entry: false\n",
        more=f"    - {{address: {POINTER:#x}, kind: pointer}}\n",
    )

    assert at(image, POINTER, 3) == b"\x00\xc0\x80"

def test_a_pointer_into_the_middle_is_refused(
    tmp_path:pathlib.Path,
    capsys:pytest.CaptureFixture[str],
) -> None:
    """
    A pointer the map knows, into worker's middle, stops a move.
    """
    said:str = refused(
        tmp_path,
        capsys,
        "    - {name: away, move: 'main::worker'}\n",
        data=cartridge(pointer=WORKER + 3)[0],
        more=f"    - {{address: {POINTER:#x}, kind: pointer}}\n",
    )

    assert "points inside main::worker" in said

def test_a_copy_is_a_function_of_our_own(tmp_path:pathlib.Path) -> None:
    """
    Far, copied by its action, is far again in the next bank, reading its
    own copy of its byte, and the original is as it was.
    """
    data, lengths = cartridge()
    length:int = lengths[FAR]
    copy:int = 0x818000
    image:bytes = moved(
        tmp_path,
        "    []\n",
        far_extra="        action: {type: copy, to: 0x818000}\n",
    )
    own_byte:int = copy + length - 1

    assert at(image, FAR, length) == at(data, FAR, length)
    assert at(image, copy + 1, 1) == b"\xaf"
    assert at(image, copy + 2, 3) == own_byte.to_bytes(3, "little")
    assert at(image, own_byte, 1) == b"\x42"
    assert outcome(image) == outcome(data)

def test_a_moved_build_carries_on(tmp_path:pathlib.Path) -> None:
    """
    A build with a move in it is read back from its receipt, and the move
    applied again changes nothing.
    """
    data:bytes = cartridge()[0]
    image:bytes = moved(
        tmp_path,
        "    - {name: away, move: 'main::far', to: 0x818000}\n",
    )
    project:pathlib.Path = tmp_path / "game.yaml"
    out:pathlib.Path = tmp_path / "out"

    assert (cli_test.run("apply", project, "-o", out) == 0)
    assert (out / "game.sfc").read_bytes() == image
    assert outcome(image) == outcome(data)
