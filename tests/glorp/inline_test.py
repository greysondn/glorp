"""
Tests of choices made when building: @env_if keeps or drops a function, and
@inline lays one out where it is called.
"""

import pathlib
from typing import Any

import pytest

from .. import context
from . import made_up
from .isa import spc700_test
from .modules_test import (
    project_over,
    read,
)

glorp = context.glorp
Address = glorp.address.Address

# Nothing else brings it in: it is for programs, not the command.
import glorp.analysis  # noqa: E402


def expanded(
    sources:dict[str, str],
    settings:dict[str, int]|None=None,
) -> tuple[dict[str, Any], set[str]]:
    """
    Read SPC700 modules, write their names in full, make their choices and
    fold their constants.

    Args:
        sources: each module's text, by its full name
        settings: the build's settings, or None for none

    Returns:
        each module, and the settings a condition read
    """
    trees:dict[str, Any] = read(sources)

    glorp.modules.resolve(trees, set(), ("env",))
    read_settings, _ = glorp.inline.expand(trees, settings or {})
    glorp.constants.fold(trees)

    return (trees, read_settings)

def built(text:str, settings:dict[str, int]|None=None) -> bytes:
    """
    Expand one SPC700 module and lay its first kept function out.

    Args:
        text: the module's text
        settings: the build's settings, or None for none

    Returns:
        the function's bytes
    """
    tree:Any = expanded({"main": text}, settings)[0]["main"]
    layout:Any = glorp.layout.Layout(
        [spc700_test.make_isa()],
        spc700_test.SYMBOLS,
    )

    layout.add(tree.body[0], Address("apu", None, spc700_test.START))
    ret:bytes = layout.build()[0]["code"]

    return ret

ENTER:str = (
    "@inline\n"
    "def enter():\n"
    "    asm.push(reg.a)\n"
    "    asm.push(reg.x)\n"
    "\n"
)
"""
An inline function of no parameters, as a macro of push and pull is.
"""

def test_an_inline_function_is_laid_out_where_it_is_called() -> None:
    """
    Checks that each call to an inline function is its body, and that the
    inline function itself is no function of the module.
    """
    trees:dict[str, Any] = expanded({"main": (
        ENTER +
        "def f():\n"
        "    enter()\n"
        "    asm.nop()\n"
        "    enter()\n"
    )})[0]

    assert ([function.name for function in trees["main"].body] == ["f"])
    assert (built(
        ENTER + "def f():\n    enter()\n    asm.nop()\n    enter()\n"
    ) == bytes.fromhex("2d4d" + "00" + "2d4d"))

def test_arguments_are_given_to_parameters() -> None:
    """
    Checks that a parameter is its argument wherever it is written, with
    an addend added, and that a constant argument is worked out after.
    """
    assert (built(
        "@constant()\nBASE = 0x10\n"
        "@inline\n"
        "def voice(v, srcn):\n"
        "    data(\"uint\", 2, v + 0, 0)\n"
        "    data(\"uint\", 2, v + 4, srcn)\n"
        "def f():\n"
        "    voice(BASE, 2)\n"
        "    voice(0x20, 4)\n"
        "    voice(port, BASE + 1)\n"
    ) == bytes.fromhex(
        "1000" + "1402" + "2000" + "2404" + "f400" + "f811"
    ))

def test_each_expansion_has_its_own_labels() -> None:
    """
    Checks that a label in an inline function is its own in each call, so
    that two calls in one function do not define it twice.
    """
    code:bytes = built(
        "@inline\n"
        "def wait():\n"
        "    label again\n"
        "    asm.mov(reg.a, direct(port))\n"
        "    asm.bne(relative(again))\n"
        "def f():\n"
        "    wait()\n"
        "    wait()\n"
    )

    assert (code == bytes.fromhex("e4f4" + "d0fc" + "e4f4" + "d0fc"))

def test_inline_functions_call_each_other() -> None:
    """
    Checks that an inline function may call another.
    """
    assert (built(
        ENTER +
        "@inline\n"
        "def both():\n"
        "    enter()\n"
        "    enter()\n"
        "def f():\n"
        "    both()\n"
    ) == bytes.fromhex("2d4d2d4d"))

@pytest.mark.parametrize("text, message", [
    ("@inline\ndef a():\n    a()\ndef f():\n    a()\n", "calls itself"),
    ("@inline\ndef a():\n    b()\n@inline\ndef b():\n    a()\n"
     "def f():\n    a()\n", "a -> main.b -> main.a"),
    (ENTER + "def f():\n    enter(1)\n", "takes 0 arguments, and is given 1"),
    ("@inline\ndef a(v):\n    asm.mov(reg.a, imm8(low(v)))\n"
     "def f():\n    a(1)\n", "given what is no name"),
])
def test_inline_functions_called_wrongly_are_refused(
    text:str,
    message:str,
) -> None:
    """
    Checks that an inline function that calls itself, or is given the
    wrong arguments, is refused.
    """
    with pytest.raises(ValueError, match=message):
        expanded({"main": text})

