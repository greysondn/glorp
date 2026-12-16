"""
Tests of the site action, each change on the made-up game of project_test.

Every address, name and byte is invented. Main is entered with nothing
said, so each site says the state it is decoded in.
"""

import pathlib

import pytest

from ... import context
from .. import cli_test
from . import (
    graph_test,
    project_test,
)

glorp = context.glorp

STORE:int = 0x808014
"""
Where main's sta long to seen is.
"""

CALL:int = 0x80800B
"""
Where main's jsl to bumped is.
"""

LOAD:int = 0x808401
"""
Where bumped's lda long is.
"""

SPARE:int = 0x808600
"""
Where nothing is, for code a test puts.
"""


def site(name:str, lines:str) -> str:
    """
    Write a patch that is a site.

    Args:
        name: the patch's name
        lines: what the site says, one key to a line

    Returns:
        the patch, as a project lists it
    """
    ret:str = f"    -   name: {name}\n        site:\n"

    for line in lines.strip().splitlines():
        ret += f"            {line.strip()}\n"

    return ret

def applied(
    folder:pathlib.Path,
    patches:str,
    data:bytes|None=None,
    said:str=project_test.SAID,
    bodies:str=project_test.QUIET,
    settings:str="",
) -> bytes:
    """
    Apply patches, which have to apply.

    Args:
        folder: where to work
        patches: the patches
        data: the game, or None for the made-up one
        said: the annotations
        bodies: the bodies
        settings: the project's settings, as YAML

    Returns:
        the image that came out
    """
    project, game = project_test.written(
        folder,
        patches,
        said=said,
        bodies=bodies,
        data=data,
    )

    if (settings != ""):
        project.write_text(
            project.read_text(encoding="utf-8") + settings,
            encoding="utf-8",
        )

    out:pathlib.Path = folder / "out"

    assert (cli_test.run("apply", project, "-g", game, "-o", out) == 0)

    ret:bytes = (out / "game.sfc").read_bytes()

    return ret

def at(image:bytes, address:int, length:int) -> bytes:
    """
    Read bytes of an image.

    Args:
        image: the image
        address: where
        length: how many

    Returns:
        them
    """
    offset:int = address - project_test.MAIN
    ret:bytes = image[offset:offset + length]

    return ret

def refused(
    folder:pathlib.Path,
    capsys:pytest.CaptureFixture[str],
    patches:str,
    data:bytes|None=None,
    said:str=project_test.SAID,
) -> str:
    """
    Apply patches, which have to be refused.

    Args:
        folder: where to work
        capsys: what captures the command's output
        patches: the patches
        data: the game, or None for the made-up one
        said: the annotations

    Returns:
        what was said to be wrong
    """
    if (data is None):
        data = project_test.cartridge()

    ret:str = graph_test.refused(folder, capsys, patches, data, said=said)

    return ret

def test_no_op_stops_the_store(tmp_path:pathlib.Path) -> None:
    """
    The sta becomes nops, and seen is never written.
    """
    image:bytes = applied(tmp_path, site("quiet store", f"""
        address: {STORE:#x}
        state: {{m: 0, x: 0}}
        expect: sta
        change: no_op
    """))

    assert (at(image, STORE, 4) == b"\xea" * 4)

def test_track_changes_nothing(tmp_path:pathlib.Path) -> None:
    """
    What is there is checked, and the game is as it was.
    """
    image:bytes = applied(tmp_path, site("known store", f"""
        address: {STORE:#x}
        state: {{m: 0}}
        expect: sta
        change: track
    """))

    assert (image == project_test.cartridge())

def test_return_by_the_functions_convention(tmp_path:pathlib.Path) -> None:
    """
    Doubled is called by jsr, so its asl becomes rts.
    """
    image:bytes = applied(tmp_path, site("no doubling", f"""
        address: {project_test.DOUBLED:#x}
        state: {{m: 0, x: 0}}
        expect: asl
        change: return
    """))

    assert (at(image, project_test.DOUBLED, 1) == b"\x60")

def test_return_outside_a_function_is_said(
    tmp_path:pathlib.Path,
    capsys:pytest.CaptureFixture[str],
) -> None:
    """
    Where no function's convention says, rts or rtl has to be.
    """
    data:bytes = graph_test.patched(SPARE, b"\xea\x60")

    assert ("say returns" in refused(tmp_path, capsys, site("back", f"""
        address: {SPARE:#x}
        expect: nop
        change: return
    """), data))

