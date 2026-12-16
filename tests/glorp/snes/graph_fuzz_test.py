"""
A fuzz of the graph of known code against the tests' own trace.

Each case is a made-up game of four functions that jump and call into each
other, into each other's operands too, some of whose operands are jumps
into main's middle. Main is replaced with quiet, and a byte of code may be
set as well, before or after. When the patches apply, no run from any
function's start may reach main's fill. What is refused is not judged.

GLORP_FUZZ_CASES sets how many cases are made (100 unless it is set).
"""

import os
import pathlib
import random

import pytest

from ... import context
from .. import (
    cli_test,
    w65816_trace,
)
from . import project_test

glorp = context.glorp

CASES:int = int(os.environ.get("GLORP_FUZZ_CASES", "100"))
"""
How many games are made.
"""

FUNCTIONS:tuple[int, ...] = (0x808000, 0x808100, 0x808200, 0x808300)
"""
Where each function starts. Main is the first.
"""

LENGTH:int = 0x100
"""
How long each function is.
"""

INTO_MAIN:bytes = bytes((0x4C, 0x04, 0x80))
"""
A jmp into main's middle, which quiet fills.
"""

RETURN_TO:int = 0x80F004
"""
Where a run's caller is.
"""

MOST_STEPS:int = 2000
"""
How long a run may go before it is taken to loop.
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
    -   {{name: poked, namespace: main, address: {poked:#x}, length: 1}}
functions:
{functions}
annotations:
{said}
"""
"""
The map: four functions, all entered with bytes in A and the indexes.
"""

QUIET_PATCH:str = (
    "    - {name: quiet, what: 'main::f0', to: 'main::quiet'}\n"
)
"""
Quiet over main.
"""


def operand(rng:random.Random) -> bytes:
    """
    Make three bytes of an operand, which may hide a jump.

    Args:
        rng: the source of chance

    Returns:
        the bytes
    """
    ret:bytes = bytes((0xEA, 0xEA, 0xEA))
    roll:int = rng.randrange(4)

    if (roll == 0):
        ret = INTO_MAIN
    elif (roll == 1):
        ret = bytes((0x4C,)) + target(rng).to_bytes(3, "little")[:2]
    else:
        ret = bytes((0xEA, 0x60, 0xEA))

    return ret

def target(rng:random.Random) -> int:
    """
    Choose a place in a function other than main.

    Args:
        rng: the source of chance

    Returns:
        the address
    """
    ret:int = rng.choice(FUNCTIONS[1:]) + rng.randrange(0x40)

    return ret

def function_code(rng:random.Random) -> bytes:
    """
    Make one function's bytes, which end in a return.

    Args:
        rng: the source of chance

    Returns:
        them
    """
    ret:bytearray = bytearray()

    while (len(ret) < 0x30):
        roll:int = rng.randrange(8)

        match roll:
            case 0:
                ret += bytes((0xEA,))
            case 1:
                ret += bytes((0xA9, rng.randrange(256)))
            case 2:
                ret += bytes((0xAF,)) + operand(rng)
            case 3:
                ret += bytes((0x80, rng.randrange(4)))
            case 4:
                ret += bytes((0x4C,)) + (target(rng) & 0xFFFF).to_bytes(2, "little")
            case 5:
                ret += bytes((0x20,)) + (target(rng) & 0xFFFF).to_bytes(2, "little")
            case 6:
                ret += bytes((0x60,))
            case _:
                ret += bytes((0xEA, 0xEA))

    ret += bytes((0x60,))

    return bytes(ret)

def game(rng:random.Random) -> bytes:
    """
    Make a game.

    Args:
        rng: the source of chance

    Returns:
        its image
    """
    image:bytearray = bytearray(b"\xdb" * 0x8000)

    for start in FUNCTIONS:
        code:bytes = function_code(rng)
        offset:int = start - FUNCTIONS[0]
        image[offset:offset + len(code)] = code

    header:int = 0x7FC0
    image[header:header + 0x40] = bytes(0x40)
    image[header:header + 21] = b"MADE UP".ljust(21)
    image[header + 0x15] = 0x20
    image[header + 0x17] = 5
    glorp.snes.header.write_checksum(
        image,
        glorp.snes.header.MapLayout.LOROM,
    )
    ret:bytes = bytes(image)

    return ret

