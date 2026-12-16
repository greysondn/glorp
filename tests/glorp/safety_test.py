"""
Tests for each rule that keeps a patch from doing harm.

Each was written because breaking its rule broke no other test.
"""

import pathlib

import pytest

from .. import context
from . import (
    live_test,
    made_up,
    project_test,
)
from .cli_test import (
    REPLACE,
    SET_STATE,
)
from .cli_test import run as cli_test_run

from glorp import cli

glorp = context.glorp

READS_T0:int = 0x01001021
"""
addu v0, t0, zero: what breaks after a load of t0.
"""

ENDS_IN_LOAD:str = """
def loads():
    asm.sll(reg.zero, reg.zero, 0)
    asm.sll(reg.zero, reg.zero, 0)
    asm.sll(reg.zero, reg.zero, 0)
    asm.lw(reg.t0, offset(0, reg.a0))
"""
"""
A body that exactly fits and loads just before whatever is next.
"""

LOAD_FIRST:str = (
    "    - {name: loads, what: 'main::first', to: 'better::loads'}\n"
)
"""
The patch that puts it in.
"""

SECOND_START:str = (
    "variables:\n" +
    "    -   {name: second start, address: 0x80100010, length: 4}\n"
)
"""
A variable that is the instruction after it.
"""


class Dropping:
    """
    A poke that loses what is written to one place.
    """

    def __init__(
        self,
        really:object,
        start:int,
    ) -> None:
        """
        Make one.

        Args:
            really: the poke it stands in for
            start: the place it loses
        """
        self._really:object = really
        self._start:int = start

    def __call__(self, address:int, data:bytes) -> None:
        """
        Poke, unless it is that place.

        Args:
            address: where
            data: what
        """
        if (address != self._start):
            self._really(address, data)


def failed(
    capsys:pytest.CaptureFixture[str],
    *arguments:object,
) -> str:
    """
    Run the command, which has to fail.

    Args:
        capsys: what captures its output
        arguments: what would be typed

    Returns:
        what it said was wrong
    """
    typed:list[str] = []

    for argument in arguments:
        typed.append(str(argument))

    with pytest.raises(SystemExit) as error:
        cli.main(typed)

    assert (error.value.code == 1)

    ret:str = capsys.readouterr().err

    return ret

def add_to_map(folder:pathlib.Path, old:str, new:str) -> None:
    """
    Edit the made-up map.

    Args:
        folder: where it is
        old: what is there, once
        new: what is to be
    """
    path:pathlib.Path = folder / "game.yaml"
    text:str = path.read_text(encoding="utf-8")

    assert (text.count(old) >= 1)

    path.write_text(text.replace(old, new, 1), encoding="utf-8")

def set_game_word(folder:pathlib.Path, at:int, word:int) -> None:
    """
    Change the made-up game, and the checksum its map expects.

    Args:
        folder: where they are
        at: where, from the load
        word: the word
    """
    path:pathlib.Path = folder / "GAME.EXE"
    data:bytearray = bytearray(path.read_bytes())
    was:str = glorp.image.checksum(data)
    data[0x800 + at:0x804 + at] = word.to_bytes(4, "little")
    path.write_bytes(data)
    add_to_map(folder, was, glorp.image.checksum(data))

@pytest.mark.parametrize("guard, message", [
    ("guards: {type: never}", "never written"),
    ("readonly: true", "never written"),
    (
        "guards: {type: memory_equals, params: {name: lives, value: 3}}",
        "running game",
    ),
])
def test_guard_has_to_hold(
    tmp_path:pathlib.Path,
    capsys:pytest.CaptureFixture[str],
    guard:str,
    message:str,
) -> None:
    """
    A guard is the memory's rule, whatever the patch's condition says.
    """
    game:pathlib.Path = made_up.written(tmp_path)
    add_to_map(
        tmp_path,
        "        length: 4\n",
        f"        length: 4\n        {guard}\n",
    )
    plan:pathlib.Path = made_up.patch_file(tmp_path, "a.yaml", SET_STATE)
    found:str = failed(
        capsys, "apply", plan, "-g", game, "-o", tmp_path / "out",
    )

    assert (message in found)

def test_variable_cannot_land_on_a_replaced_function(
    tmp_path:pathlib.Path,
    capsys:pytest.CaptureFixture[str],
) -> None:
    """
    It names the patch that replaced it.
    """
    game:pathlib.Path = made_up.written(tmp_path)
    add_to_map(
        tmp_path,
        "variables:\n",
        "variables:\n" +
        "    -   {name: inside, address: 0x80100004, length: 4}\n",
    )
    plan:pathlib.Path = made_up.patch_file(
        tmp_path,
        "a.yaml",
        REPLACE + "    - {name: poke, what: inside, to: 0}\n",
    )
    found:str = failed(
        capsys, "apply", plan, "-g", game, "-o", tmp_path / "out",
    )

    assert ("inside what a: better first replaced" in found)

