"""
Tests of the library the SNES platform brings, run in the trace in place of an
emulator: the controllers and the screen. And of a made image's cartridge
header.

Every address, name and byte is invented.
"""

import pathlib

import pytest
from glorp import cli, output
from glorp.snes import header

from .. import w65816_trace
from .main_test import HEAD, MAP, RESET, built, held

RAM:str = MAP.replace(
    "bodies:",
    "        wram:\n" +
    "            free:\n" +
    "                -   {start: 0x7E0000, end: 0x7E8000, ram: true,\n" +
    "                    grade: certain, evidence: a program of our own}\n" +
    "bodies:",
)
"""
The made image, with work RAM for the libraries' variables.
"""

PADS:str = (
    "from snes.pad import pad_held, pad_pressed, read_pads\n\n" + HEAD +
    "    @static\n" +
    "    def emulation_reset():\n" +
    "        start_variables()\n\n" +
    "    @static\n" +
    "    def native_nmi():\n" +
    "        read_pads()\n" +
    "        vmadd = pad_held[0]\n" +
    "        wrdiv = pad_pressed[0]\n" +
    "        htime = pad_pressed[1]\n"
)
"""
A program that shows what it read in registers a test can look at.
"""


def started(image:bytes) -> w65816_trace.Trace:
    """
    Run a built program from reset until it stops.

    Args:
        image: the HiROM image

    Returns:
        the trace, with the work RAM as the program left it
    """
    ret:w65816_trace.Trace = w65816_trace.Trace(
        0xC00000 | held(image, 0xFFFC),
        0x1FF,
        bus=w65816_trace.hirom_spot,
        emulation=True,
    )
    ret.poke(0xC00000, image)

    try:
        ret.run(0)
    except w65816_trace.Stopped:
        pass

    return ret


def frame(trace:w65816_trace.Trace, image:bytes) -> None:
    """
    Enter the frame interrupt once and run until it returns.

    Args:
        trace: what runs it
        image: the image, for the vector
    """
    trace.push(0x12, 1)
    trace.push(0x3456, 2)
    trace.push(trace.p, 1)
    trace.pc = 0xC00000 | held(image, 0xFFEA)
    trace.run(0x123456)


def test_pads_tell_held_from_newly_pressed(tmp_path:pathlib.Path) -> None:
    """
    Checks that a button is pressed for one frame and held for as long as it
    is down, and that the ports are kept apart.
    """
    image:bytes = built(tmp_path, PADS, RAM)
    trace:w65816_trace.Trace = started(image)
    trace.poke(0x4212, b"\x00")
    trace.poke(0x4218, bytes(8))
    seen:list[tuple[int, int, int]] = []

    for first, second in ((0x0080, 0), (0x0180, 0x1000), (0x0100, 0x1000)):
        trace.poke(0x4218, first.to_bytes(2, "little"))
        trace.poke(0x421A, second.to_bytes(2, "little"))
        frame(trace, image)
        seen.append((
            trace.peek(0x2116, 2),
            trace.peek(0x4204, 2),
            trace.peek(0x4207, 2),
        ))

    assert (seen == [
        (0x0080, 0x0080, 0),
        (0x0180, 0x0100, 0x1000),
        (0x0100, 0, 0),
    ])


SCREEN:str = (
    "from snes.screen import reset_screen, show_screen\n\n" + HEAD +
    "    @static\n" +
    "    def emulation_reset():\n" +
    "        reset_screen()\n" +
    "        show_screen(15)\n"
)
"""
A program that readies the screen and shows it.
"""


def test_reset_screen_clears_what_the_picture_chip_holds(
    tmp_path:pathlib.Path,
) -> None:
    """
    Checks that the loops run over all of video RAM and end, and that the
    screen comes on at the end.
    """
    image:bytes = built(tmp_path, SCREEN, RAM)
    trace:w65816_trace.Trace = started(image)

    assert (trace.peek(0x2100, 1) == 0x0F)
    assert (trace.peek(0x212C, 1) == 0)
    assert (trace.peek(0x2118, 2) == 0)
    assert (trace.peek(0x2130, 1) == 0x30)