@pytest.mark.parametrize("to, expected", [
    (0x808400, b"\x4c\x00\x84"),
    (0x818000, None),
])
def test_retarget_stays_in_its_bank(
    tmp_path:pathlib.Path,
    capsys:pytest.CaptureFixture[str],
    to:int,
    expected:bytes|None,
) -> None:
    """
    A jmp goes elsewhere in its own bank, and not to another.

    Args:
        tmp_path: a folder
        capsys: what captures the command's output
        to: where it is to go
        expected: its new bytes, or None when it is refused
    """
    data:bytes = graph_test.patched(SPARE, b"\x4c\x00\x82")
    patch:str = site("elsewhere", f"""
        address: {SPARE:#x}
        expect: jmp
        goes_to: {project_test.DOUBLED:#x}
        change: retarget
        to: {to:#x}
    """)

    if (expected is None):
        assert ("own bank" in refused(tmp_path, capsys, patch, data))
    else:
        assert (at(applied(tmp_path, patch, data), SPARE, 3) == expected)

def test_always_keeps_the_offset(tmp_path:pathlib.Path) -> None:
    """
    A bne becomes a bra to the same place.
    """
    data:bytes = graph_test.patched(SPARE, b"\xd0\x02")
    image:bytes = applied(tmp_path, site("always", f"""
        address: {SPARE:#x}
        expect: bne
        goes_to: {SPARE + 4:#x}
        change: always
    """), data)

    assert (at(image, SPARE, 2) == b"\x80\x02")

def test_load_takes_a_named_setting(tmp_path:pathlib.Path) -> None:
    """
    Bumped's lda long becomes lda of the build's number, in bytes.
    """
    image:bytes = applied(
        tmp_path,
        site("fixed", f"""
            address: {LOAD:#x}
            state: {{m: 1, x: 0}}
            expect: lda
            change: load
            value: start
        """),
        settings="settings:\n    start: 0x2A\n",
    )

    assert (at(image, LOAD, 4) == b"\xa9\x2a\xea\xea")

def test_load_without_its_setting_is_refused(
    tmp_path:pathlib.Path,
    capsys:pytest.CaptureFixture[str],
) -> None:
    """
    A setting that is not given is not guessed.
    """
    assert ("not given" in refused(tmp_path, capsys, site("fixed", f"""
        address: {LOAD:#x}
        state: {{m: 1}}
        expect: lda
        change: load
        value: start
    """)))

@pytest.mark.parametrize("mnemonic, immediate, from_long", [
    ("adc", 0x69, b"\x6f\x00\x20\x7e"),
    ("and", 0x29, b"\x2f\x00\x20\x7e"),
    ("cmp", 0xC9, b"\xcf\x00\x20\x7e"),
    ("eor", 0x49, b"\x4f\x00\x20\x7e"),
    ("ora", 0x09, b"\x0f\x00\x20\x7e"),
    ("sbc", 0xE9, b"\xef\x00\x20\x7e"),
])
def test_load_takes_the_arithmetic_loads(
    tmp_path:pathlib.Path,
    mnemonic:str,
    immediate:int,
    from_long:bytes,
) -> None:
    """
    An adc, and, cmp, eor, ora or sbc from a long address is the same
    instruction of a number, with the immediate's opcode.

    Args:
        tmp_path: a folder
        mnemonic: the instruction
        immediate: the opcode of its form of a number
        from_long: the bytes put in the game
    """
    data:bytes = graph_test.patched(SPARE, from_long)
    image:bytes = applied(tmp_path, site("number", f"""
        address: {SPARE:#x}
        state: {{m: 1}}
        expect: {mnemonic}
        change: load
        value: 7
    """), data)
    assert (at(image, SPARE, 4) == bytes((immediate, 7, 0xEA, 0xEA)))

def test_load_changes_the_number_of_an_immediate(
    tmp_path:pathlib.Path,
) -> None:
    """
    An lda of a number becomes an lda of the build's number, in the width
    it had.
    """
    data:bytes = graph_test.patched(SPARE, b"\xa9\x05")
    image:bytes = applied(tmp_path, site("number", f"""
        address: {SPARE:#x}
        state: {{m: 1}}
        expect: lda
        change: load
        value: start
    """), data, settings="settings:\n    start: 0x2A\n")

    assert (at(image, SPARE, 2) == b"\xa9\x2a")

