"""
A made-up game for the tests: its executable, its map and its bodies.

Every address, name and instruction here is invented.
"""

import pathlib
import struct

from .. import context

glorp = context.glorp

LOAD:int = 0x80100000
"""
Where the executable loads.
"""

CODE:str = """
def game():
    asm.addiu(reg.v0, reg.zero, 1)
    asm.jr(reg.ra)
    asm.sll(reg.zero, reg.zero, 0)
    asm.sll(reg.zero, reg.zero, 0)
    asm.addiu(reg.v0, reg.zero, 2)
    asm.jr(reg.ra)
    asm.sll(reg.zero, reg.zero, 0)
    asm.sll(reg.zero, reg.zero, 0)
"""
"""
The whole game: two functions of four words each, at 0x00 and 0x10.
"""

FREE_AT:int = 0x20
"""
Where, from the load, the free space after the second function is.
"""

GAME_BYTES:int = 0x80
"""
How long the game is after its header.
"""

MAP:str = """
meta:
    game: made up
    platform: psx
    versions:
        usa:
            files:
                main: {sha1}
    regions:
        mainram:
            free:
                - start: 0x100020
                  end: 0x100040
                  grade: {grade}
variables:
    -   name: game state
        address: 0x100040
        length: 4
        values:
            "playing": 0x10
            "paused": 0x20
            "usual": original
    -   name: lives
        address: 0x100044
        length: 1
functions:
    -   name: first
        namespace: main
        address: 0x80100000
        length: 0x10
    -   name: second
        namespace: main
        address: 0x80100010
        length: 0x10
{extra}
"""
"""
Its map. The first stretch of free space is right after second.
"""

BODIES:str = """
def better():
    asm.addiu(reg.v0, reg.zero, 7)
    asm.jr(reg.ra)
    asm.sll(reg.zero, reg.zero, 0)

def larger():
    asm.addiu(reg.v0, reg.zero, 7)
    asm.addiu(reg.v0, reg.v0, 1)
    asm.addiu(reg.v0, reg.v0, 1)
    asm.addiu(reg.v0, reg.v0, 1)
    asm.jr(reg.ra)
    asm.sll(reg.zero, reg.zero, 0)
"""
"""
Two bodies, one that fits and one that needs two words more.
"""


def executable(code:str=CODE, size:int=GAME_BYTES, load:int=LOAD) -> bytes:
    """
    Make the game's executable.

    Args:
        code: its one function, which is all of its code
        size: how long it is after the header
        load: where it loads

    Returns:
        the whole file
    """
    built:bytes = assembled(code, load)
    header:bytearray = bytearray(0x800)
    header[0:8] = b"PS-X EXE"
    struct.pack_into("<II", header, 0x18, load, size)

    ret:bytes = bytes(header) + built + bytes(size - len(built))

    return ret

def assembled(code:str, start:int) -> bytes:
    """
    Assemble one function.

    Args:
        code: its source
        start: where it goes

    Returns:
        its bytes
    """
    tree:glorp.lexparse.ast.AST = glorp.lexparse.Parser().parse(
        glorp.lexparse.Lexer().tokenize(code),
        main_isa="mips_i",
    )
    layout:glorp.layout.Layout = glorp.layout.Layout(
        [glorp.isa.mips_i.instruction_set.InstructionSet()]
    )
    layout.add(tree.body[0], glorp.address.Address("psx", None, start))
    ret:bytes = layout.build()[0]["code"]

    return ret

def written(
    folder:pathlib.Path,
    extra:str="",
    grade:str="unreached",
    bodies:str=BODIES,
) -> pathlib.Path:
    """
    Write the game, its map and its bodies to a folder.

    Args:
        folder: the folder
        extra: more of the map
        grade: the free space's grade
        bodies: the bodies

    Returns:
        the game's file
    """
    ret:pathlib.Path = folder / "GAME.EXE"
    data:bytes = executable()
    ret.write_bytes(data)

    (folder / "game.yaml").write_text(
        MAP.format(
            sha1=glorp.image.checksum(data),
            grade=grade,
            extra=extra,
        ),
        encoding="utf-8",
    )
    (folder / "better.glorp").write_text(bodies, encoding="utf-8")

    return ret

def patch_file(folder:pathlib.Path, name:str, patches:str) -> pathlib.Path:
    """
    Write a project that is patches over the made-up map.

    Args:
        folder: the folder
        name: the file's name
        patches: the list, indented under patches

    Returns:
        the file
    """
    ret:pathlib.Path = folder / name
    ret.write_text(
        "include: [game.yaml]\n" +
        "bodies:\n" +
        "    - file: better.glorp\n" +
        "      namespace: main\n" +
        f"patches:\n{patches}",
        encoding="utf-8",
    )

    return ret