def test_later_map_cannot_enter_what_is_replaced(
    tmp_path:pathlib.Path,
    capsys:pytest.CaptureFixture[str],
) -> None:
    """
    A second project may know an entry that the first did not.
    """
    game:pathlib.Path = made_up.written(tmp_path)
    first:pathlib.Path = made_up.patch_file(tmp_path, "a.yaml", REPLACE)
    out:pathlib.Path = tmp_path / "out"

    cli.main(["apply", str(first), "-g", str(game), "-o", str(out)])

    second:pathlib.Path = made_up.patch_file(tmp_path, "b.yaml", "    []\n")
    second.write_text(
        second.read_text(encoding="utf-8") +
        "annotations:\n" +
        "    - {address: 0x80100004, kind: inner_entry}\n",
        encoding="utf-8",
    )

    assert ("is entered at" in failed(capsys, "apply", second, "-o", out))

@pytest.mark.parametrize("is_variable", [False, True])
def test_jump_cannot_be_written_into_what_is_replaced(
    tmp_path:pathlib.Path,
    capsys:pytest.CaptureFixture[str],
    is_variable:bool,
) -> None:
    """
    Neither as a body nor as a value that is an instruction.
    """
    game:pathlib.Path = made_up.written(
        tmp_path,
        bodies=made_up.BODIES + (
            "\ndef jumps():\n" +
            "    asm.j(0x80100004)\n" +
            "    asm.sll(reg.zero, reg.zero, 0)\n"
        ),
    )
    later:str = (
        "    - {name: jumps, what: 'main::second', to: 'better::jumps'}\n"
    )

    if (is_variable):
        later = "    - {name: jumps, what: game state, to: 0x08040001}\n"

    plan:pathlib.Path = made_up.patch_file(tmp_path, "a.yaml", REPLACE + later)
    found:str = failed(
        capsys, "apply", plan, "-g", game, "-o", tmp_path / "out",
    )

    assert ("inside what a: better first replaced" in found)

def test_new_neighbour_is_checked(
    tmp_path:pathlib.Path,
    capsys:pytest.CaptureFixture[str],
) -> None:
    """
    In one command, where the first check's answer was kept.
    """
    game:pathlib.Path = made_up.written(
        tmp_path,
        bodies=ENDS_IN_LOAD,
    )
    add_to_map(
        tmp_path,
        "variables:\n",
        SECOND_START,
    )
    plan:pathlib.Path = made_up.patch_file(
        tmp_path,
        "a.yaml",
        LOAD_FIRST +
        f"    - {{name: reads, what: second start, to: {READS_T0:#x}}}\n",
    )
    found:str = failed(
        capsys, "apply", plan, "-g", game, "-o", tmp_path / "out",
    )

    assert ("a: loads:" in found)

def test_neighbour_is_seen_as_patched(tmp_path:pathlib.Path) -> None:
    """
    What the game had there no longer matters once it is patched.
    """
    game:pathlib.Path = made_up.written(tmp_path, bodies=ENDS_IN_LOAD)
    set_game_word(tmp_path, 0x10, READS_T0)
    add_to_map(
        tmp_path,
        "variables:\n",
        SECOND_START,
    )
    plan:pathlib.Path = made_up.patch_file(
        tmp_path,
        "a.yaml",
        "    - {name: clear, what: second start, to: 0}\n" + LOAD_FIRST,
    )

    cli.main(["apply", str(plan), "-g", str(game), "-o", str(tmp_path / "o")])

    assert ((tmp_path / "o" / "GAME.EXE").is_file())

def test_what_is_in_no_file_is_refused(
    tmp_path:pathlib.Path,
    capsys:pytest.CaptureFixture[str],
) -> None:
    """
    RAM the game fills as it runs cannot be built into a file.
    """
    game:pathlib.Path = made_up.written(tmp_path)
    add_to_map(
        tmp_path,
        "0x100040\n        length",
        "0x100400\n        length",
    )
    plan:pathlib.Path = made_up.patch_file(tmp_path, "a.yaml", SET_STATE)
    found:str = failed(
        capsys, "apply", plan, "-g", game, "-o", tmp_path / "out",
    )

    assert ("in no file" in found)