def test_load_of_an_immediate_has_to_fit(
    tmp_path:pathlib.Path,
    capsys:pytest.CaptureFixture[str],
) -> None:
    """
    A number too wide for the immediate there is refused.
    """
    data:bytes = graph_test.patched(SPARE, b"\xa9\x05")

    assert ("is not 1 bytes" in refused(tmp_path, capsys, site("number", f"""
        address: {SPARE:#x}
        state: {{m: 1}}
        expect: lda
        change: load
        value: 0x123
    """), data))

def test_retarget_makes_a_call_a_jump(tmp_path:pathlib.Path) -> None:
    """
    A jsr becomes a jmp to another place in its bank, the same length.
    """
    data:bytes = graph_test.patched(SPARE, b"\x20\x00\x82")
    image:bytes = applied(tmp_path, site("skip", f"""
        address: {SPARE:#x}
        expect: jsr
        goes_to: {project_test.DOUBLED:#x}
        change: retarget
        to: 0x808400
    """), data)

    assert (at(image, SPARE, 3) == b"\x4c\x00\x84")

def test_a_site_over_two_calls_says_where_each_goes(
    tmp_path:pathlib.Path,
    capsys:pytest.CaptureFixture[str],
) -> None:
    """
    Two jsr in a row are one site that says both targets, in order, and not
    fewer.
    """
    data:bytes = graph_test.patched(SPARE, b"\x20\x00\x82\x20\x00\x82")
    first:str = f"{project_test.DOUBLED:#x}"
    patch:str = site("both", f"""
        address: {SPARE:#x}
        expect: [jsr, jsr]
        goes_to: [{first}, {first}]
        change: no_op
    """)

    assert (at(applied(tmp_path, patch, data), SPARE, 6) == b"\xea" * 6)
    (tmp_path / "second").mkdir()

    assert ("say each" in refused(tmp_path / "second", capsys, site("one", f"""
        address: {SPARE:#x}
        expect: [jsr, jsr]
        goes_to: {first}
        change: no_op
    """), data))

def test_hook_names_its_way_back(tmp_path:pathlib.Path) -> None:
    """
    lda and pla become a jml, and a body can name where to come back.
    """
    image:bytes = applied(
        tmp_path,
        site("hooked", f"""
            address: {LOAD:#x}
            state: {{m: 1, x: 0}}
            expect: [lda, pla]
            change: hook
            to: {SPARE:#x}
            label: main::hooked
        """) +
        "    - {name: back, what: 'main::doubled', to: 'better::back'}\n",
        bodies=(
            "from main import hooked\n" +
            "def back():\n    asm.jml(long(hooked.next))\n"
        ),
    )

    assert (at(image, LOAD, 5) == b"\x5c\x00\x86\x80\xea")
    assert (at(image, project_test.DOUBLED, 4) == b"\x5c\x06\x84\x80")

def test_hook_longer_than_it_covers_is_refused(
    tmp_path:pathlib.Path,
    capsys:pytest.CaptureFixture[str],
) -> None:
    """
    A jml does not fit over one asl.
    """
    assert ("bytes short" in refused(tmp_path, capsys, site("hooked", f"""
        address: {project_test.DOUBLED:#x}
        state: {{m: 0, x: 0}}
        expect: asl
        change: hook
        to: {SPARE:#x}
    """)))

def test_call_goes_to_another_place(tmp_path:pathlib.Path) -> None:
    """
    Main's jsl is pointed at a bare rtl.
    """
    data:bytes = graph_test.patched(SPARE, b"\x6b")
    image:bytes = applied(tmp_path, site("no bump", f"""
        address: {CALL:#x}
        state: {{m: 1, x: 0}}
        expect: jsl
        goes_to: {project_test.BUMPED:#x}
        change: call
        to: {SPARE:#x}
    """), data)

    assert (at(image, CALL, 4) == b"\x22\x00\x86\x80")