def written(
    folder:pathlib.Path,
    data:bytes,
    poked:int,
    patches:str,
) -> tuple[pathlib.Path, pathlib.Path]:
    """
    Write a game, its map and a project.

    Args:
        folder: where
        data: the game
        poked: where its one variable is
        patches: the patches

    Returns:
        the project and the game
    """
    functions:str = ""
    said:str = ""

    for number, start in enumerate(FUNCTIONS):
        functions += (
            f"    -   {{name: f{number}, namespace: main, " +
            f"address: {start:#x}, length: {LENGTH:#x}, convention: jsr}}\n"
        )
        said += (
            f"    - {{address: {start:#x}, kind: entry_state, " +
            "state: {m: 1, x: 1}}\n"
        )

    game_file:pathlib.Path = folder / "game.sfc"
    game_file.write_bytes(data)
    (folder / "game.yaml").write_text(
        MAP.format(
            sha1=glorp.image.checksum(data),
            poked=poked,
            functions=functions,
            said=said,
        ),
        encoding="utf-8",
    )
    (folder / "better.glorp").write_text(project_test.QUIET, encoding="utf-8")
    ret:pathlib.Path = folder / "patch.yaml"
    ret.write_text(
        "include: [game.yaml]\n" +
        "bodies:\n" +
        "    - file: better.glorp\n" +
        "      namespace: main\n" +
        f"patches:\n{patches}",
        encoding="utf-8",
    )

    return (ret, game_file)

def reaches_fill(image:bytes) -> bool:
    """
    Say whether a run from any function's start reaches main's fill.

    Args:
        image: the game as patched

    Returns:
        True when one does
    """
    ret:bool = False

    for start in FUNCTIONS:
        trace:w65816_trace.Trace = w65816_trace.Trace(start, 0x1FF0)
        trace.poke(FUNCTIONS[0], image)
        trace.set_status(w65816_trace.M | w65816_trace.X)
        trace.push((RETURN_TO - 1) & 0xFFFF, 2)
        steps:int = 0

        # A run ends at its caller, at a stp, or at what it cannot run.
        try:
            while ((trace.pc != RETURN_TO) and (steps < MOST_STEPS)):
                trace.step()
                steps += 1
        except w65816_trace.Stopped:
            # Unused bytes are stp too. Only main's fill counts.
            stopped:int = (trace.pc - 1) & 0xFFFFFF

            if (
                (stopped > FUNCTIONS[0]) and
                (stopped < FUNCTIONS[0] + LENGTH)
            ):
                ret = True
        except (AssertionError, KeyError):
            pass

    return ret

@pytest.mark.parametrize("seed", range(CASES))
def test_nothing_let_through_reaches_the_fill(
    tmp_path:pathlib.Path,
    seed:int,
) -> None:
    """
    What applies never lets a run reach what quiet filled.

    Args:
        tmp_path: a folder
        seed: which game
    """
    rng:random.Random = random.Random(seed)
    data:bytes = game(rng)
    poked:int = target(rng)
    patches:str = QUIET_PATCH
    roll:int = rng.randrange(3)
    poke:str = (
        "    - {name: poke, what: 'main::poked', " +
        f"to: {rng.choice((0xEA, 0xE2, 0x4C, 0x60, 0xA9)):#x}}}\n"
    )

    if (roll == 1):
        patches = poke + QUIET_PATCH
    elif (roll == 2):
        patches = QUIET_PATCH + poke
    else:
        patches = QUIET_PATCH

    project, game_file = written(tmp_path, data, poked, patches)
    out:pathlib.Path = tmp_path / "out"

    if (cli_test.run("apply", project, "-g", game_file, "-o", out) == 0):
        assert (not reaches_fill((out / "game.sfc").read_bytes()))
