"""
Tests of annotated classes: what a project's files say of a game's classes,
and the calls made from it.
"""

import pathlib

import pytest

from glorp import (
    annotated,
    documented,
    lexparse,
)
from glorp.address import AddressRange
from glorp.analysis import Analysis
from glorp.decoder import Decoder

NOTES:str = '''
meta:
    namespace: myGame
classes:
    -   name: Enemy
        doc: An enemy ingame.
        fields:
            -   {name: hp, type: UInt8, doc: current hit points}
            -   {name: x, type: UInt8}
            -   {name: padding_1, type: Pad(13)}
        methods:
            -   name: take_damage
                address: 0x80FF00
                bank: rom
                length: 0x20
                convention: jsr
                args:
                    -   {name: self, type: 'Pointer[Enemy]', in: x}
                    -   {name: amount, type: UInt8, in: a}
                doc: Lower hit points.
    -   name: Boss
        extends: [Enemy]
        fields:
            -   {name: phase, type: UInt8, pack_into: padding_1}
variables:
    -   {name: potato, address: 0x7E1000, type: UInt8}
    -   {name: ohno, address: 0x7E1100, type: 'myGame.Enemy[8]'}
    -   {name: boss, address: 0x7E1200, type: Boss}
functions:
    -   name: add
        address: 0x80FF40
        bank: rom
        length: 0x10
        convention: jsr
        args:
            -   {name: a, type: UInt8, in: x}
            -   {name: b, type: UInt8, in: a}
        returns: {type: UInt8, in: y}
'''

PROJECT:str = '''
include: [glorp:snes/map.yaml, notes.yaml]
meta:
    game: made up
    platform: snes
    versions:
        built: {files: {}}
    images:
        -   name: rom
            made: {size: 0x20000, fill: 0, layout: LoROM}
    regions:
        rom:
            free:
                -   {start: 0x808000, end: 0x80FF00, bank: rom,
                     grade: certain, evidence: made}
        wram:
            free:
                -   {start: 0x7E2000, end: 0x7E8000, ram: true,
                     grade: certain, evidence: made}
annotations:
    -   {address: 0x80FF00, bank: rom, kind: entry_state,
         state: {m: 1, x: 0}}
    -   {address: 0x80FF40, bank: rom, kind: entry_state,
         state: {m: 1, x: 1}}
bodies:
    -   file: program.glorp
'''

PROGRAM:str = '''
import myGame
from snes.entry import SnesEntry

class Main(SnesEntry):
    @static
    def emulation_reset():
        hurt()

        label stop
        goto stop

def hurt():
    myGame.boss.hp = 3
    myGame.boss.phase = 1
    myGame.ohno[2].x = myGame.potato
    myGame.boss.take_damage(1)
    myGame.ohno[2].take_damage(2)
    myGame.potato = myGame.add(4, 5)
'''

def built(folder:pathlib.Path, notes:str=NOTES) -> Analysis:
    """
    Build the project with the notes given.
    """
    (folder / "notes.yaml").write_text(notes, encoding="utf-8")
    (folder / "project.yaml").write_text(PROJECT, encoding="utf-8")
    (folder / "program.glorp").write_text(PROGRAM, encoding="utf-8")
    ret:Analysis = Analysis(folder / "project.yaml", [])
    ret.build()

    return ret

def printed(analysis:Analysis, name:str) -> str:
    """
    Read back a function that the build placed.
    """
    symbols = analysis.project.symbols
    start = symbols[name]
    later:list[int] = [
        each.offset for each in symbols.values() if (each.offset > start.offset)
    ]
    runs = analysis.build()["rom"]

    def read(span):
        for run in runs:
            at:int = span.start.offset - run.offset - 0x808000

            if (0 <= at < len(run.data)):
                return run.data[at:at + span.length]

        return bytes(span.length)

    decoder = Decoder(analysis.project.platform.instruction_set, read)
    tree = lexparse.ast.AST()
    tree.add_node(decoder.decode("f", AddressRange(start, min(later))))

    return lexparse.Printer().print_tree(tree)

def test_the_annotated_project_builds(tmp_path) -> None:
    """
    Check that fields, inherited fields, arrays, methods and typed functions
    are all usable from portable code.
    """
    analysis:Analysis = built(tmp_path)

    assert ("myGame.Boss_Enemy_take_damage" in analysis.project.symbols)
    assert ("myGame.Enemy_Enemy_take_damage" in analysis.project.symbols)

