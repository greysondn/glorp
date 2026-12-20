"""
Tests for the glorp command, from files to patched files.
"""

import pathlib

import pytest

from .. import context
from . import made_up

from glorp import cli

glorp = context.glorp

BREAK:bytes = b"\x0d\x00\x00\x00"
"""
What fills.
"""

SET_STATE:str = "    - {name: pause, what: game state, to: paused}\n"
"""
A patch of a variable.
"""

REPLACE:str = (
    "    - {name: better first, what: 'main::first', to: 'better::better'}\n"
)
"""
A patch of a function that fits.
"""

EXTEND:str = (
    "    - {name: larger second, what: 'main::second', to: 'better::larger'}\n"
)
"""
A patch of a function that needs the free space after it.
"""


def run(*arguments:object) -> int:
    """
    Run the command.

    Args:
        arguments: what would be typed

    Returns:
        its exit status
    """
    ret:int = 0
    typed:list[str] = []

    for argument in arguments:
        typed.append(str(argument))

    try:
        cli.main(typed)
    except SystemExit as error:
        ret = error.code

    return ret

def patched(folder:pathlib.Path) -> bytes:
    """
    Read what came out, after the header.

    Args:
        folder: the output

    Returns:
        the game's bytes
    """
    ret:bytes = (folder / "GAME.EXE").read_bytes()[0x800:]

    return ret

def test_patches_one_at_a_time_match_all_at_once(
    tmp_path:pathlib.Path,
) -> None:
    """
    Applying is one fold.
    """
    game:pathlib.Path = made_up.written(tmp_path)
    together:pathlib.Path = made_up.patch_file(
        tmp_path,
        "all.yaml",
        SET_STATE + REPLACE + EXTEND,
    )
    once:pathlib.Path = tmp_path / "once"
    serial:pathlib.Path = tmp_path / "serial"

    assert (run("apply", together, "-g", game, "-o", once) == 0)
    assert (run(
        "apply", together, "-g", game, "-o", serial, "-p", "pause",
    ) == 0)
    assert (run("apply", together, "-o", serial, "-p", "better first") == 0)
    assert (run("apply", together, "-o", serial, "-p", "larger second") == 0)
    assert (patched(once) == patched(serial))
    assert (patched(once) != game.read_bytes()[0x800:])

def test_single_patch_files_stack(tmp_path:pathlib.Path) -> None:
    """
    A patch in a file by itself is a project, and several are one fold.
    """
    game:pathlib.Path = made_up.written(tmp_path)
    first:pathlib.Path = made_up.patch_file(tmp_path, "a.yaml", SET_STATE)
    second:pathlib.Path = made_up.patch_file(tmp_path, "b.yaml", REPLACE)
    third:pathlib.Path = made_up.patch_file(tmp_path, "c.yaml", EXTEND)
    once:pathlib.Path = tmp_path / "once"
    serial:pathlib.Path = tmp_path / "serial"

    assert (run("apply", first, second, third, "-g", game, "-o", once) == 0)
    assert (run("apply", first, "-g", game, "-o", serial) == 0)
    assert (run("apply", second, third, "-o", serial) == 0)
    assert (patched(once) == patched(serial))

def test_replace_fills_with_what_stops(tmp_path:pathlib.Path) -> None:
    """
    The body goes at the entry and only the extent is filled.
    """
    game:pathlib.Path = made_up.written(tmp_path)
    plan:pathlib.Path = made_up.patch_file(tmp_path, "a.yaml", REPLACE)

    assert (run("apply", plan, "-g", game, "-o", tmp_path / "out") == 0)

    found:bytes = patched(tmp_path / "out")

    assert (found[:4] == b"\x07\x00\x02\x24")
    assert (found[12:16] == BREAK)
    assert (found[16:] == game.read_bytes()[0x810:])

def test_free_space_is_room_and_unused_is_left(
    tmp_path:pathlib.Path,
) -> None:
    """
    Free bytes the body does not use are left alone.
    """
    game:pathlib.Path = made_up.written(tmp_path)
    plan:pathlib.Path = made_up.patch_file(tmp_path, "a.yaml", EXTEND)

    assert (run("apply", plan, "-g", game, "-o", tmp_path / "out") == 0)

    found:bytes = patched(tmp_path / "out")

    assert (found[0x28:] == bytes(made_up.GAME_BYTES - 0x28))
    assert (found[0x20:0x24] == b"\x08\x00\xe0\x03")

