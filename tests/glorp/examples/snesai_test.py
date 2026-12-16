"""
Tests of snesai's code written in glorp (examples/snesai), each against
asar's build of snesai's own source, stored beside this file.

The references were made once with asar from snesai 477e12d, its generated
includes written by snesai's nes_sound.py and gb_sound.py. glorp never
calls asar.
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

def sound_ram(folder:pathlib.Path, length:int) -> bytes:
    """
    Build a project of made sound RAM, and read its start.

    Args:
        folder: the project's folder
        length: how many bytes to read from 0

    Returns:
        those bytes of the image, with what no run wrote as 0
    """
    analysis:Any = glorp.analysis.Analysis(folder / "project.yaml", [])
    image:bytearray = bytearray(length)

    assert (analysis.project.warnings == [])

    for run in analysis.build()["ram"]:
        end:int = min(run.offset + len(run.data), length)

        if (run.offset < length):
            image[run.offset:end] = run.data[:end - run.offset]

    ret:bytes = bytes(image)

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

    assert (sound_ram(tmp_path, len(expected)) == expected)

def test_the_game_boy_sound_driver_is_asars() -> None:
    """
    Checks that the Game Boy sound driver, its tables and its samples build
    to asar's bytes.
    """
    expected:bytes = (REFERENCES / "gb_sound.bin").read_bytes()

    assert (sound_ram(EXAMPLES / "gb_sound", len(expected)) == expected)
