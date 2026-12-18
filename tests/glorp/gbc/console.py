"""
A made-up Game Boy console on the 65816 trace (M7c, step 13): a cartridge
translated and laid out with the machine's routines, the SNES's registers
modelled just far enough to see what is drawn, and frames delivered as the
vertical blank would.

It is a test tool, not a test. Nothing in it is a game's: the program and
its bytes are given by the test, and are invented.
"""

import bisect
from typing import Any

from ... import context
from .. import w65816_trace as trace

glorp = context.glorp

# Nothing else brings it in: translation is not run by the command yet.
import glorp.translate  # noqa: E402

Address = glorp.address.Address
AddressRange = glorp.address.AddressRange
boot = glorp.gbc.boot
runtime = glorp.gbc.runtime
to_snes = glorp.gbc.to_snes

ROUTINES:int = 0xC00000
"""
Where the machine's routines are laid out.
"""

PROGRAM:int = 0xC02000
"""
Where the translated program is, after them in the same bank.
"""

BASE:int = 0xC4
"""
The bank the ROM file starts at.
"""

WORK:int = 0x7E0000
"""
Where bank 0x7E is on the bus.
"""

HVBJOY:int = 0x4212
JOY1L:int = 0x4218
JOY1H:int = 0x4219
OPHCT:int = 0x213C
OPVCT:int = 0x213D
"""
The registers a read waits on, which are given values to be read.
"""


class Snes:
    """
    The registers of the SNES that a frame writes, as far as the picture,
    the palette and the sprites that end up in the chip's memories.
    """

    def __init__(self) -> None:
        """
        Make one with empty memories.
        """
        self.vram:dict[int, int] = {}
        self.cgram:dict[int, int] = {}
        self.oam:dict[int, int] = {}
        self.registers:dict[int, int] = {}
        self.vram_address:int = 0
        self.oam_address:int = 0
        self.cgram_address:int = 0
        self.cgram_high:bool = False
        self.dma_count:int = 0

    def write(self, place:int, value:int, running:Any) -> None:
        """
        Take a write to a register.

        Args:
            place: its address
            value: the byte
            running: the trace, whose memory is a DMA's source
        """
        self.registers[place] = value

        if (place == 0x2116):
            self.vram_address = (self.vram_address & 0xFF00) | value
        elif (place == 0x2117):
            self.vram_address = (self.vram_address & 0x00FF) | (value << 8)
        elif (place == 0x2102):
            self.oam_address = (self.oam_address & 0x100) | value
        elif (place == 0x2121):
            self.cgram_address = value
            self.cgram_high = False
        elif (place == 0x2122):
            self._colour(value)
        elif (place in (0x2118, 0x2119)):
            self._video(place - 0x2100, value)
        elif ((place == 0x420B) and ((value & 1) == 1)):
            self._dma(running)

    def _colour(self, value:int) -> None:
        """
        Take a byte of a colour.

        Args:
            value: the byte
        """
        at:int = (self.cgram_address * 2) + int(self.cgram_high)
        self.cgram[at] = value

        if (self.cgram_high):
            self.cgram_address += 1

        self.cgram_high = not self.cgram_high

    def _video(self, port:int, value:int) -> None:
        """
        Take a byte of video RAM from a port, as the increment says.

        Args:
            port: 0x18 for the low byte, 0x19 for the high
            value: the byte
        """
        step:int = self.registers.get(0x2115, 0)
        held:int = self.vram.get(self.vram_address, 0)

        if (port == 0x18):
            self.vram[self.vram_address] = (held & 0xFF00) | value
        else:
            self.vram[self.vram_address] = (held & 0x00FF) | (value << 8)

        if ((port == 0x18) == ((step & 0x80) == 0)):
            self.vram_address = (self.vram_address + 1) & 0xFFFF

    def _dma(self, running:Any) -> None:
        """
        Run channel 0 from its registers: the modes 0, 1 and the fixed
        source's, to the video RAM or the sprite table.

        Args:
            running: the trace
        """
        registers:dict[int, int] = self.registers
        mode:int = registers[0x4300]
        first:int = registers[0x4301]
        source:int = (
            registers[0x4302] |
            (registers[0x4303] << 8) |
            (registers[0x4304] << 16)
        )
        count:int = registers[0x4305] | (registers[0x4306] << 8)

        if (count == 0):
            count = 0x10000

        assert ((mode & 0x07) in (0, 1))
        self.dma_count += 1
        spread:int = 1 + (mode & 1)

        for number in range(count):
            into:int = first + (number % spread)
            where:int = source

            if ((mode & 0x08) == 0):
                where += number

            byte:int = running.peek(where, 1)

            if (into in (0x18, 0x19)):
                self._video(into, byte)
            elif (into == 0x04):
                self.oam[self.oam_address] = byte
                self.oam_address += 1
            else:
                raise AssertionError(f"DMA to {into:#x}")