DEBUG:str = (
    "@inline\n"
    "@env_if(env.debug != 0)\n"
    "def dump():\n"
    "    asm.nop()\n"
    "\n"
    "@env_if(env.debug != 0 and not env.standalone)\n"
    "def only_in_debug():\n"
    "    asm.nop()\n"
    "\n"
    "def f():\n"
    "    asm.inc(reg.a)\n"
    "    dump()\n"
)
"""
An inline function, and a function, each kept only in debug.
"""

def test_env_if_keeps_and_drops() -> None:
    """
    Checks that a function is kept when its condition holds, that a call to
    an inline one that is dropped comes to nothing, and that the settings
    read are said.
    """
    on, read_on = expanded(
        {"main": DEBUG},
        {"debug": 1, "standalone": 0},
    )
    off, read_off = expanded(
        {"main": DEBUG},
        {"debug": 0, "standalone": 0},
    )

    assert ([function.name for function in on["main"].body] == [
        "only_in_debug", "f",
    ])
    assert (len(on["main"].body[1].body) == 2)
    assert ([function.name for function in off["main"].body] == ["f"])
    assert (len(off["main"].body[0].body) == 1)
    assert (read_on == {"debug", "standalone"})
    assert (read_off == {"debug"})

@pytest.mark.parametrize("text, message", [
    ("@env_if(env.missing)\ndef a():\n    pass\n", "no setting missing"),
    ("@env_if(debug)\ndef a():\n    pass\n", "names settings, as env.debug"),
    ("@env_if(env.debug)\ndef a():\n    asm.nop()\ndef f():\n    a()\n",
     "only a call to an inline function"),
])
def test_bad_env_if_is_refused(text:str, message:str) -> None:
    """
    Checks that a condition naming no setting, or what is not a setting, is
    refused, as is a call to a dropped function that is not inline.
    """
    with pytest.raises(ValueError, match=message):
        expanded({"main": text}, {"debug": 0})

def test_a_build_cannot_change_a_setting_env_if_read(
    tmp_path:pathlib.Path,
) -> None:
    """
    Checks that a build given another value for a setting an env_if read is
    refused, as the choice was made when the project was read, and that one
    given the same value is not.
    """
    project:pathlib.Path = project_over(
        tmp_path,
        {"better.glorp": (
            "@env_if(env.debug != 0)\n"
            "def only_in_debug():\n"
            "    asm.jr(reg.ra)\n"
            "    asm.sll(reg.zero, reg.zero, 0)\n" +
            made_up.BODIES
        )},
        "settings: {debug: 0}\nbodies:\n    - file: better.glorp\n",
        "    - {name: it, what: 'main::first', to: 'better::better'}\n",
    )
    data:bytes = (tmp_path / "GAME.EXE").read_bytes()
    analysis:Any = glorp.analysis.Analysis(project, [data])

    assert ("better::only_in_debug" not in analysis.project.bodies)
    assert (len(analysis.build({"debug": 0})) > 0)

    with pytest.raises(ValueError, match="read by an env_if"):
        analysis.build({"debug": 1})

def test_unused_imports_and_inline_functions_are_warned_of() -> None:
    """
    Checks that, from "all", an import nothing uses and an inline function
    nothing calls are warned of, and from "extra" a dropped function.
    """
    trees:dict[str, Any] = read({
        "lib": ENTER + "def other():\n    asm.nop()\n",
        "main": (
            "import lib\n"
            "from lib import other\n"
            "from lib import enter\n"
            "@env_if(env.debug)\n"
            "def dropped():\n"
            "    asm.nop()\n"
            "def f():\n"
            "    enter()\n"
        ),
    })
    found:list[Any] = glorp.modules.resolve(trees, set(), ("env",))
    _, dropped = glorp.inline.expand(trees, {"debug": 0})
    texts:list[tuple[str, Any]] = [
        (warning.text, warning.level) for warning in [*found, *dropped]
    ]
    level:Any = glorp.diagnostic.Level

    assert (texts == [
        ("main: lib is imported, and nothing uses it", level.ALL),
        ("main: other is imported, and nothing uses it", level.ALL),
        ("main.dropped is dropped, as its env_if does not hold",
         level.EXTRA),
    ])
