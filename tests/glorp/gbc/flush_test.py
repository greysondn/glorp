"""
Tests of sending the Game Boy's tiles to the SNES (M7c, step 12): each
marked page goes by DMA to where its tiles are, and no other does.

The DMA is replayed from the writes the routine makes, by a model of the
registers written here, not by the routine.

Every address and byte is invented.
"""

import random
from typing import Any

import pytest

from ... import context
from .. import w65816_trace as trace

glorp = context.glorp
Address = glorp.address.Address
flush = glorp.gbc.flush
vram = glorp.gbc.vram

START:int = 0xC0F000
"""
Where the routine is laid out.
"""

WORK:int = 0x7E0000
"""
Where bank 0x7E is on the bus.
"""


def laid_out() -> bytes:
    """
    Make the routine's bytes.

    Returns:
        them
    """
    target:Any = glorp.snes.platform.Platform().instruction_set
    layout:Any = glorp.layout.Layout([target])
    layout.add(
        flush.tiles_function(),
        Address("snes", None, START),
        entry={"m": 1, "x": 1},
    )
    ret:bytes = layout.build()[0]["code"]

    return ret


def run(marked:set[int]) -> tuple[Any, list[dict[str, int]]]:
    """
    Run the routine with some pages marked.

    Args:
        marked: the numbers of the pages that changed, from 0

    Returns:
        the trace, and each DMA that was run, as the registers said it
    """
    code:bytes = laid_out()
    ret:Any = trace.Trace(START, 0x1FFF, trace.hirom_spot)
    ret.poke(START, code)
    ret.poke(
        WORK + vram.DIRTY,
        bytes(int(number in marked) for number in range(vram.PAGES)),
    )
    ret.db = 0x7E
    ret.set_status(trace.M | trace.X)
    ret.push(START + len(code) - 1, 2)
    ret.run(START + len(code))

    registers:dict[int, int] = {}
    transfers:list[dict[str, int]] = []

    for kind, place, _, value in ret.seen:
        if (kind != "write"):
            continue

        registers[place] = value

        if ((place == flush.MDMAEN) and (value == 1)):
            transfers.append({
                "step": registers[flush.VMAIN],
                "to": registers[flush.VMADDL] | (registers[flush.VMADDH] << 8),
                "mode": registers[flush.DMAP0],
                "register": registers[flush.BBAD0],
                "from": (
                    registers[flush.A1T0L] |
                    (registers[flush.A1T0L + 1] << 8) |
                    (registers[flush.A1B0] << 16)
                ),
                "count": (
                    registers[flush.DAS0L] |
                    (registers[flush.DAS0L + 1] << 8)
                ),
            })

    return (ret, transfers)


@pytest.mark.parametrize("seed", range(20))
def test_each_marked_page_is_sent_to_its_tiles(seed:int) -> None:
    """
    A marked page of 16 tiles is sent whole, from the copy, to the 128
    words its tiles are at, as words; the marks are cleared; and a page
    not marked is not sent.
    """
    random_:random.Random = random.Random(seed)
    marked:set[int] = {
        number for number in range(flush.TILE_PAGES)
        if (random_.random() < 0.4)
    }
    running, transfers = run(marked)

    assert (
        [(each["from"] >> 8) & 0xFF for each in transfers] ==
        [vram.FIRST_PAGE + number for number in sorted(marked)]
    )

    for each, number in zip(transfers, sorted(marked)):
        assert (each["from"] >> 16 == 0x7E)
        assert (each["from"] & 0xFF == 0)
        assert (each["to"] == number * 128)
        assert (each["count"] == 256)
        assert (each["step"] == 0x80)
        assert (each["mode"] == 1)
        assert (each["register"] == flush.VRAM_DATA)

    for number in range(vram.PAGES):
        assert (running.peek(WORK + vram.DIRTY + number, 1) == 0)


def test_the_pages_that_are_not_tiles_are_left_marked() -> None:
    """
    The maps' pages are for the unit that sends them, so this routine
    neither sends nor clears them.
    """
    running, transfers = run({0x18, 0x1F, 0x03})

    assert (len(transfers) == 1)
    assert (running.peek(WORK + vram.DIRTY + 0x18, 1) == 1)
    assert (running.peek(WORK + vram.DIRTY + 0x1F, 1) == 1)


