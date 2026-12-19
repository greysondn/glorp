"""
Tests of modules: imports bound, and every name written in full.
"""

import pathlib
from typing import Any

import pytest

from .. import context
from . import (
    cli_test,
    made_up,
)

glorp = context.glorp


def read(sources:dict[str, str]) -> dict[str, Any]:
    """
    Read modules from their text.

    Args:
        sources: each module's text, by its full name

    Returns:
        each one read
    """
    ret:dict[str, Any] = {}

    for module, text in sources.items():
        ret[module] = glorp.lexparse.Parser().parse(
            glorp.lexparse.Lexer().tokenize(text),
            namespace=module,
            main_isa="spc700",
        )

    return ret

def names_in(tree:Any) -> list[str]:
    """
    List the references in a module's first function, in order.

    Args:
        tree: the module

    Returns:
        their names
    """
    ret:list[str] = []

    for statement in tree.body[0].body:
        for operand in getattr(statement, "operands", []):
            for value in getattr(operand, "values", []):
                ret.append(value.name)

    return ret

TABLES:str = "def pitch():\n    pass\n"
"""
A module of a table, for others to import.
"""

def test_each_kind_of_import_is_written_in_full() -> None:
    """
    A name of the module, of an imported module, of a renamed one, of a
    name taken from one, and from a namespace of the map, are written in
    full; a label and a name nothing binds are left.
    """
    trees:dict[str, Any] = read({
        "nes.tables": TABLES,
        "nes.driver": (
            "import nes.tables\n"
            "import nes.tables as t\n"
            "from .tables import pitch as p\n"
            "from main import first\n"
            "def entry():\n"
            "    asm.call(absolute(entry))\n"
            "    asm.call(absolute(nes.tables.pitch))\n"
            "    asm.call(absolute(t.pitch))\n"
            "    asm.call(absolute(p))\n"
            "    asm.call(absolute(first))\n"
            "    asm.call(absolute(game_wide))\n"
            "    asm.bra(relative(here))\n"
            "    label here\n"
        ),
    })

    glorp.modules.resolve(trees, ["main"])

    assert names_in(trees["nes.driver"]) == [
        "nes.driver.entry",
        "nes.tables.pitch",
        "nes.tables.pitch",
        "nes.tables.pitch",
        "main.first",
        "game_wide",
        "here",
    ]

def test_relative_imports_count_from_the_folder() -> None:
    """
    One dot is the module's folder, two the one above.
    """
    trees:dict[str, Any] = read({
        "shared.voices": "def voice():\n    pass\n",
        "nes.sound.driver": (
            "from ...shared import voices\n"
            "def entry():\n"
            "    asm.call(absolute(voices.voice))\n"
        ),
    })

    glorp.modules.resolve(trees, [])

    assert names_in(trees["nes.sound.driver"]) == ["shared.voices.voice"]
    assert glorp.modules.wanted(
        "nes.sound.driver",
        trees["nes.sound.driver"],
    ) == ["shared", "shared.voices"]

@pytest.mark.parametrize("sources, message", [
    ({"a": "def f():\n    asm.call(absolute(b.g))\n",
      "b": "def g():\n    pass\n"}, "b, which is not imported"),
    ({"a": "import c\ndef f():\n    pass\n"}, "no module c"),
    ({"a": "from b import h\ndef f():\n    pass\n",
      "b": "def g():\n    pass\n"}, "b has no h"),
    ({"a": "from .. import b\ndef f():\n    pass\n"}, "above its source root"),
    ({"main": "def f():\n    pass\n"}, "a module and a namespace"),
    ({"a": "from b import g as f\ndef f():\n    pass\n",
      "b": "def g():\n    pass\n"}, "a.f and b.g"),
])
def test_what_does_not_resolve_is_refused(
    sources:dict[str, str],
    message:str,
) -> None:
    """
    Reaching across without an import, importing what is not there, going
    above the root, and two meanings of one name are refused.

    Args:
        sources: the modules
        message: some of what is said
    """
    with pytest.raises(ValueError, match=message):
        glorp.modules.resolve(read(sources), ["main"])

def test_locals_and_parameters_are_their_own() -> None:
    """
    A parameter or local that shares a function's name in the module is the
    function's own, and is not written as the module's.
    """
    trees:dict[str, Any] = read({
        "a": (
            "def count(total:UInt8) -> UInt8:\n"
            "    count:UInt8 = total\n"
            "    return count\n"
            "def total() -> UInt8:\n"
            "    return 0\n"
        ),
    })

    glorp.modules.resolve(trees, [])

    statements:list[Any] = trees["a"].body[0].body

    assert statements[0].target.name == "count"
    assert statements[0].value.name == "total"
    assert statements[1].value.name == "count"

def project_over(
    folder:pathlib.Path,
    sources:dict[str, str],
    head:str,
    patches:str,
) -> pathlib.Path:
    """
    Write the made-up game, files of bodies and a project over them.

    Args:
        folder: where
        sources: each file's text, by its path from the folder
        head: what the project says before its patches
        patches: the patches, indented under patches

    Returns:
        the project
    """
    made_up.written(folder)

    for name, text in sources.items():
        path:pathlib.Path = folder / name

        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    ret:pathlib.Path = folder / "patch.yaml"
    ret.write_text(
        f"include: [game.yaml]\n{head}patches:\n{patches}",
        encoding="utf-8",
    )

    return ret

