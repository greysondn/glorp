"""
Tests of scalar locals that are no integers: Bool, Char and fixed point. They
run in a made-up game of each processor, on the tests' own traces.
"""

import pathlib
from typing import Any

import pytest

from ... import context
from .. import cli_test
from ..snes import project_test
from . import project_test as mips_project_test

glorp = context.glorp


def seen_after(folder:pathlib.Path, body:str) -> int:
    """
    Run a body over the game's first function.

    Args:
        folder: where to work
        body: the lines of the body

    Returns:
        what it leaves in the game's variable
    """
    image:bytes = project_test.applied(
        folder,
        project_test.CALLING_PATCH,
        bodies=(
            "from main import seen\n\ndef rewritten():\n" +
            "".join(f"    {line}\n" for line in body.splitlines())
        ),
    )

    ret:int = project_test.outcome(image)[0]

    return ret

@pytest.mark.parametrize(
    "body, expected",
    (
        ("done:Bool = False\nif (done == False):\n    done = True\n" +
         "seen = U16(done)", 1),
        ("done:Bool = 1\nif (done == True):\n    seen = 7", 7),
        ("letter:Char = \"A\"\nseen = U16(letter)", 0x41),
        ("letter:Char = \"a\"\nletter = \"z\"\n" +
         "if (letter == \"z\"):\n    seen = 2",
         2),
        ("letter:Char = \"b\"\nif (letter > \"a\"):\n    seen = 3", 3),
        ("speed:U16F8 = 1.5\nseen = U16(speed)", 0x180),
        ("speed:U16F8 = 3\nseen = U16(speed)", 0x300),
        ("speed:U16F8 = 1.5\nspeed = speed + 0.25\nseen = U16(speed)", 0x1C0),
        ("speed:U16F8 = 5\nspeed = speed - 1\nseen = U16(speed)", 0x400),
        ("speed:U16F8 = 5.5\nspeed = speed % 2\nseen = U16(speed)", 0x180),
        ("speed:U16F8 = 2.5\nif (speed > 2):\n    seen = 4", 4),
        ("speed:S16F8 = -1.5\nseen = U16(speed)", 0xFE80),
        ("speed:S16F8 = 1.0\nspeed = speed + -0.5\nseen = U16(speed)", 0x80),
        ("speed:U16F8 = 1.5\nspeed = multiply(speed, 3)\nseen = U16(speed)",
         0x480),
        ("speed:U16F8 = 4.5\nspeed = divide(speed, 3)\nseen = U16(speed)",
         0x180),
    ),
)
def test_local_holds(
    tmp_path:pathlib.Path,
    body:str,
    expected:int,
) -> None:
    """
    Checks what a body with such a local leaves.
    """
    assert seen_after(tmp_path, body) == expected

@pytest.mark.parametrize(
    "body, message",
    (
        ("done:Bool = 2", "2 is no Bool"),
        ("letter:Char = 65", "which is no Char"),
        ("letter:Char = \"ab\"", "one ASCII character"),
        ("done:Bool = \"a\"", "which is no Bool"),
        ("speed:U16F8 = 0.001", "has no value"),
        ("speed:U16F8 = -1", "has no value"),
        ("speed:U16F8 = 1\nfine:U16F4 = speed", "U16F8 where U16F4 is wanted"),
        ("speed:U16F8 = 1\nif (speed == \"a\"):\n    seen = 1",
         "which is no U16F8"),
        ("speed:U16F8 = 1\nspeed = multiply(speed, speed)",
         "does not know about fixed point"),
        ("speed:U16F8 = 1\nspeed = divide(speed, speed)",
         "does not know about fixed point"),
        ("speed:U16F8 = 1\nspeed:U16 = 2", "cannot be U16 as well"),
        ("count:U16 = 1.5", "meets a fixed point local"),
        ("count:U16 = 1\nif (count == \"a\"):\n    seen = 1",
         "meets a Char local"),
        ("count:U16 = 1\nif (count == 1.5):\n    seen = 1",
         "meets a fixed point local"),
        ("seen = 1.5", "meets a fixed point local"),
    ),
)
def test_refused(
    tmp_path:pathlib.Path,
    capsys:pytest.CaptureFixture[str],
    body:str,
    message:str,
) -> None:
    """
    Checks what is refused, and what is said of it.
    """
    project, game = project_test.written(
        tmp_path,
        project_test.CALLING_PATCH,
        bodies=(
            "from main import seen\n\ndef rewritten():\n" +
            "".join(f"    {line}\n" for line in body.splitlines())
        ),
    )

    assert cli_test.run(
        "apply", project, "--game", game, "--out", tmp_path / "out",
    ) != 0

    captured:pytest.CaptureResult[str] = capsys.readouterr()

    assert message in (captured.out + captured.err)

def test_on_mips(tmp_path:pathlib.Path) -> None:
    """
    Checks that the same locals hold the same on the other processor.
    """
    body:str = """
def held() -> U32:
    speed:U16F8 = 1.5
    speed = speed + 1

    if speed == 2.5:
        return U32(speed)

    return 0
"""
    game:bytes = mips_project_test.patched_game(
        tmp_path / "it", body, "second", "held",
    )

    assert mips_project_test.outcome(game, 0x10)[0] == 0x280

def test_printer_writes_them_back() -> None:
    """
    Checks that a number with a fraction and text compared with are written as
    they were read.
    """
    text:str = """def held():
    speed:U16F8 = 1.5
    speed = speed + 0.25
    letter:Char = "a"

    if letter == "b":
        speed = 2.0
"""
    tree:Any = glorp.lexparse.Parser().parse(
        glorp.lexparse.Lexer().tokenize(text),
    )
    written:str = glorp.lexparse.Printer().print_tree(tree)

    for line in text.splitlines():
        assert line.strip() in written