def test_nothing_marked_sends_nothing() -> None:
    """
    No page, no transfer.
    """
    assert (run(set())[1] == [])


class VideoRam:
    """
    A model of the SNES's video RAM and of DMA into it, from the registers
    as they are written.
    """

    def __init__(self) -> None:
        """
        Make one with nothing in it.
        """
        self.words:dict[int, int] = {}
        self.registers:dict[int, int] = {}

    def write(self, place:int, value:int) -> None:
        """
        Note a write to a register.

        Args:
            place: its address on the bus
            value: the byte
        """
        self.registers[place] = value

    def dma(self, running:Any) -> None:
        """
        Run channel 0 from the registers, as the chip does, and leave the
        video RAM's address where it ends.

        Args:
            running: the trace, whose memory is the source
        """
        registers:dict[int, int] = self.registers
        step:int = registers[flush.VMAIN]
        address:int = (
            registers[flush.VMADDL] | (registers[flush.VMADDH] << 8)
        )
        source:int = (
            registers[flush.A1T0L] |
            (registers[flush.A1T0L + 1] << 8) |
            (registers[flush.A1B0] << 16)
        )
        count:int = (
            registers[flush.DAS0L] | (registers[flush.DAS0L + 1] << 8)
        )
        mode:int = registers[flush.DMAP0]
        assert (mode in (0, 1, flush.FIXED_WORDS))
        first:int = registers[flush.BBAD0]
        fixed:bool = bool(mode & 0x08)
        spread:int = 1 + (mode & 1)

        for number in range(count):
            into:int = first + (number % spread)
            assert (into in (0x18, 0x19))
            held:int = self.words.get(address, 0)
            where:int = source

            if (not fixed):
                where += number

            byte:int = running.peek(where, 1)

            if (into == 0x18):
                self.words[address] = (held & 0xFF00) | byte
            else:
                self.words[address] = (held & 0x00FF) | (byte << 8)

            if ((into == 0x18) == ((step & 0x80) == 0)):
                address = (address + 1) & 0xFFFF


def drive(running:Any, length:int) -> Any:
    """
    Run a routine to its end, running each DMA as it is started.

    Args:
        running: the trace, at the routine's start
        length: how long the routine is

    Returns:
        the video RAM
    """
    ret:Any = VideoRam()
    done:int = 0

    for _ in range(300000):
        if (running.pc == START + length):
            break

        running.step()

        for kind, place, _, value in running.seen[done:]:
            if (kind == "write"):
                ret.write(place, value)

                if ((place == flush.MDMAEN) and (value == 1)):
                    ret.dma(running)

        done = len(running.seen)

    assert (running.pc == START + length)

    return ret


def run_maps(
    entries:list[int],
    marked:set[int],
    mode:int,
) -> tuple[Any, Any]:
    """
    Run the routine that sends the maps.

    Args:
        entries: the 2048 bytes of the two maps
        marked: the numbers of the map pages marked, from 0
        mode: the byte that says how tiles are numbered

    Returns:
        the trace, and the video RAM
    """
    target:Any = glorp.snes.platform.Platform().instruction_set
    layout:Any = glorp.layout.Layout([target])
    layout.add(
        flush.maps_function(),
        Address("snes", None, START),
        entry={"m": 1, "x": 1},
    )
    code:bytes = layout.build()[0]["code"]
    running:Any = trace.Trace(START, 0x1FFF, trace.hirom_spot)
    running.poke(START, code)
    running.poke(WORK + 0x9800, bytes(entries))
    running.poke(WORK + flush.BUFFER, bytes(256))
    running.poke(WORK + flush.TILE_MODE, bytes((mode,)))
    running.poke(
        WORK + vram.DIRTY,
        bytes(
            int(
                (number >= flush.TILE_PAGES) and
                ((number - flush.TILE_PAGES) in marked)
            )
            for number in range(vram.PAGES)
        ),
    )
    running.db = 0x7E
    running.set_status(trace.M | trace.X)
    running.push(START + len(code) - 1, 2)
    video:Any = drive(running, len(code))

    return (running, video)


