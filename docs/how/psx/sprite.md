---
description: Draw a small textured rectangle on the PlayStation from portable code.
---

# Draw a sprite

On the PlayStation a sprite is a textured rectangle that the GPU draws: copy the pixels to a spare part of video memory, then ask for a rectangle that shows them. Glorp has no sprite routine. You write the GPU's command words, which are from the hardware documentation. None of this has been run on a console or an emulator.

`sprite.glorp` draws an 8 by 8 red square with a clear middle. It keeps the pixels at x 640, y 0 of video memory, which your game may be using.

```glorp
from psx.bits import CHCR_START, GPUSTAT_READY_COMMAND

# 8 by 8 pixels of 15 bits, two to a word: a red square with a clear middle.
@constant()
SHAPE:UInt32[32] = [
    0x001F001F, 0x001F001F, 0x001F001F, 0x001F001F,
    0x001F001F, 0x001F001F, 0x001F001F, 0x001F001F,
    0x001F001F, 0x00000000, 0x00000000, 0x001F001F,
    0x001F001F, 0x00000000, 0x00000000, 0x001F001F,
    0x001F001F, 0x00000000, 0x00000000, 0x001F001F,
    0x001F001F, 0x00000000, 0x00000000, 0x001F001F,
    0x001F001F, 0x001F001F, 0x001F001F, 0x001F001F,
    0x001F001F, 0x001F001F, 0x001F001F, 0x001F001F
]

def wait_for_gpu():
    while ((dma_gpu_chcr & CHCR_START) != 0):
        pass

    while ((gpustat & GPUSTAT_READY_COMMAND) == 0):
        pass

def take_third():
    wait_for_gpu()

    # Copy the pixels to video memory at x 640, y 0.
    gp0 = 0xA0000000
    gp0 = 0x00000280
    gp0 = 0x00080008

    for (i:UInt16 = 0; (i < 32); i = i + 1):
        gp0 = SHAPE[i]

    gp0 = 0x01000000

    # Texture page at x 640, 15 bit colour, then a textured 8 by 8 rectangle
    # at x 32, y 48.
    gp0 = 0xE100010A
    wait_for_gpu()
    gp0 = 0x65000000
    gp0 = 0x00300020
    gp0 = 0x00000000
    gp0 = 0x00080008
```

`sprite.yaml`, on [Lift a variable](lift-variable.md):

```yaml
include: [glorp:psx/map.yaml, game.yaml]
bodies:
    -   file: sprite.glorp
patches:
    -   name: draw a square
        what: main::take_third
        to: sprite::take_third
```

```powershell
glorp apply sprite.yaml -g GAME.EXE -o out
```

```text
applied: sprite: place sprite.SHAPE (usa), in free space graded certain
applied: sprite: place sprite.wait_for_gpu (usa), in free space graded certain
applied: sprite: draw a square (usa), in free space graded certain
wrote out
```

The position is relative to the drawing offset the game last set, and the texture page setting replaces the game's until it sets its own again. A rectangle drawn before the game clears the screen is never seen, so call this after the game's own drawing. To make pixels from an image file, see [Add a picture](picture.md).
