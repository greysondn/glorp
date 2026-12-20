---
description: What a translated NES game runs on.
---

# The NES runtime

### NES runtime: the sprites and the interrupt (step 9)

The SNES's sprite table (544 bytes, `nes_snes_oam` at 0x0C00 in work RAM) is
sent to the SNES by DMA at the start of each vertical blank, because writing
it a byte at a time outlasts the blank. An OAMDMA only notes its page and
reads sprite 0's Y byte from it for the hit. The converting, of 64 sprites
into the table (the SNES's Y is the NES's plus 1, or 0xF0 from 0xEF; the 64
sprites the NES has not are below the picture, set at boot), is done at the
end of the program's interrupt: `nes_nmi` pushes a frame that makes the
program's `rti` return to `nes_nmi_tail`, which converts and returns to what
was interrupted. So a page DMA'd in one interrupt is on the screen one
frame later than on the NES. A program that writes sprites between its DMA
and the end of its interrupt is read as it is at the end. The tail is at
0xC1A000 and `nes_nmi` pushes its address as a constant (`NMI_TAIL`).
The shims' scratch in work RAM is shared by the interrupt and the main
program, as snesai's was.


## NES runtime: the sprite conversion is table-driven (2026-12-17)

The conversion at the end of the interrupt (`nes_oam_convert`) used to take
about 60 lines of the SNES's 262, so on a busy frame it was still running when
the next vertical blank came: the interrupt then sent a table of which the last
sprites were stale, and ran the program's handler with the direct page at the
conversion's. It now keeps one index for both the page and the table, takes the
attribute byte through a 256-byte table (`nes_oam_attributes`, with the
sprite-table bit or'd in), and for a sprite below the picture writes only its
line (a sprite on the SNES at 0xF0 is not seen whatever else is in its four
bytes). Excitebike's race frames, which had a few sprites wrong in the last
rows of the table, are now equal sprite by sprite for 1,439 of 1,439 frames.