def test_weak_free_space_has_to_be_accepted(
    tmp_path:pathlib.Path,
    caplog:pytest.LogCaptureFixture,
    capsys:pytest.CaptureFixture[str],
) -> None:
    """
    The error says how short it is, and accepting is in the patch.
    """
    game:pathlib.Path = made_up.written(tmp_path, grade="unobserved")
    plain:pathlib.Path = made_up.patch_file(tmp_path, "a.yaml", EXTEND)
    accepted:pathlib.Path = made_up.patch_file(
        tmp_path,
        "b.yaml",
        EXTEND.replace("}", ", accept: unobserved}"),
    )

    assert (run("apply", plain, "-g", game, "-o", tmp_path / "out") == 1)
    assert ("8 bytes short" in capsys.readouterr().err)
    assert (not (tmp_path / "out").exists())
    assert (run("apply", accepted, "-g", game, "-o", tmp_path / "out") == 0)
    assert ("graded unobserved" in capsys.readouterr().out)

def test_one_bad_patch_writes_nothing(tmp_path:pathlib.Path) -> None:
    """
    All or nothing, on a new build and on one being carried on.
    """
    game:pathlib.Path = made_up.written(tmp_path)
    good:pathlib.Path = made_up.patch_file(tmp_path, "a.yaml", SET_STATE)
    bad:pathlib.Path = made_up.patch_file(
        tmp_path,
        "b.yaml",
        REPLACE +
        "    - {name: too big, what: 'main::first', to: 'better::larger'}\n",
    )
    out:pathlib.Path = tmp_path / "out"

    assert (run("apply", bad, "-g", game, "-o", out) == 1)
    assert (not out.exists())
    assert (run("apply", good, "-g", game, "-o", out) == 0)

    before:bytes = patched(out)
    receipt:bytes = (out / "glorp.receipt.yaml").read_bytes()

    assert (run("apply", bad, "-o", out) == 1)
    assert (patched(out) == before)
    assert ((out / "glorp.receipt.yaml").read_bytes() == receipt)

def test_applying_again_changes_nothing(tmp_path:pathlib.Path) -> None:
    """
    Not the files and not the receipt.
    """
    game:pathlib.Path = made_up.written(tmp_path)
    plan:pathlib.Path = made_up.patch_file(
        tmp_path,
        "a.yaml",
        SET_STATE + REPLACE + EXTEND,
    )
    out:pathlib.Path = tmp_path / "out"

    assert (run("apply", plan, "-g", game, "-o", out) == 0)

    receipt:bytes = (out / "glorp.receipt.yaml").read_bytes()
    built:bytes = patched(out)

    assert (run("apply", plan, "-o", out) == 0)
    assert (patched(out) == built)
    assert ((out / "glorp.receipt.yaml").read_bytes() == receipt)

def test_later_variable_wins(tmp_path:pathlib.Path) -> None:
    """
    And original is read from the user's copy.
    """
    game:pathlib.Path = made_up.written(tmp_path)
    first:pathlib.Path = made_up.patch_file(tmp_path, "a.yaml", SET_STATE)
    second:pathlib.Path = made_up.patch_file(
        tmp_path,
        "b.yaml",
        "    - {name: restore, what: game state, to: usual}\n",
    )
    out:pathlib.Path = tmp_path / "out"

    assert (run("apply", first, "-g", game, "-o", out) == 0)
    assert (patched(out)[0x40:0x44] == b"\x20\x00\x00\x00")
    assert (run("apply", second, "-o", out) == 0)
    assert (patched(out)[0x40:0x44] == bytes(4))

def test_two_replacements_of_one_function_conflict(
    tmp_path:pathlib.Path,
    capsys:pytest.CaptureFixture[str],
) -> None:
    """
    The error names who was there first.
    """
    game:pathlib.Path = made_up.written(
        tmp_path,
        bodies=made_up.BODIES + (
            "\ndef other():\n" +
            "    asm.jr(reg.ra)\n" +
            "    asm.sll(reg.zero, reg.zero, 0)\n"
        ),
    )
    first:pathlib.Path = made_up.patch_file(tmp_path, "a.yaml", REPLACE)
    second:pathlib.Path = made_up.patch_file(
        tmp_path,
        "b.yaml",
        "    - {name: other, what: 'main::first', to: 'better::other'}\n",
    )
    out:pathlib.Path = tmp_path / "out"

    assert (run("apply", first, "-g", game, "-o", out) == 0)
    assert (run("apply", second, "-o", out) == 1)
    assert ("a: better first" in capsys.readouterr().err)