@pytest.mark.parametrize("mode", [0, 1])
@pytest.mark.parametrize("seed", range(6))
def test_a_marked_map_page_becomes_words(seed:int, mode:int) -> None:
    """
    Each entry of a marked page is the SNES's word for the tile: its number,
    and above it 1 where the numbers are from 0x8800 and it is below 0x80.
    Pages not marked are not sent, and the marks are cleared.
    """
    random_:random.Random = random.Random(seed)
    entries:list[int] = [random_.randrange(256) for _ in range(2048)]
    marked:set[int] = {
        number for number in range(flush.MAP_PAGES)
        if (random_.random() < 0.5)
    }
    running, video = run_maps(entries, marked, mode)

    for number in range(flush.MAP_PAGES):
        for column in range(256):
            held:int = entries[(number * 256) + column]
            word:int = 0x1000 + (number * 256) + column

            if (number in marked):
                high:int = int((mode == 1) and (held < 0x80))
                assert (video.words[word] == (high << 8) | 0x2000 | held)
            else:
                assert (word not in video.words)

    for number in range(vram.PAGES):
        assert (running.peek(WORK + vram.DIRTY + number, 1) == 0)


def test_the_tile_pages_are_left_by_the_maps_routine() -> None:
    """
    The marks of the tile pages are for the routine that sends tiles.
    """
    running, _ = run_maps([0] * 2048, set(), 0)
    code_marks:list[int] = [
        running.peek(WORK + vram.DIRTY + number, 1)
        for number in range(flush.TILE_PAGES)
    ]

    assert (code_marks == [0] * flush.TILE_PAGES)


def run_sprite_tiles(tiles:bytes, marked:set[int]) -> tuple[Any, Any]:
    """
    Run the routine that sends the sprites' tiles.

    Args:
        tiles: the 4096 bytes of the first 256 tiles
        marked: the numbers of the pages marked, from 0

    Returns:
        the trace, and the video RAM
    """
    target:Any = glorp.snes.platform.Platform().instruction_set
    layout:Any = glorp.layout.Layout([target])
    layout.add(
        flush.sprite_tiles_function(),
        Address("snes", None, START),
        entry={"m": 1, "x": 1},
    )
    code:bytes = layout.build()[0]["code"]
    running:Any = trace.Trace(START, 0x1FFF, trace.hirom_spot)
    running.poke(START, code)
    running.poke(WORK + 0x8000, tiles)
    running.poke(WORK + flush.ZERO, bytes((0xEE,)))
    running.poke(
        WORK + vram.DIRTY,
        bytes(int(number in marked) for number in range(vram.PAGES)),
    )
    running.db = 0x7E
    running.set_status(trace.M | trace.X)
    running.push(START + len(code) - 1, 2)
    video:Any = drive(running, len(code))

    return (running, video)


@pytest.mark.parametrize("seed", range(8))
def test_a_marked_page_of_tiles_is_widened_to_sprite_tiles(seed:int) -> None:
    """
    Each tile of a marked page is 8 words of its own bytes then 8 words of
    zero, at 16 words a tile from word 0x4000; other pages are not sent,
    and no mark is cleared.
    """
    random_:random.Random = random.Random(seed)
    tiles:bytes = bytes(random_.randrange(1, 256) for _ in range(4096))
    marked:set[int] = {
        number for number in range(flush.SPRITE_PAGES)
        if (random_.random() < 0.4)
    }
    running, video = run_sprite_tiles(tiles, marked)

    for tile in range(256):
        for row in range(16):
            word:int = 0x4000 + (tile * 16) + row

            if ((tile // 16) not in marked):
                assert (word not in video.words)
            elif (row < 8):
                base:int = (tile * 16) + (row * 2)
                assert (
                    video.words[word] == tiles[base] | (tiles[base + 1] << 8)
                )
            else:
                assert (video.words[word] == 0)

    for number in range(vram.PAGES):
        assert (
            running.peek(WORK + vram.DIRTY + number, 1) ==
            int(number in marked)
        )