@pytest.mark.parametrize("place, message", [
    ("address: 0x80108000, length: 4", "has to say its bank"),
    ("address: 0x8010FFFC, length: 8, bank: title", "is not inside"),
])
def test_overlay_is_never_guessed(
    tmp_path:pathlib.Path,
    place:str,
    message:str,
) -> None:
    """
    An address where overlays load says which.
    """
    made_up.written(tmp_path)
    add_to_map(
        tmp_path,
        "    regions:",
        "    banks:\n" +
        "        - {name: title, start: 0x80108000, end: 0x80110000}\n" +
        "    regions:",
    )
    add_to_map(
        tmp_path,
        "variables:\n",
        f"variables:\n    -   {{name: in title, {place}}}\n",
    )

    with pytest.raises(ValueError, match=message):
        project_test.opened(tmp_path)

def test_short_file_reads_as_nothing() -> None:
    """
    A bank that claims more than its file has is not read short.
    """
    span:glorp.address.AddressRange = glorp.address.AddressRange(
        glorp.address.Address("psx", "title", 0x80108000),
        0x80108010,
    )
    held:glorp.image.Image = glorp.image.Image(
        {"a": bytes(8)},
        [glorp.image.Segment(sha1="a", position=0, span=span)],
    )

    assert (held.read(span) is None)

def test_changed_original_is_refused(
    tmp_path:pathlib.Path,
    capsys:pytest.CaptureFixture[str],
) -> None:
    """
    original values would be read from the wrong copy.
    """
    game:pathlib.Path = made_up.written(tmp_path)
    plan:pathlib.Path = made_up.patch_file(tmp_path, "a.yaml", SET_STATE)
    out:pathlib.Path = tmp_path / "out"

    cli.main(["apply", str(plan), "-g", str(game), "-o", str(out)])
    game.write_bytes(b"another file")

    assert ("no longer the original" in failed(capsys, "status", out))

@pytest.mark.parametrize("old, new, message", [
    ("name: GAME.EXE", "name: ../GAME.EXE", "plain file name"),
    ("name: GAME.EXE", "name: 'C:GAME.EXE'", "plain file name"),
])
def test_receipt_name_is_only_a_name(
    tmp_path:pathlib.Path,
    capsys:pytest.CaptureFixture[str],
    old:str,
    new:str,
    message:str,
) -> None:
    """
    It is refused for that, before anything at such a path is read.
    """
    game:pathlib.Path = made_up.written(tmp_path)
    plan:pathlib.Path = made_up.patch_file(tmp_path, "a.yaml", SET_STATE)
    out:pathlib.Path = tmp_path / "out"

    cli.main(["apply", str(plan), "-g", str(game), "-o", str(out)])

    receipt:pathlib.Path = out / "glorp.receipt.yaml"
    receipt.write_text(
        receipt.read_text(encoding="utf-8").replace(old, new),
        encoding="utf-8",
    )

    assert (message in failed(capsys, "status", out))

def test_receipt_cannot_make_a_copy_of_the_original(
    tmp_path:pathlib.Path,
    capsys:pytest.CaptureFixture[str],
) -> None:
    """
    The original is not written, whatever a receipt says.
    """
    game:pathlib.Path = made_up.written(tmp_path)
    plan:pathlib.Path = made_up.patch_file(tmp_path, "a.yaml", "    []\n")
    out:pathlib.Path = tmp_path / "out"

    cli.main(["apply", str(plan), "-g", str(game), "-o", str(out)])

    copy:pathlib.Path = out / "GAME.EXE"
    found:str = failed(capsys, "status", out, "-g", copy)

    assert ("never written" in found)

def test_live_write_twice_is_refused() -> None:
    """
    Two changes of one place have no order.
    """
    host:live_test.Host = live_test.Host(live_test.game())
    change:dict = live_test.worker_change()

    with pytest.raises(ValueError, match="twice"):
        live_test.live.write(
            host,
            live_test.parking(),
            [change, change],
            3,
            host.pause,
        )

def test_live_stack_is_never_written() -> None:
    """
    It is data in use.
    """
    traced:object = live_test.game()
    host:live_test.Host = live_test.Host(traced)
    start:int = live_test.STACK_TOP - 8
    change:dict = live_test.change(start, bytes(4), bytes(4))
    change["is_code"] = False

    with pytest.raises(ValueError, match="stack, which is in use"):
        live_test.live.write(
            host,
            live_test.parking(),
            [change],
            3,
            host.pause,
        )

def test_live_stack_has_to_make_sense() -> None:
    """
    A wrong top would hide what is on it.
    """
    traced:object = live_test.game()
    host:live_test.Host = live_test.Host(traced)
    parking:dict = live_test.parking()
    parking["stack_top"] = live_test.STACK_TOP - 0x40

    with pytest.raises(ValueError, match="cannot be right"):
        live_test.live.write(
            host,
            parking,
            [live_test.worker_change()],
            3,
            host.pause,
        )

