"""
Tests of warning levels: which warnings are given, and which stop a build.
"""

import pathlib

import pytest

from .. import context
from . import (
    cli_test,
    made_up,
)
from .modules_test import project_over

glorp = context.glorp
Diagnostic = glorp.diagnostic.Diagnostic
Level = glorp.diagnostic.Level

WARNINGS:list[Diagnostic] = [
    Diagnostic("always"),
    Diagnostic("bad practice", Level.ALL),
    Diagnostic("anything else", Level.EXTRA),
    Diagnostic("a place from a constant", Level.ALWAYS, Level.ALL),
]
"""
One warning of each level, and one that is an error from "all".
"""

@pytest.mark.parametrize("words, warnings, errors", [
    ([], ["always", "a place from a constant"], []),
    (["all"], ["always", "bad practice"], ["a place from a constant"]),
    (["extra"], ["always", "bad practice", "anything else"],
     ["a place from a constant"]),
    (["extra", "all"], ["always", "bad practice", "anything else"],
     ["a place from a constant"]),
    (["error"], [], ["always", "a place from a constant"]),
    (["all", "error"], [],
     ["always", "bad practice", "a place from a constant"]),
])
def test_levels_sort_warnings(
    words:list[str],
    warnings:list[str],
    errors:list[str],
) -> None:
    """
    Checks that each level gives its own warnings and those below it, that
    "error" makes all it gives errors, and that a warning may be an error
    from a level of its own.
    """
    assert (glorp.diagnostic.Choice(words).sort(WARNINGS) == (
        warnings, errors,
    ))

def test_pedantic_says_it_is_not_built() -> None:
    """
    Checks that pedantic is taken, and says it has nothing to say yet.
    """
    given, _ = glorp.diagnostic.Choice(["pedantic"]).sort([])

    assert (given == ["-W pedantic has no warnings yet: it is not built"])

def test_a_word_that_is_no_level_is_refused() -> None:
    """
    Checks that a word that is no level is refused, naming those there are.
    """
    with pytest.raises(ValueError, match="all, extra, error, pedantic"):
        glorp.diagnostic.Choice(["everything"])

def test_the_command_takes_levels(
    tmp_path:pathlib.Path,
    capsys:pytest.CaptureFixture[str],
) -> None:
    """
    Checks that a constant nothing uses is warned of only with -W all, and
    stops the build with -W all -W error.
    """
    project:pathlib.Path = project_over(
        tmp_path,
        {"better.glorp": "@constant()\nUNUSED = 1\n" + made_up.BODIES},
        "bodies:\n    - file: better.glorp\n",
        "    - {name: it, what: 'main::first', to: 'better::better'}\n",
    )
    game:pathlib.Path = tmp_path / "GAME.EXE"
    unused:str = "better.UNUSED is a constant that nothing uses"

    assert (cli_test.run("apply", project, "-g", game, "--dry-run") == 0)
    assert (unused not in capsys.readouterr().err)
    assert (cli_test.run(
        "apply", project, "-g", game, "--dry-run", "-W", "all",
    ) == 0)
    assert (unused in capsys.readouterr().err)
    assert (cli_test.run(
        "apply", project, "-g", game, "--dry-run", "-W", "all", "-W",
        "error",
    ) != 0)
