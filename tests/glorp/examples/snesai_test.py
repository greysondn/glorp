"""
Tests of snesai's code written in glorp (examples/snesai), each against
asar's build of snesai's own source, stored beside this file.

The references were made once with asar from snesai 477e12d, its generated
includes written by snesai's nes_sound.py, gb_sound.py and rom_build.py.
glorp never calls asar.
"""

import pathlib
import shutil
from typing import Any

import pytest

from ... import context

glorp = context.glorp

# Nothing else brings it in: it is for programs, not the command.
import glorp.analysis  # noqa: E402

EXAMPLES:pathlib.Path = (
    pathlib.Path(__file__).resolve().parents[3] / "examples" / "snesai"
)
"""
Where the examples are.
"""

REFERENCES:pathlib.Path = pathlib.Path(__file__).resolve().parent / "snesai"
"""
Where asar's builds are.
"""

def made_image(project:pathlib.Path, image:str, length:int) -> bytes:
    """
    Build a project of one made image, and read its start.

    Args:
        project: the project's file
        image: the image's name
        length: how many bytes to read from its start

    Returns:
        those bytes of the image, with what no run wrote as 0
    """
    analysis:Any = glorp.analysis.Analysis(project, [])
    built:bytearray = bytearray(length)

    assert (analysis.project.warnings == [])

    for run in analysis.build()[image]:
        end:int = min(run.offset + len(run.data), length)

        if (run.offset < length):
            built[run.offset:end] = run.data[:end - run.offset]

    ret:bytes = bytes(built)

    return ret

@pytest.mark.parametrize(("debug", "reference"), [
    (0, "nes_sound.bin"),
    (1, "nes_sound_debug.bin"),
])
def test_the_nes_sound_driver_is_asars(
    tmp_path:pathlib.Path,
    debug:int,
    reference:str,
) -> None:
    """
    Checks that the NES sound driver, its tables and its samples build to
    asar's bytes, with the debug copy and without.

    Args:
        tmp_path: where the project is copied
        debug: the project's setting
        reference: asar's build with that setting
    """
    shutil.copytree(EXAMPLES / "nes_sound", tmp_path, dirs_exist_ok=True)
    project:pathlib.Path = tmp_path / "project.yaml"
    text:str = project.read_text(encoding="utf-8")
    project.write_text(
        text.replace("    debug: 0", f"    debug: {debug}"),
        encoding="utf-8",
    )
    expected:bytes = (REFERENCES / reference).read_bytes()

    assert (made_image(project, "ram", len(expected)) == expected)

def test_the_game_boy_sound_driver_is_asars() -> None:
    """
    Checks that the Game Boy sound driver, its tables and its samples build
    to asar's bytes.
    """
    expected:bytes = (REFERENCES / "gb_sound.bin").read_bytes()

    assert (made_image(
        EXAMPLES / "gb_sound" / "project.yaml",
        "ram",
        len(expected),
    ) == expected)

@pytest.mark.parametrize(("project", "reference"), [
    ("project.yaml", "bootstrap.bin"),
    ("standalone.yaml", "bootstrap_standalone.bin"),
])
def test_the_bootstrap_is_asars(project:str, reference:str) -> None:
    """
    Checks that the bootstrap's bank, its header and vectors included,
    builds to asar's bytes, with standalone and without.

    Args:
        project: the map of that build
        reference: asar's build
    """
    expected:bytes = (REFERENCES / reference).read_bytes()

    assert (made_image(
        EXAMPLES / "bootstrap" / project,
        "rom",
        len(expected),
    ) == expected)

def test_the_command_writes_the_bootstrap(tmp_path:pathlib.Path) -> None:
    """
    Checks that the command builds the bootstrap from no file of the user's
    into a folder, as asar does, and carries on from its receipt.

    Args:
        tmp_path: the output
    """
    expected:bytes = (REFERENCES / "bootstrap.bin").read_bytes()
    project:pathlib.Path = EXAMPLES / "bootstrap" / "project.yaml"
    folder:pathlib.Path = tmp_path / "out"

    glorp.cli.main(["apply", str(project), "--output", str(folder)])
    written:bytes = (folder / "rom.sfc").read_bytes()

    assert (written[:len(expected)] == expected)
    assert ((folder / glorp.output.RECEIPT).is_file())

    # Again into the same folder: the made image is made again to check it.
    glorp.cli.main(["apply", str(project), "--output", str(folder)])

    assert ((folder / "rom.sfc").read_bytes() == written)

STATE_START:int = 0x10000
"""
Where a state's blob starts in the image its project makes: $C10000.
"""

@pytest.mark.parametrize("state", ["credits", "title", "menu", "options"])
def test_a_state_is_what_snesai_ships(state:str) -> None:
    """
    Checks that a state of snesai's, written in glorp, builds to the blob
    snesai ships. These references were built by glorp in snesai (they were
    checked against asar's build there, before asar went), not by asar here.

    Args:
        state: the state's name
    """
    expected:bytes = (REFERENCES / f"state_{state}.bin").read_bytes()
    built:bytes = made_image(
        EXAMPLES / "states" / f"{state}.yaml",
        "rom",
        STATE_START + len(expected),
    )[STATE_START:]

    assert (built == expected)