def test_live_write_is_read_back(monkeypatch:pytest.MonkeyPatch) -> None:
    """
    A transport that drops a write without saying is caught.
    """
    traced:object = live_test.game()
    host:live_test.Host = live_test.Host(traced)
    change:dict = live_test.worker_change()
    monkeypatch.setattr(
        traced,
        "poke",
        Dropping(traced.poke, live_test.WORKER),
    )

    with pytest.raises(OSError, match="put back"):
        live_test.live.write(
            host,
            live_test.parking(),
            [change],
            3,
            host.pause,
        )

def test_later_map_jump_table_is_checked_on_mips(
    tmp_path:pathlib.Path,
    capsys:pytest.CaptureFixture[str],
) -> None:
    """
    S4 on MIPS: a later map's table points into what is replaced.
    """
    game:pathlib.Path = made_up.written(tmp_path)
    set_game_word(tmp_path, 0x50, 0x80100004)
    first:pathlib.Path = made_up.patch_file(tmp_path, "a.yaml", REPLACE)
    out:pathlib.Path = tmp_path / "out"

    cli.main(["apply", str(first), "-g", str(game), "-o", str(out)])

    second:pathlib.Path = made_up.patch_file(tmp_path, "b.yaml", "    []\n")
    second.write_text(
        second.read_text(encoding="utf-8") +
        "annotations:\n" +
        "    - {address: 0x80100050, kind: jump_table, count: 1}\n",
        encoding="utf-8",
    )

    assert ("points to" in failed(capsys, "apply", second, "-o", out))

def test_initial_program_counter_is_a_known_entry(
    tmp_path:pathlib.Path,
    capsys:pytest.CaptureFixture[str],
) -> None:
    """
    S5 on MIPS: the executable starting in first's middle bars replacing it.
    """
    game:pathlib.Path = made_up.written(tmp_path)
    data:bytearray = bytearray(game.read_bytes())
    was:str = glorp.image.checksum(data)
    data[0x10:0x14] = (0x80100004).to_bytes(4, "little")
    game.write_bytes(data)
    add_to_map(tmp_path, was, glorp.image.checksum(data))
    plan:pathlib.Path = made_up.patch_file(tmp_path, "a.yaml", REPLACE)
    found:str = failed(
        capsys, "apply", plan, "-g", game, "-o", tmp_path / "out",
    )

    assert ("initial program counter enters" in found)

THROUGH:str = """
def through():
    asm.jr(reg.v0)
    asm.sll(reg.zero, reg.zero, 0)
    asm.addiu(reg.v0, reg.zero, 1)
    asm.jr(reg.ra)
    asm.sll(reg.zero, reg.zero, 0)
    asm.sll(reg.zero, reg.zero, 0)
    asm.sll(reg.zero, reg.zero, 0)
    asm.sll(reg.zero, reg.zero, 0)
"""
"""
A function that jumps through v0, to the addiu as its table says.
"""

THROUGH_MAP:str = """
meta:
    game: made up
    platform: psx
    versions:
        usa:
            files:
                main: {sha1}
functions:
    -   name: through
        namespace: main
        address: 0x80100000
        length: 0x20
{table}
"""
"""
Its map, with or without the table.
"""

OWNED_TABLE:str = (
    "annotations:\n" +
    "    - {address: 0x80100040, kind: jump_table, count: 1, " +
    "owner: 'main::through'}\n"
)
"""
The table through owns, which points at its addiu.
"""

CALLER:str = """
def game():
    asm.jal(0x80100010)
    asm.lw(reg.a0, offset(0, reg.a1))
    asm.jr(reg.ra)
    asm.sll(reg.zero, reg.zero, 0)
    asm.sll(reg.zero, reg.zero, 0)
    asm.addu(reg.v0, reg.a0, reg.zero)
    asm.jr(reg.ra)
    asm.sll(reg.zero, reg.zero, 0)
"""
"""
First calls second with a load in the call's slot. Second waits a word.
"""


def through_game(folder:pathlib.Path, table:str, bodies:str) -> pathlib.Path:
    """
    Write the game whose function jumps through a register.

    Args:
        folder: where
        table: the map's annotations, or nothing
        bodies: the bodies

    Returns:
        the game's file
    """
    data:bytearray = bytearray(made_up.executable(THROUGH))
    data[0x840:0x844] = (0x80100008).to_bytes(4, "little")
    ret:pathlib.Path = folder / "GAME.EXE"

    ret.write_bytes(data)
    (folder / "game.yaml").write_text(
        THROUGH_MAP.format(sha1=glorp.image.checksum(data), table=table),
        encoding="utf-8",
    )
    (folder / "better.glorp").write_text(bodies, encoding="utf-8")

    return ret