def test_where_a_call_goes_has_to_be_said(
    tmp_path:pathlib.Path,
    capsys:pytest.CaptureFixture[str],
) -> None:
    """
    A site over a jump or call names where it goes.
    """
    assert ("goes_to" in refused(tmp_path, capsys, site("no bump", f"""
        address: {CALL:#x}
        state: {{m: 1}}
        expect: jsl
        change: call
        to: {SPARE:#x}
    """)))

def test_operand_long_names_another_place(tmp_path:pathlib.Path) -> None:
    """
    Main stores to 0x7E0020 in place of seen.
    """
    image:bytes = applied(tmp_path, site("elsewhere", f"""
        address: {STORE:#x}
        state: {{m: 0}}
        expect: sta
        change: operand
        to: 0x7E0020
    """))

    assert (at(image, STORE, 4) == b"\x8f\x20\x00\x7e")

@pytest.mark.parametrize("to, expected", [
    (0x7E0030, b"\x8d\x30\x00"),
    (0x7E3000, None),
])
def test_operand_has_to_be_reached_by_the_data_bank(
    tmp_path:pathlib.Path,
    capsys:pytest.CaptureFixture[str],
    to:int,
    expected:bytes|None,
) -> None:
    """
    With the data bank 0x80, work RAM's low 8 KB shows, and the rest not.

    Args:
        tmp_path: a folder
        capsys: what captures the command's output
        to: what the sta is to name
        expected: its new bytes, or None when it is refused
    """
    data:bytes = graph_test.patched(SPARE, b"\x8d\x10\x00")
    patch:str = site("elsewhere", f"""
        address: {SPARE:#x}
        state: {{m: 1, db: 0x80}}
        expect: sta
        change: operand
        to: {to:#x}
    """)

    if (expected is None):
        assert ("cannot reach" in refused(tmp_path, capsys, patch, data))
    else:
        assert (at(applied(tmp_path, patch, data), SPARE, 3) == expected)

@pytest.mark.parametrize("byte, status", [(0x05, 0), (0x06, 1)])
def test_byte_checks_the_byte_there(
    tmp_path:pathlib.Path,
    byte:int,
    status:int,
) -> None:
    """
    The number main's last lda loads, with the byte expected there.

    Args:
        tmp_path: a folder
        byte: the byte expected
        status: what the command ends with
    """
    project, game = project_test.written(
        tmp_path,
        site("nine", f"""
            address: 0x80801A
            change: byte
            byte: {byte:#x}
            value: 9
        """),
        bodies=project_test.QUIET,
    )
    out:pathlib.Path = tmp_path / "out"

    assert (cli_test.run("apply", project, "-g", game, "-o", out) == status)

    if (status == 0):
        assert (at((out / "game.sfc").read_bytes(), 0x80801A, 1) == b"\x09")

def test_unexpected_instruction_is_refused(
    tmp_path:pathlib.Path,
    capsys:pytest.CaptureFixture[str],
) -> None:
    """
    An sta is not an lda, and nothing is written.
    """
    assert ("expects lda" in refused(tmp_path, capsys, site("wrong", f"""
        address: {STORE:#x}
        state: {{m: 0}}
        expect: lda
        change: no_op
    """)))

def test_site_entered_in_its_middle_is_refused(
    tmp_path:pathlib.Path,
    capsys:pytest.CaptureFixture[str],
) -> None:
    """
    An inner_entry at the sep that a hook would take.
    """
    found:str = refused(
        tmp_path,
        capsys,
        site("hooked", f"""
            address: 0x808006
            state: {{m: 0, x: 0}}
            expect: [jsr, sep]
            goes_to: {project_test.DOUBLED:#x}
            change: hook
            to: {SPARE:#x}
        """),
        said=project_test.SAID + "    - {address: 0x808009, kind: inner_entry}\n",
    )

    assert ("entered in the middle" in found)

def test_site_applied_again_is_unchanged(tmp_path:pathlib.Path) -> None:
    """
    Applying the same project to its own output changes nothing more.
    """
    patch:str = site("quiet store", f"""
        address: {STORE:#x}
        state: {{m: 0}}
        expect: sta
        change: no_op
    """)
    project, game = project_test.written(
        tmp_path,
        patch,
        bodies=project_test.QUIET,
    )
    out:pathlib.Path = tmp_path / "out"

    assert (cli_test.run("apply", project, "-g", game, "-o", out) == 0)
    assert (cli_test.run("apply", project, "-o", out) == 0)
