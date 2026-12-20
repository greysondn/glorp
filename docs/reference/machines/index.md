---
description: What glorp knows about each machine.
---

# Machines

Glorp knows the PlayStation, the NES, the Super NES and the Game Boy (with the
Game Boy Color). This page says what is where on each, what the three
cartridge machines (NES, Super NES and Game Boy) have in common and what is not
covered. The PlayStation's processor is [MIPS I](../../internals/mips.md).

Everything here is about the *machines*. Facts about particular games live in
the `claude_game_notes` repo, laid out `CONSOLE/GAME/`; the hardware notes are
in `CONSOLE/0 - Console/`.

| Machine | Read from | Built for |
|---|---|---|
| PlayStation | yes | yes |
| Super NES and its sound processor (SPC700) | yes | yes |
| NES | yes | no |
| Game Boy | yes | no |

A translated NES or Game Boy program is built for the Super NES.

## Where things are

| What | NES | SNES | Game Boy / Color | PlayStation |
|---|---|---|---|---|
| Processor and its opcode table | `isa.mos6502` | `isa.w65816` | `isa.sm83` | `isa.mips_i` |
| Cartridge or executable header | `nes.header` | `snes.header` | `gbc.header` | `psx.platform` (PS-X EXE) |
| Address map | `nes.memory` | `snes.memory` | `gbc.memory` | `psx.platform` |
| Hardware registers | `nes.memory` | `snes.registers` | `gbc.memory` | `psx.registers` |
| Bank switching | `nes.mappers` | (the header's layout) | `gbc.mappers` | none (overlays are [banks in the map](../files/projects.md#addresses-in-a-file)) |
| Tile format | `machine.tiles.NES_2BPP` | `SNES_2BPP`, `SNES_4BPP`, `SNES_8BPP` | `GB_2BPP` | none |
| Color | none (a fixed set) | `machine.color` | `machine.color` | `machine.color` (15 bit) |

The shared pieces are in `glorp.machine`: `memory` (regions and mirrors, with
exclusive ends), `tiles` (planar tile encode and decode) and `color` (15 bit
color).

Opcode tables are `glorp.isa.base.InstructionSet` objects: look an opcode up
with `operation(opcode)`, or an instruction with `find(mnemonic, mode=...)`
(6502 family) or `find(mnemonic, operands=...)` (SM83).

## What the three have in common

- **A store into ROM space is not a store.** The NES and Game Boy cartridges
  switch banks when the CPU writes to addresses that look like ROM. Finding
  those writes is the first job of translating any banked game. A plain SNES
  board avoids it: its cartridge layout is fixed by the header and the ROM is
  just mapped. (Boards with extra chips bank again.)
- **Tiles are bit planes.** All three keep 8 by 8 tiles as planes of bits,
  leftmost pixel in the top bit. The NES stores each plane whole. The Game Boy
  and SNES interleave a pair of planes row by row. `machine.tiles` handles
  both.
- **15 bit color, on two of them.** The SNES and Game Boy Color store
  `0bbbbbgggggrrrrr`, little-endian. The NES has no color store at all: an
  entry is an index into the television's fixed set.
- **Registers live at fixed addresses.** Every picture, sound and DMA operation
  is a read or write at a known address, which is why a translator can
  recognise them. Glorp keeps the names.
- **The processors are relatives.** The 2A03 is a 6502, and the 65816 is its
  descendant, so 6502 code copies nearly one to one. The SM83 is not related:
  translating it needs several 65816 instructions per original one.

## Sizes at a glance

| | NES | SNES | Game Boy | Game Boy Color | PlayStation |
|---|---|---|---|---|---|
| Work RAM | 2 KB | 128 KB | 8 KB | 32 KB (4 KB banks) | 2 MB, and 1 KB scratchpad |
| Video RAM | 2 KB (+ cartridge) | 64 KB | 8 KB | 16 KB (2 banks) | 1 MB |
| Sprites on screen | 64 (8 a line) | 128 (32 a line) | 40 (10 a line) | 40 (10 a line) | no sprite table: the GPU draws what it is sent |
| Color | 54 usable, fixed | 256 entries of 15 bits | 4 shades | 8 + 8 palettes of 4 | 15 bit, or palettes of 16 or 256; a 24 bit display mode |
| Screen | 256 x 240 | 256 x 224 (or 239) | 160 x 144 | 160 x 144 | 256 to 640 wide, 240 or 480 tall (NTSC) |
| CPU clock | 1.79 MHz | 3.58 MHz (2.68 slow) | 4.19 MHz | 4.19 or 8.39 MHz | 33.87 MHz |
| Sound | 5 channels | a sample player (SPC700) | 4 channels | 4 channels | 24 sampled voices, 512 KB sound RAM |

These are from the hardware documentation, not measured.

## Game Boy on the Super NES

`glorp.gbc` translates SM83 code to the 65816 and makes a HiROM image that runs
it. It is used from Python: `glorp.gbc.to_snes.rules()` gives the translation
rules and `glorp.gbc.build.image` makes the image. See
[Translating between processors](../../internals/translation.md).

| Part of the Game Boy | On the Super NES |
|---|---|
| `a` | the accumulator, 8 bits |
| `b`, `c`, `d`, `e`, `h`, `l` | direct page bytes |
| Z and C flags | the 65816's own. N and H are not kept |
| Work and high RAM, OAM | bank 0x7E, at the same offsets |
| Video RAM | a copy in bank 0x7E, with changed pages sent by DMA each vertical blank |
| The 160 by 144 picture | centered and unscaled, with a border round it |
| Background and window | BG1 and BG2 |
| Sprites | the SNES's sprites, one frame behind |
| Sound registers | queued and sent to a driver on the SPC700 |
| The cartridge | the ROM file as it is, from bank 0xC2. Its RAM is in SNES bank 0x20 and up |
| `jp hl` | a jump through a routine that knows the places the program jumps to |

What a program will run into:

- `sp` cannot be used as a value.
- The Game Boy's own interrupts are not delivered, and `ei`, `di`, `halt` and
  `reti` are not translated.
- Nothing counts the timer or moves the serial link, so a wait for either does
  not end.
- The Color's registers have no routines. Using one is a build error.
- A computed jump to a place nobody listed, or an access to an unlisted
  address, stops the program.
- The translated program and its routines have to fit in one bank.

## Not covered

- NES: the undocumented 6502 opcodes some games use; the Famicom Disk System;
  the mapper chips' own registers beyond the one-line summary in `nes.mappers`;
  palette colors.
- SNES: extra chips in the cartridge (SA-1, Super FX, DSP-1 and the like), and
  ExHiROM address translation (the header is read, the addresses are not).
  A patched cartridge's checksum is not put right.
- Game Boy: the MBC6, MBC7, MMM01 and the other rare boards' registers (their
  cartridge types are named, nothing more); the SM83's cycle counts at double
  speed.