@pytest.mark.parametrize("table, inserted, message", [
    (OWNED_TABLE, "    asm.addiu(reg.v0, reg.zero, 9)\n", "jump table points"),
    ("", "    asm.addiu(reg.v0, reg.zero, 9)\n", "places nobody said"),
    ("", "", None),
])
def test_edited_body_keeps_what_it_jumps_through_to(
    tmp_path:pathlib.Path,
    capsys:pytest.CaptureFixture[str],
    table:str,
    inserted:str,
    message:str|None,
) -> None:
    """
    S6: an instruction a jump through a register reaches may not move.

    Args:
        tmp_path: a folder
        capsys: what captures the command's output
        table: the map's annotations
        inserted: what the body puts before the table's target
        message: what the refusal says, or None when it applies
    """
    body:str = THROUGH.replace("through", "edited").replace(
        "    asm.addiu(reg.v0, reg.zero, 1)\n",
        inserted + "    asm.addiu(reg.v0, reg.zero, 1)\n",
    )

    # What is inserted takes the room of the last word of padding.
    if (inserted != ""):
        body = body[:body.rindex("    asm.sll")]

    game:pathlib.Path = through_game(tmp_path, table, body)
    plan:pathlib.Path = made_up.patch_file(
        tmp_path,
        "a.yaml",
        "    - {name: edited, what: 'main::through', to: 'better::edited'}\n",
    )
    out:pathlib.Path = tmp_path / "out"

    if (message is None):
        assert (cli_test_run("apply", plan, "-g", game, "-o", out) == 0)
    else:
        assert (message in failed(capsys, "apply", plan, "-g", game, "-o", out))

def test_body_after_the_target_may_change(tmp_path:pathlib.Path) -> None:
    """
    S6: the table's target kept, what no jump reaches may change.
    """
    body:str = THROUGH.replace("through", "edited").replace(
        "    asm.jr(reg.ra)\n    asm.sll(reg.zero, reg.zero, 0)\n" +
        "    asm.sll(reg.zero, reg.zero, 0)\n",
        "    asm.jr(reg.ra)\n    asm.sll(reg.zero, reg.zero, 0)\n" +
        "    asm.addiu(reg.v0, reg.zero, 2)\n",
    )
    game:pathlib.Path = through_game(tmp_path, OWNED_TABLE, body)
    plan:pathlib.Path = made_up.patch_file(
        tmp_path,
        "a.yaml",
        "    - {name: edited, what: 'main::through', to: 'better::edited'}\n",
    )

    assert (cli_test_run(
        "apply", plan, "-g", game, "-o", tmp_path / "out",
    ) == 0)

@pytest.mark.parametrize("first, message", [
    ("    asm.addu(reg.v0, reg.a0, reg.zero)\n", "load"),
    ("    asm.sll(reg.zero, reg.zero, 0)\n", None),
])
def test_caller_load_delay_reaches_the_new_body(
    tmp_path:pathlib.Path,
    capsys:pytest.CaptureFixture[str],
    first:str,
    message:str|None,
) -> None:
    """
    S7: a load in a caller's last slot is not ready for the first word.

    Args:
        tmp_path: a folder
        capsys: what captures the command's output
        first: the new body's first instruction
        message: what the refusal says, or None when it applies
    """
    data:bytes = made_up.executable(CALLER)
    game:pathlib.Path = tmp_path / "GAME.EXE"
    game.write_bytes(data)
    (tmp_path / "game.yaml").write_text(
        made_up.MAP.format(
            sha1=glorp.image.checksum(data),
            grade="unreached",
            extra="",
        ),
        encoding="utf-8",
    )
    (tmp_path / "better.glorp").write_text(
        "def eager():\n" +
        first +
        "    asm.addu(reg.v0, reg.a0, reg.zero)\n" +
        "    asm.jr(reg.ra)\n" +
        "    asm.sll(reg.zero, reg.zero, 0)\n",
        encoding="utf-8",
    )
    plan:pathlib.Path = made_up.patch_file(
        tmp_path,
        "a.yaml",
        "    - {name: eager, what: 'main::second', to: 'better::eager'}\n",
    )
    out:pathlib.Path = tmp_path / "out"

    if (message is None):
        assert (cli_test_run("apply", plan, "-g", game, "-o", out) == 0)
    else:
        assert (message in failed(
            capsys, "apply", plan, "-g", game, "-o", out,
        ).lower())
