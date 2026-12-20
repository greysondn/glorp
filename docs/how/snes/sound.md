---
description: Make the Super NES's sound processor play a tone.
---

# Play a sound

The Super NES's sound processor runs its own program from its own 64 KB of RAM. To make a sound you write that program in its instructions, then have the main processor send it across. This plays one tone, without end.

Portable code does not build for the sound processor, and glorp has no sound driver and no sample encoder. You need glorp [installed](../install.md).

The files are laid out so:

```text
beep/project.yaml
beep/beep.glorp
make_sound.py
project.yaml
program.glorp
```

## 1. Write the sound program

`beep/project.yaml` builds an image of sound RAM:

```yaml
include: [glorp:snes_apu/map.yaml]
meta:
    game: made up
    platform: snes_apu
    versions:
        built: {files: {}}
    images:
        -   name: ram
            made: {size: 0x10000, fill: 0, layout: ram}
functions:
    -   name: program
        address: 0x0200
        bank: ram
        length: 0x100
        action: {type: replace, body: beep::program}
    -   name: directory
        address: 0x0300
        bank: ram
        length: 4
        action: {type: replace, body: beep::directory}
    -   name: square
        address: 0x0310
        bank: ram
        length: 9
        action: {type: replace, body: beep::square}
bodies:
    -   file: beep.glorp
```

`beep/beep.glorp`:

```glorp
from snes_apu.bits import DSP_ECHO_ON, DSP_FLAGS, DSP_KEY_OFF, DSP_KEY_ON
from snes_apu.bits import DSP_MAIN_VOLUME_LEFT, DSP_MAIN_VOLUME_RIGHT
from snes_apu.bits import DSP_NOISE, DSP_PITCH_MODULATION, DSP_SOURCE_DIRECTORY
from snes_apu.bits import DSP_VOICE_ADSR_LOW, DSP_VOICE_GAIN
from snes_apu.bits import DSP_VOICE_PITCH_HIGH, DSP_VOICE_PITCH_LOW
from snes_apu.bits import DSP_VOICE_SOURCE, DSP_VOICE_VOLUME_LEFT
from snes_apu.bits import DSP_VOICE_VOLUME_RIGHT, FLAGS_ECHO_OFF

@inline
def set_dsp(register, value):
    asm.mov(direct(dsp_address), imm8(register))
    asm.mov(direct(dsp_data), imm8(value))

def program():
    # No reset, not muted, no echo.
    set_dsp(DSP_FLAGS, FLAGS_ECHO_OFF)
    set_dsp(DSP_ECHO_ON, 0)
    set_dsp(DSP_PITCH_MODULATION, 0)
    set_dsp(DSP_NOISE, 0)
    set_dsp(DSP_MAIN_VOLUME_LEFT, 0x7F)
    set_dsp(DSP_MAIN_VOLUME_RIGHT, 0x7F)

    # The sample directory is at page 3, and voice 0 plays entry 0.
    set_dsp(DSP_SOURCE_DIRECTORY, 0x03)
    set_dsp(DSP_VOICE_SOURCE, 0)
    set_dsp(DSP_VOICE_VOLUME_LEFT, 0x7F)
    set_dsp(DSP_VOICE_VOLUME_RIGHT, 0x7F)

    # 0x1000 plays 32000 samples a second. The wave is 16 samples long.
    set_dsp(DSP_VOICE_PITCH_LOW, 0x00)
    set_dsp(DSP_VOICE_PITCH_HIGH, 0x02)

    # No envelope: a fixed level.
    set_dsp(DSP_VOICE_ADSR_LOW, 0)
    set_dsp(DSP_VOICE_GAIN, 0x7F)

    set_dsp(DSP_KEY_OFF, 0)
    set_dsp(DSP_KEY_ON, 0x01)

    label stop
    asm.bra(relative(stop))

# Where the sample starts, and where it goes back to when it ends.
def directory():
    data("uint", 4, square, square)

# One block of compressed sound (BRR): a byte that says how to read it,
# with its end and loop bits set, then 16 samples, 4 bits each.
def square():
    data("uint", 1, 0xB3)
    data("uint", 4, 0x7777, 0x7777)
    data("uint", 4, 0x9999, 0x9999)
```

The program sets the registers of the chip that makes the sound (the DSP) and then waits. The sample is one block of the console's compressed format, BRR.

## 2. Turn it into source

`make_sound.py`:

```python
"""
Turn the bytes of the sound program into an array of glorp.

    python make_sound.py beep/out/ram.bin sound/sound.glorp
"""

import pathlib
import sys

START:int = 0x0200
"""
Where the program goes in sound RAM, and where it starts.
"""

END:int = 0x0319
"""
One past the last byte of the sample.
"""


def main() -> None:
    """
    Read sound RAM and write the module.
    """
    held:bytes = pathlib.Path(sys.argv[1]).read_bytes()[START:END]
    lines:list[str] = []

    for i in range(0, len(held), 8):
        row:list[str] = [f"0x{value:02X}" for value in held[i:i + 8]]
        lines.append("    " + ", ".join(row))

    pathlib.Path(sys.argv[2]).write_text(
        f"@constant()\nSOUND_LENGTH:UInt16 = {len(held)}\n" +
        f"@constant()\nSOUND:UInt8[{len(held)}] = [\n" +
        ",\n".join(lines) + "\n]\n",
        encoding="utf-8",
    )
    print(f"wrote {sys.argv[2]}: {len(held)} bytes")


# main guard
if (__name__ == "__main__"):
    main()
```

```powershell
glorp apply beep/project.yaml -o beep_out
python make_sound.py beep_out/ram.bin sound.glorp
```

```text
wrote sound.glorp: 281 bytes
```

## 3. Send it from the game

`project.yaml` is the [project of a new game](start-game.md#1-say-what-the-cartridge-is). `program.glorp`:

```glorp
from snes.entry import SnesEntry
from sound import SOUND, SOUND_LENGTH

def send_sound():
    # The sound processor's start-up program says AA BB when it is ready.
    while (apuio0 != 0xAA):
        pass

    while (apuio1 != 0xBB):
        pass

    # A block goes to 0x0200. CC on port 0 starts the transfer.
    apuio2 = 0x00
    apuio3 = 0x02
    apuio1 = 1
    apuio0 = 0xCC

    while (apuio0 != 0xCC):
        pass

    # Each byte goes on port 1, with its number on port 0, which the
    # sound processor gives back when it has taken the byte.
    for (i:UInt16 = 0; (i < SOUND_LENGTH); i = i + 1):
        apuio1 = SOUND[i]
        apuio0 = UInt8(i)

        while (apuio0 != UInt8(i)):
            pass

    # 0 on port 1 says to run from the address on ports 2 and 3.
    count:UInt16 = SOUND_LENGTH
    last:UInt8 = UInt8(count + 2)
    apuio2 = 0x00
    apuio3 = 0x02
    apuio1 = 0
    apuio0 = last

    while (apuio0 != last):
        pass

class Main(SnesEntry):
    @static
    def emulation_reset():
        send_sound()

        label stop
        goto stop
```

```powershell
glorp apply project.yaml -o out
```

The image is `out\rom.sfc`. [Add a header](start-game.md#4-add-a-header) and listen to it in an emulator.

`send_sound` speaks to the small program built into the sound processor, which receives bytes after a reset. Once your program runs, that one is gone, so this is done once.
