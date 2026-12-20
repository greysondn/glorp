---
description: What a translated NES game runs on.
---

# The NES runtime

A translated NES program runs on the Super NES in the 65816's emulation mode,
with each access to NES hardware turned into a call to a shim. The runtime is
`glorp:nes_snes/map.yaml`, which a project includes. The rule that finds the
accesses is in `glorp.nes.shims`, and is applied from Python (see
[Translating between processors](../../internals/translation.md)).

## Layout

The project makes a HiROM image named `rom` of 128 KB.

| Where | Holds |
|---|---|
| Bank 0xC0 | the boot, two interrupt stubs, the header and the vectors |
| 0xC02000 | the sound driver's blocks, if the program has one |
| 0xC10000, 0xC12000 | the pattern tables as the SNES draws them (`glorp.nes.tiles`): backgrounds 8 KB, sprites 16 KB |
| Bank 0xC1, lower half | the shims |
| 0xC1C000 | a 16 KB program, which bank 0x01 shows at the NES's own addresses |

The program runs with the data bank 0x01. The boot copies the program's three
vectors into work RAM and jumps through them. The shims keep their state from
0x0800 of work RAM, where the NES only has mirrors.

## What is shimmed

| NES | On the Super NES |
|---|---|
| PPUCTRL, PPUMASK, PPUSCROLL, PPUADDR | stores |
| PPUSTATUS | `lda`, `ldx`, `ldy`, `bit` |
| PPUDATA | stores |
| OAMDMA, OAMADDR | stores. OAMADDR is taken and not used |
| Controllers | read from the SNES's automatic read. A or X is A, B or Y is B |
| Sound registers | each store is queued and sent to a driver on the SPC700, one write when the chip has answered the last |

An access that has no shim is refused by the translator. Only accesses that
name a register's address outright are seen, not ones through a pointer or a
register.

## The picture

- BG1 is mode 0. The two pattern tables are at video RAM words 0 and 0x1000,
  and the 64 by 32 tilemap is at 0x1800, with the two nametables side by side.
- Writes to pattern tables are ignored, as the program's graphics are ROM.
- The palette goes through a 64 color table into the SNES's color memory.
- Sprites are converted into a table that is sent by DMA at the start of each
  vertical blank. The conversion runs at the end of the program's interrupt,
  so a sprite page sent in one interrupt is on screen one frame later than on
  the NES.
- The sprite 0 hit is worked out from the SNES's beam, at the sprite's first
  row, and reported 3 lines early. After it, a horizontal scroll write takes
  effect at the end of the line.

## Limits

- Vertical mirroring only.
- 8 by 8 sprites only.
- A 16 KB program only. A 32 KB one leaves no room for the shims.
- No reads of PPUDATA and no writes to OAMDATA.
- The sprite 0 hit ignores where the sprite's pixels meet the background's.
- The header's checksum is not filled in.