class Console:
    """
    A cartridge built and running.
    """

    def __init__(
        self,
        program:bytes,
        rom:bytes,
        start:int=0x0150,
        board:str="none",
    ) -> None:
        """
        Translate a program, lay it out with the routines and be at the
        reset.

        Args:
            program: the SM83 code of the whole program, a function
            rom: the cartridge file, in which it is at `start`
            start: its address
            board: the cartridge's board
        """
        self.snes:Snes = Snes()
        self.nmi_steps:list[int] = []
        self.nmi_profile:list[dict[str, int]] = []
        self.steps:int = 0
        self.profile:dict[str, int] = {}
        target:Any = glorp.snes.platform.Platform().instruction_set
        functions:list[Any] = runtime.all_functions("entry", board, BASE)
        translated:Any = self._translated(program, start, target)
        layout, self.where = runtime.place(
            functions,
            ROUTINES,
            {"entry": Address("snes", None, PROGRAM)},
        )
        layout.add(
            translated.function,
            Address("snes", None, PROGRAM),
            entry=runtime.FACTS,
        )
        built:list[Any] = layout.build()
        self.running:Any = trace.Trace(
            self.where[boot.BOOT_NAME],
            0x01FF,
            trace.hirom_spot,
            emulation=True,
        )

        for function, emitted in zip([*functions, translated.function], built):
            self.running.poke(
                self.where.get(function.name, PROGRAM),
                emitted["code"],
            )

        self.running.poke(BASE << 16, rom)
        self._hardware()
        by_start:dict[int, str] = {
            at: name for name, at in self.where.items()
        }
        self._starts:list[int] = sorted(by_start)
        self._names:list[str] = [by_start[at] for at in self._starts]

    def _translated(self, program:bytes, start:int, target:Any) -> Any:
        """
        Decode and translate the program.

        Args:
            program: its bytes
            start: its address
            target: the 65816's reader

        Returns:
            the translation
        """
        origin:Any = Address("gb", None, start)
        span:Any = AddressRange(origin, start + len(program))

        def read(wanted:Any) -> bytes|None:
            """
            Read the program's bytes.

            Args:
                wanted: the range

            Returns:
                its bytes, or None outside the program
            """
            ret:bytes|None = None

            if ((span.contains(wanted.start)) and (wanted.end <= span.end)):
                first:int = wanted.start.offset - start
                ret = program[first:first + wanted.length]

            return ret

        tree:Any = glorp.decoder.Decoder(
            glorp.isa.sm83.Reader(),
            read,
        ).decode("entry", span, said=None)
        translator:Any = glorp.translate.Translator(
            glorp.isa.sm83.Reader(),
            target,
            to_snes.rules(),
        )
        ret:Any = translator.translate(tree, None, runtime.FACTS)

        return ret

    def _hardware(self) -> None:
        """
        Give the registers a read waits on their values, and make the
        memory the Game Boy's boot ROM or the program would have cleared.
        """
        for place, value in (
            (boot.RDNMI, 0x80),
            (HVBJOY, 0x00),
            (JOY1L, 0x00),
            (JOY1H, 0x00),
            (OPHCT, 0x00),
            (OPVCT, 0x00),
            (boot.SLHV, 0x00),
        ):
            self.running.poke(place, bytes((value,)))

        self.running.poke(WORK + 0x8000, bytes(0x8000))
        self.running.poke(WORK + 0x1000, bytes(0x1000))
        self.running.poke(WORK, bytes(0x1000))

    def step(self) -> None:
        """
        Run one instruction and let the SNES see the writes.
        """
        before:int = len(self.running.seen)
        owner:str = self.owner(self.running.pc)
        self.profile[owner] = self.profile.get(owner, 0) + 1
        self.running.step()
        self.steps += 1

        for kind, place, _, value in self.running.seen[before:]:
            if (kind == "write"):
                self.snes.write(place, value, self.running)

        # The trace has no use for the notes, and they grow without end.
        del self.running.seen[:]

    def owner(self, pc:int) -> str:
        """
        Say which routine an address is in.

        Args:
            pc: the address

        Returns:
            its name, or "program" past the routines
        """
        ret:str = "program"
        place:int = bisect.bisect_right(self._starts, pc) - 1

        if ((pc < PROGRAM) and (place >= 0)):
            ret = self._names[place]

        return ret

    def run_steps(self, count:int) -> None:
        """
        Run instructions.

        Args:
            count: how many
        """
        for _ in range(count):
            self.step()

    def vertical_blank(self) -> None:
        """
        Deliver the vertical blank as the chip would, between two
        instructions of native code, and run its routine to its return.
        """
        running:Any = self.running
        resume:int = running.pc
        running.push(resume >> 16, 1)
        running.push(resume & 0xFFFF, 2)
        running.push(running.p, 1)
        was:bool = running.emulation
        assert (not was)
        running.pc = self.where[boot.NMI_NAME]
        before:int = self.steps
        profile:dict[str, int] = dict(self.profile)

        while (running.pc != resume):
            self.step()

        self.nmi_steps.append(self.steps - before)
        self.nmi_profile.append({
            name: count - profile.get(name, 0)
            for name, count in self.profile.items()
            if (count != profile.get(name, 0))
        })

    def frame(self, steps:int) -> None:
        """
        Run the program for a while and then the vertical blank.

        Args:
            steps: how many instructions the program gets
        """
        self.run_steps(steps)
        self.vertical_blank()

    def boot(self) -> None:
        """
        Run the boot to the program's first instruction.
        """
        while (self.running.pc != PROGRAM):
            self.step()

    def peek(self, address:int, size:int=1) -> int:
        """
        Read the Game Boy's memory where it is kept in bank 0x7E.

        Args:
            address: the Game Boy's address of work RAM, high RAM or
                     anything kept at its own address
            size: how many bytes

        Returns:
            them as one number
        """
        ret:int = self.running.peek(WORK + address, size)

        return ret