def test_a_module_brings_what_it_imports(tmp_path:pathlib.Path) -> None:
    """
    A body in a module that only a relative import reaches is found, under
    the source root the project names.
    """
    project:pathlib.Path = project_over(
        tmp_path,
        {
            "src/patches/start.glorp": "from . import shared\n",
            "src/patches/shared.glorp": made_up.BODIES,
        },
        "sources: [src]\nbodies:\n    - file: src/patches/start.glorp\n",
        "    - {name: it, what: 'main::first', " +
        "to: 'patches::shared::better'}\n",
    )
    out:pathlib.Path = tmp_path / "out"

    assert cli_test.run(
        "apply", project, "-g", tmp_path / "GAME.EXE", "-o", out,
    ) == 0
    assert (out / "GAME.EXE").exists()

@pytest.mark.parametrize("sources, head, message", [
    ({"better.glorp": made_up.BODIES},
     "bodies:\n    - {file: better.glorp, namespace: main}\n",
     "says no namespace"),
    ({"elsewhere/better.glorp": made_up.BODIES},
     "sources: [src]\nbodies:\n    - file: elsewhere/better.glorp\n",
     "under no source root"),
    ({"a/start.glorp": "import shared\n", "a/shared.glorp": "",
      "b/shared.glorp": ""},
     "sources: [a, b]\nbodies:\n    - file: a/start.glorp\n",
     "in two source roots"),
    ({"start.glorp": "import missing\n"},
     "bodies:\n    - file: start.glorp\n",
     "no module missing"),
])
def test_modules_that_cannot_be_found_are_refused(
    tmp_path:pathlib.Path,
    sources:dict[str, str],
    head:str,
    message:str,
) -> None:
    """
    A file that says its namespace, one under no root, a module two roots
    have and an import of nothing are refused.

    Args:
        tmp_path: a folder
        sources: the files of bodies
        head: what the project says of them
        message: some of what is said
    """
    project:pathlib.Path = project_over(tmp_path, sources, head, "    []\n")
    data:bytes = (tmp_path / "GAME.EXE").read_bytes()

    with pytest.raises(ValueError, match=message):
        glorp.project.Project(
            glorp.loader.Loader(project),
            glorp.psx.platform.Platform(),
            "usa",
            {glorp.image.checksum(data): data},
        )

def test_a_field_of_an_instance_with_no_namespace_is_left_as_it_is() -> None:
    """
    Checks that `pulse1.duty`, where `pulse1` is a map variable that is an
    instance of a struct, is not taken for a module's name, and that it is
    refused when the map says nothing of it.
    """
    source:str = (
        "def f():\n"
        "    asm.mov(absolute(pulse1.duty), reg.a)\n"
    )
    trees:dict[str, Any] = read({"m": source})

    glorp.modules.resolve(trees, set(), (), {"pulse1"})

    assert names_in(trees["m"]) == ["pulse1.duty"]

    with pytest.raises(ValueError, match="not imported"):
        glorp.modules.resolve(read({"m": source}), set())

def test_a_label_that_hides_another_name_is_warned_of() -> None:
    """
    Checks that a label named as a function, a constant, an import, a
    parameter or a local of its function is a warning, and one that hides
    nothing is not.
    """
    trees:dict[str, Any] = read({
        "m": (
            "from other import thing\n"
            "@constant()\nLIMIT = 4\n"
            "def other_fn():\n"
            "    pass\n"
            "def f(arg):\n"
            "    local:UInt8 = 1\n"
            "    label LIMIT\n"
            "    label other_fn\n"
            "    label thing\n"
            "    label arg\n"
            "    label local\n"
            "    label free\n"
        ),
        "other": "def thing():\n    pass\n",
    })

    found:list[str] = [
        diagnostic.text
        for diagnostic in glorp.modules.resolve(trees, set())
        if ("hides" in diagnostic.text)
    ]

    assert len(found) == 5
    assert all(("free" not in text) for text in found)

def test_a_label_wins_over_a_name_in_its_function() -> None:
    """
    Checks that a bare name is the function's label where it declares one,
    before or after the use, and a global name elsewhere.
    """
    trees:dict[str, Any] = read({
        "m": (
            "def target():\n"
            "    pass\n"
            "def f():\n"
            "    asm.bra(relative(early))\n"
            "    label early\n"
            "    asm.bra(relative(target))\n"
            "def g():\n"
            "    asm.bra(relative(target))\n"
        ),
    })
    first:Any = trees["m"].body[1].body[0].operands[0].values[0]
    third:Any = trees["m"].body[2].body[0].operands[0].values[0]

    assert isinstance(first, glorp.lexparse.ast.ASTLabelReference)
    assert not isinstance(third, glorp.lexparse.ast.ASTLabelReference)

def test_a_quoted_label_is_refused() -> None:
    """
    Checks that the old way, a string, is refused and says what to write.
    """
    with pytest.raises(ValueError, match="with no quotes"):
        read({"m": "def f():\n    label here\n    asm.bra(relative(\"here\"))\n"})


def test_a_label_that_hides_a_name_of_the_map_is_warned_of() -> None:
    """
    Checks that a label named as a variable the map gives with no namespace
    is a warning, which the map says of by its names.
    """
    trees:dict[str, Any] = read({"m": "def f():\n    label count\n"})
    found:list[Any] = glorp.modules.resolve(
        trees, set(), (), (), {"count"},
    )

    assert [item.text for item in found] == [
        "m: f: the label count hides a name in the map",
    ]
