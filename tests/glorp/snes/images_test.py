"""
Tests of two images in one project: a made-up LoROM source cartridge, and
a HiROM target that is made and not given.

Every address, name and byte is invented.
"""

import pathlib
from typing import Any

import pytest

from ... import context
from . import project_test

glorp = context.glorp

TARGET_SIZE:int = 0x20000
"""
How long the made target is: two HiROM banks.
"""

MAP:str = """
meta:
    game: made up
    platform: snes
    versions:
        usa:
            files:
                main: {sha1}
    images:
        -   name: source
            file: main
        -   name: target
            made: {{size: {size:#x}, fill: 0xFF, layout: HiROM}}
    regions:
        rom:
            free:
                -   start: 0xC10000
                    end: 0xC20000
                    bank: target
                    grade: certain
                    evidence: it is made empty
variables:
    -   name: seen
        namespace: main
        address: 0x7E0010
        length: 2
functions:
    -   name: main
        namespace: main
        address: 0x808000
        bank: source
        length: 0x100
        convention: jsr
{more}
"""
"""
The map: the source's first function, and the target's empty bank.
"""


def opened(
    folder:pathlib.Path,
    more:str="",
    patches:str="",
    size:int=TARGET_SIZE,
) -> tuple[Any, dict[str, bytes]]:
    """
    Write and read a project of two images.

    Args:
        folder: where to write it
        more: what to add to the map
        patches: the patches, as a list in YAML
        size: how long the made target is

    Returns:
        the project, and the files given
    """
    data:bytes = project_test.cartridge()
    path:pathlib.Path = folder / "game.yaml"
    text:str = MAP.format(
        sha1=glorp.image.checksum(data),
        size=size,
        more=more,
    )

    if (patches != ""):
        text += f"patches:\n{patches}"

    path.write_text(text, encoding="utf-8")
    originals:dict[str, bytes] = {glorp.image.checksum(data): data}
    project:Any = glorp.project.Project(
        glorp.loader.Loader(path),
        glorp.snes.platform.Platform(),
        "usa",
        originals,
    )
    ret:tuple[Any, dict[str, bytes]] = (project, originals)

    return ret

def test_each_image_is_a_bank(tmp_path:pathlib.Path) -> None:
    """
    The source loads as LoROM and the made target as HiROM, each in its
    own bank, and the target is made of its fill.
    """
    project, _ = opened(tmp_path)
    banks:dict[str|None, list[int]] = {}

    for segment in project.segments:
        start:Any = segment["span"].start
        banks.setdefault(start.bank, []).append(start.offset)

    assert banks == {"source": [0x808000], "target": [0xC00000, 0xC10000]}
    assert project.function_named("main::main")["found"] is not None

    target:Any = glorp.address.AddressRange(
        glorp.address.Address("snes", "target", 0xC08000),
        0xC08004,
    )

    assert project.original.read(target) == b"\xff" * 4

def test_one_address_is_two_places(tmp_path:pathlib.Path) -> None:
    """
    The same number in the two images is two places, each with its own
    bytes, and a mirror is read as the image's layout says.
    """
    project, _ = opened(tmp_path)
    source:Any = project.platform.address(0x008000, bank="source")
    target:Any = project.platform.address(0x008000, bank="target")

    assert source.offset == 0x808000
    assert target.offset == 0xC08000
    assert source != target

def test_rom_has_to_say_its_image(tmp_path:pathlib.Path) -> None:
    """
    An address where an image loads is refused when it names no image.
    """
    more:str = (
        "    -   name: unsaid\n"
        "        namespace: main\n"
        "        address: 0x808100\n"
        "        length: 0x10\n"
        "        convention: jsr\n"
    )

    with pytest.raises(ValueError, match="has to say bank: source"):
        opened(tmp_path, more=more)

def test_an_image_holds_what_it_names(tmp_path:pathlib.Path) -> None:
    """
    What names an image and is not in what that image loads is refused.
    """
    more:str = (
        "    -   name: outside\n"
        "        namespace: main\n"
        "        address: 0xC30000\n"
        "        bank: target\n"
        "        length: 0x10\n"
        "        convention: jsr\n"
    )

    with pytest.raises(ValueError, match="not all in what the image"):
        opened(tmp_path, more=more)

@pytest.mark.parametrize("image, says", [
    ("{name: odd}", "is one of the two"),
    ("{name: odd, file: main, made: {size: 1, layout: HiROM}}", "one of the"),
    ("{name: odd, file: nothing}", "no file 'nothing'"),
    ("{name: odd, made: {size: 0, layout: HiROM}}", "at least one byte"),
    ("{name: odd, made: {size: 1, fill: 256, layout: HiROM}}", "one byte"),
    ("{name: source, made: {size: 1, layout: HiROM}}", "two images"),
    ("{name: odd, file: main}", "source is that file"),
])
def test_misshapen_images_are_refused(
    tmp_path:pathlib.Path,
    image:str,
    says:str,
) -> None:
    """
    An image is a file or made, once each.

    Args:
        tmp_path: where to work
        image: the image added
        says: what the refusal says
    """
    data:bytes = project_test.cartridge()
    path:pathlib.Path = tmp_path / "game.yaml"
    text:str = MAP.format(
        sha1=glorp.image.checksum(data),
        size=TARGET_SIZE,
        more="",
    ).replace(
        "    regions:",
        f"        -   {image}\n    regions:",
    )

    path.write_text(text, encoding="utf-8")

    with pytest.raises(ValueError, match=says):
        glorp.project.Project(
            glorp.loader.Loader(path),
            glorp.snes.platform.Platform(),
            "usa",
            {glorp.image.checksum(data): data},
        )