@pytest.mark.parametrize("extra", [
    "annotations:\n    - {address: 0x80100008, kind: inner_entry}",
    "annotations:\n" +
    "    - {address: 0x80100050, kind: jump_table, count: 1}",
])
def test_known_inner_entry_is_an_error(
    tmp_path:pathlib.Path,
    extra:str,
) -> None:
    """
    A person's word and a table's entry both count.
    """
    game:pathlib.Path = made_up.written(tmp_path, extra)
    data:bytearray = bytearray(game.read_bytes())
    data[0x850:0x854] = (0x80100004).to_bytes(4, "little")
    game.write_bytes(data)
    described:pathlib.Path = tmp_path / "game.yaml"
    described.write_text(
        described.read_text(encoding="utf-8").replace(
            glorp.image.checksum(made_up.executable()),
            glorp.image.checksum(data),
        ),
        encoding="utf-8",
    )
    plan:pathlib.Path = made_up.patch_file(tmp_path, "a.yaml", REPLACE)

    assert (run("apply", plan, "-g", game, "-o", tmp_path / "out") == 1)

@pytest.mark.parametrize("is_data", [False, True])
def test_jump_into_the_middle_is_found(
    tmp_path:pathlib.Path,
    is_data:bool,
) -> None:
    """
    Glorp finds it, and inline_data is how to say it is not one.
    """
    extra:str = ""

    if (is_data):
        extra = (
            "annotations:\n" +
            "    - {address: 0x80100060, kind: inline_data, length: 4}"
        )

    game:pathlib.Path = made_up.written(tmp_path, extra)
    data:bytearray = bytearray(game.read_bytes())
    data[0x860:0x864] = (0x0C040001).to_bytes(4, "little")
    game.write_bytes(data)
    described:pathlib.Path = tmp_path / "game.yaml"
    described.write_text(
        described.read_text(encoding="utf-8").replace(
            glorp.image.checksum(made_up.executable()),
            glorp.image.checksum(data),
        ),
        encoding="utf-8",
    )
    plan:pathlib.Path = made_up.patch_file(tmp_path, "a.yaml", REPLACE)
    status:int = run("apply", plan, "-g", game, "-o", tmp_path / "out")

    assert (status == int(not is_data))

@pytest.mark.parametrize("when, status", [
    ("{type: never}", 0),
    ("{type: memory_equals, params: {name: lives, value: 3}}", 1),
])
def test_condition_on_files(
    tmp_path:pathlib.Path,
    when:str,
    status:int,
) -> None:
    """
    Never is skipped, and looking at memory needs a running game.
    """
    game:pathlib.Path = made_up.written(tmp_path)
    plan:pathlib.Path = made_up.patch_file(
        tmp_path,
        "a.yaml",
        f"    - {{name: pause, what: game state, to: 2, when: {when}}}\n",
    )
    out:pathlib.Path = tmp_path / "out"

    assert (run("apply", plan, "-g", game, "-o", out) == status)

    if (status == 0):
        assert (patched(out) == game.read_bytes()[0x800:])

def test_original_is_never_written(tmp_path:pathlib.Path) -> None:
    """
    Not even when the output is its own folder.
    """
    game:pathlib.Path = made_up.written(tmp_path)
    before:bytes = game.read_bytes()
    plan:pathlib.Path = made_up.patch_file(tmp_path, "a.yaml", SET_STATE)

    assert (run("apply", plan, "-g", game, "-o", tmp_path) == 1)
    assert (game.read_bytes() == before)

def test_changed_output_is_refused(tmp_path:pathlib.Path) -> None:
    """
    The receipt would no longer be true.
    """
    game:pathlib.Path = made_up.written(tmp_path)
    plan:pathlib.Path = made_up.patch_file(tmp_path, "a.yaml", SET_STATE)
    out:pathlib.Path = tmp_path / "out"

    assert (run("apply", plan, "-g", game, "-o", out) == 0)

    (out / "GAME.EXE").write_bytes(b"something else")

    assert (run("apply", plan, "-o", out) == 1)
    assert (run("status", out) == 1)

def test_moved_original_is_given_again(tmp_path:pathlib.Path) -> None:
    """
    It is known by its checksum, not its name.
    """
    game:pathlib.Path = made_up.written(tmp_path)
    first:pathlib.Path = made_up.patch_file(tmp_path, "a.yaml", SET_STATE)
    second:pathlib.Path = made_up.patch_file(tmp_path, "b.yaml", REPLACE)
    out:pathlib.Path = tmp_path / "out"

    assert (run("apply", first, "-g", game, "-o", out) == 0)

    moved:pathlib.Path = game.rename(tmp_path / "renamed.bin")

    assert (run("apply", second, "-o", out) == 1)
    assert (run("apply", second, "-g", moved, "-o", out) == 0)