## Notes on the data

- **The Game Boy logo is not stored.** The 48 bytes at 0x0104 are Nintendo's
  graphic, and the boot code compares them with its own copy. A header builder
  takes them as an argument; take them from a cartridge you own.
- **6502 BRK is one byte in the table** (as assemblers write it), though the
  processor skips the byte after it. The 65816's BRK, COP and WDM are two
  bytes: the second is a signature byte the handler can read.
- **The SM83 has 11 holes**: D3, DB, DD, E3, E4, EB, EC, ED, F4, FC, FD. It
  locks up on them. CB is a prefix, so the table has 244 first-page opcodes and
  256 on the CB page, listed as 0xCB00 plus the byte.
- **65816 immediates** that follow a width flag (`LDA #`, `LDX #`) are one byte
  longer when the flag is clear. The table gives the short length;
  `InstructionSet.length_of(opcode, wide_operand=True)` gives the long one.

## Adding a machine

1. Add an opcode table under `glorp.isa`, as an `InstructionSet`.
2. Add a package for the machine with `header`, `memory` and (if it has bank
   switching) `mappers`, following the others' names.
3. Express its address map as `machine.memory.MemoryRegion`s if it is flat, or
   with translation functions if it has banks (like the SNES).
4. Put hardware names and addresses in dicts, one per chip, and test that no
   two names share an address.
5. Check what you wrote against a real image you own, and put only built data
   in the tests.