def test_a_build_starts_with_the_made_image(tmp_path:pathlib.Path) -> None:
    """
    The made target is in a build's state though no file was given for it.
    """
    project, originals = opened(tmp_path)
    state:Any = glorp.patcher.Patcher(
        project,
        glorp.patcher.State(originals),
    ).apply()
    made:str = project.images["target"]

    assert state.current[made] == bytearray(b"\xff" * TARGET_SIZE)
    assert made not in originals

def copy_patch(
    length:int=0x1000,
    to:int=0xC10000,
    checksum:str|None=None,
) -> str:
    """
    Write a patch that copies the start of the source into the target.

    Args:
        length: how much
        to: where in the target
        checksum: the checksum to say, or None for the right one

    Returns:
        the patch, as a project lists it
    """
    data:bytes = project_test.cartridge()

    if (checksum is None):
        checksum = glorp.image.checksum(data[:length])

    ret:str = (
        "    -   name: engine\n"
        "        copy:\n"
        "            from: {address: 0x808000, bank: source}\n"
        f"            length: {length:#x}\n"
        f"            to: {{address: {to:#x}, bank: target}}\n"
        f"            checksum: {checksum}\n"
    )

    return ret

def copied(folder:pathlib.Path, patches:str) -> tuple[Any, Any]:
    """
    Apply patches to a project of two images.

    Args:
        folder: where to work
        patches: the patches

    Returns:
        the project, and the state that came out
    """
    project, originals = opened(folder, patches=patches)
    state:Any = glorp.patcher.Patcher(
        project,
        glorp.patcher.State(originals),
    ).apply()
    ret:tuple[Any, Any] = (project, state)

    return ret

def test_a_range_is_copied_into_the_target(tmp_path:pathlib.Path) -> None:
    """
    A range of the source is copied into the target's free space, checked
    by its checksum, and comes out as one run of the target.
    """
    project, state = copied(tmp_path, copy_patch())
    data:bytes = project_test.cartridge()
    made:str = project.images["target"]
    source:str = project.images["source"]

    assert glorp.patcher.runs(state, made) == [(0x10000, data[:0x1000])]
    assert glorp.patcher.runs(state, source) == []
    assert state.steps[0]["outcome"] == glorp.patcher.APPLIED

    again:Any = glorp.patcher.Patcher(project, state).apply()

    assert again.steps[-1]["outcome"] == glorp.patcher.UNCHANGED

def test_another_range_is_refused(tmp_path:pathlib.Path) -> None:
    """
    A range whose checksum is not the one said is not copied.
    """
    with pytest.raises(ValueError, match="checksum differs"):
        copied(tmp_path, copy_patch(checksum="ab" * 20))

def test_a_short_checksum_is_refused(tmp_path:pathlib.Path) -> None:
    """
    A checksum of a short range is refused, as it would be a copy of it.
    """
    with pytest.raises(ValueError, match="would be a copy"):
        copied(tmp_path, copy_patch(length=0x10))

def test_a_copy_goes_into_free_space(tmp_path:pathlib.Path) -> None:
    """
    A copy to where the map says nothing is free is refused.
    """
    with pytest.raises(ValueError, match="is not all free"):
        copied(tmp_path, copy_patch(to=0xC00000))

def test_a_copy_reads_what_is_loaded(tmp_path:pathlib.Path) -> None:
    """
    A range past what the source loads cannot be copied.
    """
    patch:str = copy_patch().replace("0x808000", "0x818000")

    with pytest.raises(ValueError, match="not all in what the image"):
        copied(tmp_path, patch)

def test_the_command_writes_the_made_target(tmp_path:pathlib.Path) -> None:
    """
    The command copies from the user's file into the made target at run
    time, writes the target beside the copy, named for the image, and
    makes it again from the receipt to carry on.
    """
    project, _ = opened(tmp_path, patches=copy_patch())
    data:bytes = project_test.cartridge()
    game:pathlib.Path = tmp_path / "game.sfc"
    game.write_bytes(data)
    folder:pathlib.Path = tmp_path / "out"
    typed:list[str] = [
        "apply", str(tmp_path / "game.yaml"),
        "--game", str(game),
        "--output", str(folder),
    ]
    expected:bytearray = bytearray(b"\xff" * TARGET_SIZE)
    expected[0x10000:0x11000] = data[:0x1000]

    glorp.cli.main(typed)

    assert ((folder / "target.sfc").read_bytes() == expected)
    assert ((folder / "game.sfc").read_bytes() == data)

    glorp.cli.main(typed)

    assert ((folder / "target.sfc").read_bytes() == expected)

    # A made image changed by hand is no longer what the receipt says.
    (folder / "target.sfc").write_bytes(b"\x00" * TARGET_SIZE)

    with pytest.raises(SystemExit):
        glorp.cli.main(typed)
