---
description: Play a sound that a PlayStation game has already loaded, from portable code.
---

# Play a sound

The SPU (the sound processor) plays samples from its own memory on 24 voices. Glorp names its registers. It has no sound routines, encodes no samples and loads none. From portable code you can start a voice on a sample that is already there.

If the game has a function that plays its effects, [call that](use-function.md) instead. It knows which voices are free.

## 1. Find a sample

In an emulator's debugger, watch a voice's `start` register while the game plays the sound you want, or find where the game keeps that number. It is the sample's address in sound memory divided by 8.

## 2. Start a voice

`sound.yaml` builds on [Lift a variable](lift-variable.md). Here the number is kept at a made-up address:

```yaml
include: [game.yaml]
variables:
    -   {name: jingle, namespace: main, address: 0x80020042, length: 2, format: uint}
bodies:
    -   file: sound.glorp
patches:
    -   name: play the jingle
        what: main::take_third
        to: sound::take_third
```

`sound.glorp`:

```glorp
import main

def take_third():
    voice23_volume_left = 0x3FFF
    voice23_volume_right = 0x3FFF
    voice23_rate = 0x1000
    voice23_start = main.jingle
    voice23_adsr_low = 0x000F
    voice23_adsr_high = 0x0000
    # Voices 16 to 23 are in the high key on register. Voice 23 is bit 7.
    spu_key_on_high = 0x0080
```

```powershell
glorp apply sound.yaml -g GAME.EXE -o out
```

```text
applied: sound: play the jingle (usa), in free space graded certain
wrote out
```

A `rate` of `0x1000` is 44100 Hz. The `adsr` values shape the volume over time. These and the key on follow the hardware documentation, and have not been run on a console or an emulator. A game may take voice 23 for itself.