def test_dry_run_writes_nothing(tmp_path:pathlib.Path) -> None:
    """
    It does everything else.
    """
    game:pathlib.Path = made_up.written(tmp_path)
    plan:pathlib.Path = made_up.patch_file(tmp_path, "a.yaml", REPLACE)
    out:pathlib.Path = tmp_path / "out"

    assert (run("apply", plan, "-g", game, "-o", out, "--dry-run") == 0)
    assert (not out.exists())

def test_function_action_is_a_patch(tmp_path:pathlib.Path) -> None:
    """
    An entire project needs no patch list.
    """
    game:pathlib.Path = made_up.written(tmp_path)
    described:pathlib.Path = tmp_path / "game.yaml"
    described.write_text(
        described.read_text(encoding="utf-8").replace(
            "        length: 0x10\n",
            "        length: 0x10\n" +
            "        action: {type: replace, body: 'better::better'}\n",
            1,
        ),
        encoding="utf-8",
    )
    plan:pathlib.Path = made_up.patch_file(tmp_path, "a.yaml", "    []\n")

    assert (run("apply", plan, "-g", game, "-o", tmp_path / "out") == 0)
    assert (patched(tmp_path / "out")[12:16] == BREAK)

def test_decoded_function_goes_back_identical(
    tmp_path:pathlib.Path,
) -> None:
    """
    Out to the Pythonic form and in again, by the command alone.
    """
    game:pathlib.Path = made_up.written(tmp_path)
    plan:pathlib.Path = made_up.patch_file(
        tmp_path,
        "a.yaml",
        "    - {name: same, what: 'main::second', to: 'better::second'}\n",
    )
    body:pathlib.Path = tmp_path / "second.glorp"
    out:pathlib.Path = tmp_path / "out"

    assert (run(
        "decode", tmp_path / "game.yaml", "main::second",
        "-g", game, "-o", body,
    ) == 0)

    (tmp_path / "better.glorp").write_bytes(body.read_bytes())

    assert (run("apply", plan, "-g", game, "-o", out) == 0)
    assert (patched(out) == game.read_bytes()[0x800:])

def test_decode_portable_leaves_what_it_cannot_raise_as_it_is(
    tmp_path:pathlib.Path,
) -> None:
    """
    A processor with no fragments, or a function that is not all of them,
    is written as instructions, as without the flag.
    """
    game:pathlib.Path = made_up.written(tmp_path)
    plain:pathlib.Path = tmp_path / "plain.glorp"
    portable:pathlib.Path = tmp_path / "portable.glorp"

    assert (run(
        "decode", tmp_path / "game.yaml", "main::second",
        "-g", game, "-o", plain,
    ) == 0)
    assert (run(
        "decode", tmp_path / "game.yaml", "main::second",
        "--portable", "-g", game, "-o", portable,
    ) == 0)
    assert (portable.read_bytes() == plain.read_bytes())

def test_identify_and_list(
    tmp_path:pathlib.Path,
    capsys:pytest.CaptureFixture[str],
) -> None:
    """
    They print what is to be pasted, and both names.
    """
    game:pathlib.Path = made_up.written(tmp_path)

    assert (run("identify", game) == 0)
    assert (glorp.image.checksum(game.read_bytes()) in capsys.readouterr().out)
    assert (run("list", tmp_path / "game.yaml") == 0)
    assert ("game state = game_state" in capsys.readouterr().out)

@pytest.mark.parametrize("length", [0x400, 0x20000])
def test_identify_says_nothing_of_sound_ram(
    tmp_path:pathlib.Path,
    capsys:pytest.CaptureFixture[str],
    length:int,
) -> None:
    """
    A file of any size is identified, and none is claimed to load into the
    sound chip, whose RAM a file cannot say it is.
    """
    game:pathlib.Path = tmp_path / "game.sfc"
    game.write_bytes(bytes(length))

    assert (run("identify", game) == 0)

    said:str = capsys.readouterr().out

    assert (glorp.image.checksum(game.read_bytes()) in said)
    assert ("apu" not in said)

def test_receipt_cannot_point_out_of_its_folder(
    tmp_path:pathlib.Path,
) -> None:
    """
    A name in it is only ever a name.
    """
    game:pathlib.Path = made_up.written(tmp_path)
    plan:pathlib.Path = made_up.patch_file(tmp_path, "a.yaml", SET_STATE)
    out:pathlib.Path = tmp_path / "out"

    assert (run("apply", plan, "-g", game, "-o", out) == 0)

    receipt:pathlib.Path = out / "glorp.receipt.yaml"
    receipt.write_text(
        receipt.read_text(encoding="utf-8").replace(
            "name: GAME.EXE",
            "name: ../GAME.EXE",
        ),
        encoding="utf-8",
    )

    assert (run("status", out) == 1)