HEADED:str = MAP.replace(
    "layout: HiROM}",
    "layout: LoROM, header: {title: MADE UP, sram: 0x2000}}",
).replace(
    "{start: 0xC08000, end: 0xC0F000,",
    "{start: 0x808000, end: 0x80FFB0,",
)
"""
A made LoROM image with a header.
"""


def applied(folder:pathlib.Path, project:str) -> None:
    """
    Run `glorp apply` on a project of one reset vector.

    Args:
        folder: where to put the project and its output
        project: the text of game.yaml

    Raises:
        SystemExit: when the command fails
    """
    (folder / "game.yaml").write_text(project, encoding="utf-8")
    (folder / "bodies.glorp").write_text(HEAD + RESET, encoding="utf-8")
    cli.main([
        "apply",
        str(folder / "game.yaml"),
        "-o",
        str(folder / "out"),
    ])


def test_a_made_image_gets_its_header_and_checksum(
    tmp_path:pathlib.Path,
) -> None:
    """
    Checks the header's fields and that the checksum is that of the image as
    written, and that the folder can be read back.
    """
    applied(tmp_path, HEADED)
    data:bytes = (tmp_path / "out" / "rom.sfc").read_bytes()
    said:header.SnesHeader = header.parse_header(
        data,
        header.MapLayout.LOROM,
    )

    assert (said["title"] == "MADE UP")
    assert (said["map_mode"] == 0x20)
    assert (said["cartridge_type"] == 2)
    assert (said["rom_size"] == 0x20000)
    assert (said["sram_size"] == 0x2000)
    assert (said["region"] == 1)
    assert (said["checksum"] == header.compute_checksum(
        data,
        header.MapLayout.LOROM,
    ))
    assert ((said["checksum"] ^ said["checksum_complement"]) == 0xFFFF)

    # The folder is read back and written again as it was.
    output.resumed(tmp_path / "out").save(tmp_path / "out")

    assert ((tmp_path / "out" / "rom.sfc").read_bytes() == data)


def test_a_header_that_cannot_be_written_is_refused(
    tmp_path:pathlib.Path,
    capsys:pytest.CaptureFixture[str],
) -> None:
    """
    Checks that a title too long for its field stops the run.
    """
    long_title:str = HEADED.replace("MADE UP", "A" * 22)

    with pytest.raises(SystemExit):
        applied(tmp_path, long_title)

    assert ("21 plain ASCII" in capsys.readouterr().err)


def test_what_is_put_over_the_header_stops_the_run(
    tmp_path:pathlib.Path,
) -> None:
    """
    Checks that a build whose header was written over is not saved.
    """
    applied(tmp_path, HEADED)
    build:output.Build = output.resumed(tmp_path / "out")
    sha1:str = build.made[0]["sha1"]
    changed:bytearray = bytearray(build.state.current[sha1])
    changed[0x7FC0] = 0
    build.state.current[sha1] = changed

    with pytest.raises(ValueError, match="over the header"):
        build.save(tmp_path / "out")


WRAM:str = (
    "from snes.wram import set_wram_address\n\n" + HEAD +
    "    @static\n" +
    "    def emulation_reset():\n" +
    "        set_wram_address(0x1F234)\n"
)
"""
A program that points the work RAM port at a 17 bit address.
"""


def test_the_work_ram_port_takes_a_17_bit_address(
    tmp_path:pathlib.Path,
) -> None:
    """
    Checks that each of the three bytes reaches its register.
    """
    trace:w65816_trace.Trace = started(built(tmp_path, WRAM, RAM))

    assert (trace.peek(0x2181, 3) == 0x01F234)


def test_free_space_may_end_close_to_the_end_of_its_bank(
    tmp_path:pathlib.Path,
) -> None:
    """
    Checks that a body longer than what is between the end of free space and
    the end of the bank is still placed: it goes below that end.
    """
    project:str = RAM.replace(
        "layout: HiROM}",
        "layout: LoROM}",
    ).replace(
        "{start: 0xC08000, end: 0xC0F000,",
        "{start: 0x808000, end: 0x80FFB0,",
    )
    image:bytes = built(tmp_path, PADS, project)

    assert (held(image, 0x7FFC) >= 0x8000)
