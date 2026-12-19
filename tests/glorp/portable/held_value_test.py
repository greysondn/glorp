"""
Tests of scalar locals, parameters and results that are no integers: Bool,
Char and fixed point. They
run in a made-up game of each processor, on the tests' own traces.
"""

import pathlib
from typing import Any

import pytest

from ... import context
from .. import cli_test
from ..snes import project_test
from . import array_test, class_test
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
         "seen = UInt16(done)", 1),
        ("done:Bool = 1\nif (done == True):\n    seen = 7", 7),
        ("letter:Char = \"A\"\nseen = UInt16(letter)", 0x41),
        ("letter:Char = \"a\"\nletter = \"z\"\n" +
         "if (letter == \"z\"):\n    seen = 2",
         2),
        ("letter:Char = \"b\"\nif (letter > \"a\"):\n    seen = 3", 3),
        ("speed:UFixed16F8 = 1.5\nseen = UInt16(speed)", 0x180),
        ("speed:UFixed16F8 = 3\nseen = UInt16(speed)", 0x300),
        ("speed:UFixed16F8 = 1.5\nspeed = speed + 0.25\n" +
        "seen = UInt16(speed)", 0x1C0),
        ("speed:UFixed16F8 = 5\nspeed = speed - 1\n" +
        "seen = UInt16(speed)", 0x400),
        ("speed:UFixed16F8 = 5.5\nspeed = speed % 2\n" +
        "seen = UInt16(speed)", 0x180),
        ("speed:UFixed16F8 = 2.5\nif (speed > 2):\n    seen = 4", 4),
        ("speed:Fixed16F8 = -1.5\nseen = UInt16(speed)", 0xFE80),
        ("speed:Fixed16F8 = 1.0\nspeed = speed + -0.5\n" +
        "seen = UInt16(speed)", 0x80),
        ("speed:UFixed16F8 = 1.5\nspeed = multiply(speed, 3)\n" +
        "seen = UInt16(speed)",
         0x480),
        ("speed:UFixed16F8 = 4.5\nspeed = divide(speed, 3)\n" +
        "seen = UInt16(speed)",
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
        ("speed:UFixed16F8 = 0.001", "has no value"),
        ("speed:UFixed16F8 = -1", "has no value"),
        ("speed:UFixed16F8 = 1\nfine:UFixed16F4 = speed", "UFixed16F8 " +
        "where UFixed16F4 is wanted"),
        ("speed:UFixed16F8 = 1\nif (speed == \"a\"):\n    seen = 1",
         "which is no UFixed16F8"),
        ("speed:UFixed16F8 = 1\nspeed = multiply(speed, speed)",
         "does not know about fixed point"),
        ("speed:UFixed16F8 = 1\nspeed = divide(speed, speed)",
         "does not know about fixed point"),
        ("speed:UFixed16F8 = 1\nspeed:UInt16 = 2", "cannot be UInt16 as well"),
        ("count:UInt16 = 1.5", "meets a fixed point type"),
        ("count:UInt16 = 1\nif (count == \"a\"):\n    seen = 1",
         "meets a Char"),
        ("count:UInt16 = 1\nif (count == 1.5):\n    seen = 1",
         "meets a fixed point type"),
        ("seen = 1.5", "meets a fixed point type"),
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

@pytest.fixture(autouse=True)
def with_free_space(monkeypatch:pytest.MonkeyPatch) -> None:
    """
    Give the made-up game room for a body that nothing binds.
    """
    monkeypatch.setattr(project_test, "MAP", project_test.MAP.replace(
        "variables:\n",
        "    regions:\n        rom:\n            free:\n" +
        "                -   {{start: 0x809000, end: 0x809400, " +
        "grade: certain, evidence: e}}\n" +
        "variables:\n",
    ))

def patched_with(folder:pathlib.Path, bodies:str) -> int:
    """
    Run bodies whose `rewritten` goes over the game's first function.

    Args:
        folder: where to work
        bodies: the bodies

    Returns:
        what is left in the game's variable
    """
    image:bytes = project_test.applied(
        folder,
        project_test.CALLING_PATCH,
        bodies="from main import doubled, seen\n\n" + bodies,
    )

    ret:int = project_test.outcome(image)[0]

    return ret

@pytest.mark.parametrize(
    "bodies, expected",
    (
        ("def over(speed:UFixed16F8) -> Bool:\n    if (speed > 2):\n" +
         "        return True\n\n    return False\n\n" +
         "def rewritten():\n    if (over(2.5) == True):\n        seen = 1\n",
         1),
        ("def more(speed:UFixed16F8) -> UFixed16F8:\n    return speed + 1\n" +
        "\n" +
         "def rewritten():\n    seen = UInt16(more(more(1.5)))\n", 0x380),
        ("def half() -> UFixed16F8:\n    return 0.5\n\n" +
         "def rewritten():\n    speed:UFixed16F8 = half() + 2\n" +
         "    seen = UInt16(speed)\n", 0x280),
        ("def code(letter:Char) -> Char:\n    return letter\n\n" +
         "def rewritten():\n    if (code(\"A\") == \"A\"):\n" +
         "        seen = 3\n", 3),
        ("def letter() -> Char:\n    return \"z\"\n\n" +
         "def rewritten():\n    seen = UInt16(letter())\n", 0x7A),
    ),
)
def test_signature_holds(
    tmp_path:pathlib.Path,
    bodies:str,
    expected:int,
) -> None:
    """
    Checks that written arguments and results are made the type's bits.
    """
    assert patched_with(tmp_path, bodies) == expected

@pytest.mark.parametrize(
    "bodies, message",
    (
        ("def f(done:Bool):\n    pass\n\ndef rewritten():\n    f(2)\n",
         "2 is no Bool"),
        ("def f() -> Bool:\n    return 2\n\ndef rewritten():\n    f()\n",
         "2 is no Bool"),
        ("def f(a:UFixed16F8):\n    pass\n\ndef rewritten():\n" +
         "    letter:Char = \"a\"\n    f(letter)\n",
         "Char where UFixed16F8 is wanted"),
        ("def f() -> Char:\n    return \"a\"\n\ndef rewritten():\n" +
         "    speed:UFixed16F8 = f()\n", "Char where UFixed16F8 is wanted"),
        ("@inline\ndef f(a:UFixed16F8):\n    pass\n\ndef rewritten():\n" +
         "    f(1)\n", "@inline, which cannot take or give a UFixed16F8"),
    ),
)
def test_signature_refused(
    tmp_path:pathlib.Path,
    capsys:pytest.CaptureFixture[str],
    bodies:str,
    message:str,
) -> None:
    """
    Checks what is refused of a signature.
    """
    project, game = project_test.written(
        tmp_path,
        project_test.CALLING_PATCH,
        bodies="from main import seen\n\n" + bodies,
    )

    assert cli_test.run(
        "apply", project, "--game", game, "--out", tmp_path / "out",
    ) != 0

    captured:pytest.CaptureResult[str] = capsys.readouterr()

    assert message in (captured.out + captured.err)

def test_call_by_the_replaced_name(tmp_path:pathlib.Path) -> None:
    """
    Checks that a call of the function a body replaces converts what it
    gives, as a call of the body does.
    """
    bodies:str = (
        "from main import doubled, seen\n\n" +
        "def held(value:UFixed16F8) -> UInt16:\n    return UInt16(value)\n\n" +
        "def rewritten():\n    seen = doubled(1.5)\n"
    )
    image:bytes = project_test.applied(
        tmp_path,
        project_test.CALLING_PATCH +
        "    - {name: held, what: 'main::doubled', to: 'better::held'}\n",
        bodies=bodies,
    )

    assert project_test.outcome(image)[0] == 0x180

def test_on_mips(tmp_path:pathlib.Path) -> None:
    """
    Checks that the same locals hold the same on the other processor.
    """
    body:str = """
def held() -> UInt32:
    speed:UFixed16F8 = 1.5
    speed = speed + 1

    if (speed == 2.5):
        return UInt32(speed)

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
    speed:UFixed16F8 = 1.5
    speed = speed + 0.25
    letter:Char = "a"

    if (letter == "b"):
        speed = 2.0
"""
    tree:Any = glorp.lexparse.Parser().parse(
        glorp.lexparse.Lexer().tokenize(text),
    )
    written:str = glorp.lexparse.Printer().print_tree(tree)

    for line in text.splitlines():
        assert line.strip() in written

def test_a_method_takes_and_gives_them(tmp_path:pathlib.Path) -> None:
    """
    Checks that a method's argument and result are made bits, as a function's
    are.
    """
    classes:str = (
        "class Voice:\n    pitch:UInt16\n    volume:UInt8\n" +
        "    table:UInt8[2]\n\n" +
        "    def sped(self, by:UFixed16F8) -> UFixed16F8:\n        return " +
        "by + 1\n\n"
    )
    game:bytes = class_test.built_with_classes(
        tmp_path / "it",
        "def it() -> UInt32:\n    return UInt32(rig.sped(1.5))\n",
        rig="Voice",
        classes=classes,
        types=("better::Voice", "UInt8[6]", 5),
    )

    assert array_test.ran(game, {}).registers[2] == 0x280