def test_a_method_gets_its_arguments_where_they_are_said(tmp_path) -> None:
    """
    Check that self's address is in X and the amount in A at the call.
    """
    made:str = printed(built(tmp_path), "myGame.Enemy_Enemy_take_damage")
    before:str = made.split("asm.jsr")[0]

    assert (before.index("asm.tax()") < before.rindex("asm.lda("))

def test_two_arguments_in_one_register_are_refused(tmp_path) -> None:
    """
    Check that both cannot be in A.
    """
    with pytest.raises(Exception, match="two arguments are in one register"):
        built(tmp_path, NOTES.replace("in: x}", "in: a}"))

def test_a_variable_takes_its_length_from_its_type(tmp_path) -> None:
    """
    Check that no length has to be said.
    """
    variables = {
        each["symbol"]: each["span"].length
        for each in built(tmp_path).project.variables
    }

    assert (variables["myGame.potato"] == 1)
    assert (variables["myGame.ohno"] == 120)
    assert (variables["myGame.boss"] == 15)

def test_classes_are_written_as_source_with_their_docs() -> None:
    """
    Check the module made of a class.
    """
    classes = annotated.classes_in([{
        "value": {
            "name": "Enemy",
            "namespace": "myGame",
            "doc": "An enemy ingame.",
            "fields": [{"name": "hp", "type": "UInt8", "doc": "hit points"}],
        },
        "where": "here",
    }])
    made:str = annotated.modules(classes)["myGame"]

    assert ("class Enemy:" in made)
    assert ("An enemy ingame." in made)
    assert ("hp:UInt8" in made)
    lexparse.Parser().parse(
        lexparse.Lexer().tokenize(made),
        namespace="myGame",
        main_isa="w65816",
    )

def test_a_class_needs_a_namespace() -> None:
    """
    Check that one with none is refused.
    """
    with pytest.raises(ValueError, match="needs a namespace"):
        annotated.classes_in([{"value": {"name": "Enemy"}, "where": "here"}])

def test_annotations_are_read_for_documentation_by_themselves(
    tmp_path,
) -> None:
    """
    Check that a file with no platform or release is read, with a method told
    once.
    """
    (tmp_path / "notes.yaml").write_text(NOTES, encoding="utf-8")
    made = documented.read(tmp_path / "notes.yaml")["myGame"]

    assert ([each["name"] for each in made["classes"]] == ["Enemy", "Boss"])
    assert ([each["name"] for each in made["functions"]] == ["add"])
    method = made["classes"][0]["methods"][0]
    assert (method["args"][1]["register"] == "a")
    assert (method["places"][0]["address"] == 0x80FF00)
    assert (made["variables"][0]["type"] == "UInt8")

def test_a_call_gives_and_takes_the_registers_said(tmp_path) -> None:
    """
    Check the first argument goes in X and the result is read from Y.
    """
    made:str = printed(built(tmp_path), "program.hurt")
    before:str
    after:str
    before, after = made.split("asm.jsr(absolute(0xff40))")

    assert ("asm.tax()" in before)
    assert ("asm.tya()" in after)

def test_a_replacement_takes_its_arguments_where_they_are_said(
    tmp_path,
) -> None:
    """
    Check that a body put over a function reads X for the first argument.
    """
    (tmp_path / "notes.yaml").write_text(
        NOTES.replace("length: 0x10", "length: 0x40"),
        encoding="utf-8",
    )
    (tmp_path / "project.yaml").write_text(
        PROJECT +
        "patches:\n" +
        "    -   {name: sum, what: myGame::add, to: program::add_them}\n",
        encoding="utf-8",
    )
    (tmp_path / "program.glorp").write_text(
        PROGRAM +
        "\ndef add_them(a:UInt8, b:UInt8) -> UInt8:\n" +
        "    return a + b\n",
        encoding="utf-8",
    )
    analysis:Analysis = Analysis(tmp_path / "project.yaml", [])
    runs = analysis.build()["rom"]
    # The function is at 0x80FF40, which is this far into the image.
    held:bytes = next(run.data for run in runs if (run.offset == 0x7F40))

    # The kept A, X and Y are 9, 11 and 13 bytes up the stack. What came in
    # A is read first, and the result goes where Y is pulled from.
    assert (held.index(b"\xa3\x09") < held.index(b"\xa3\x0b"))
    assert (b"\x83\x0d" in held)
