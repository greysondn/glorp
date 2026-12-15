# The machines glorp knows

glorp reads and writes data for three machines so far: the NES, the Super NES
and the Game Boy (with the Game Boy Color). This page says what is where, what
the three have in common, and what is not covered. The PlayStation's MIPS I,
which is the first back end, can be decoded, laid out and encoded
(`isa.mips_i`). The PlayStation has no machine package yet.

Everything here is about the *machines*. Facts about particular games live in
the `claude_game_notes` repo, laid out `CONSOLE/GAME/`; the hardware notes are
in `CONSOLE/0 - Console/`.

## Where things are

| What | NES | SNES | Game Boy / Color |
|---|---|---|---|
| Processor and its opcode table | `isa.mos6502` | `isa.w65816` | `isa.sm83` |
| Cartridge file or header | `nes.header` | `snes.header` | `gbc.header` |
| Address map | `nes.memory` | `snes.memory` | `gbc.memory` |
| Hardware registers | `nes.memory` | `snes.registers` | `gbc.memory` |
| Bank switching | `nes.mappers` | (the header's layout) | `gbc.mappers` |
| Tile format | `machine.tiles.NES_2BPP` | `SNES_2BPP`, `SNES_4BPP`, `SNES_8BPP` | `GB_2BPP` |
| Colour | none (a fixed 64 colour set) | `machine.color` | `machine.color` |

The shared pieces are in `glorp.machine`: `memory` (regions and mirrors, with
exclusive ends),
`tiles` (planar tile encode and decode) and `color` (15 bit colour).

Opcode tables are `glorp.isa.base.InstructionSet` objects: look an opcode up
with `operation(opcode)`, or an instruction with
`find(mnemonic, mode=...)` (6502 family) or `find(mnemonic, operands=...)`
(SM83). Each operation records its length, and its cycles where they are one
number.

## What the three have in common

- **A store into ROM space is not a store.** The NES and Game Boy cartridges
  switch banks when the CPU writes to addresses that look like ROM. Finding
  those writes is the first job of translating any banked game. A plain SNES
  board avoids it: its cartridge layout is fixed by the header and the ROM
  is just mapped, so there is nothing to find. (Boards with extra chips
  bank again.)
- **Tiles are bit planes.** All three keep 8 by 8 tiles as planes of bits,
  leftmost pixel in the top bit. The NES stores each plane whole; the Game
  Boy and SNES interleave a pair of planes row by row. That is the only
  difference, and `machine.tiles` handles all of them.
- **15 bit colour, on two of them.** The SNES and Game Boy Color store
  `0bbbbbgggggrrrrr`, little-endian. The NES has no colour store at all: an
  entry is an index into the television's fixed set.
- **Registers live at fixed addresses.** Every picture, sound and DMA
  operation is a read or write at a known address, which is why a translator
  can recognise them. glorp keeps the names.
- **The processors are relatives.** The 2A03 is a 6502; the 65816 is its
  descendant, which is why 6502 code copies nearly one to one. The SM83 is
  not related: translating it needs several 65816 instructions per original
  one.

## Sizes at a glance

| | NES | SNES | Game Boy | Game Boy Color |
|---|---|---|---|---|
| Work RAM | 2 KB | 128 KB | 8 KB | 32 KB (4 KB banks) |
| Video RAM | 2 KB (+ cartridge) | 64 KB | 8 KB | 16 KB (2 banks) |
| Sprites on screen | 64 (8 a line) | 128 (32 a line) | 40 (10 a line) | 40 (10 a line) |
| Colour | 54 usable, fixed | 256 entries of 15 bits | 4 shades | 8 + 8 palettes of 4 |
| Screen | 256 x 240 | 256 x 224 (or 239) | 160 x 144 | 160 x 144 |
| CPU clock | 1.79 MHz | 3.58 MHz (2.68 slow) | 4.19 MHz | 4.19 or 8.39 MHz |
| Sound | 5 channels | a sample player (SPC700) | 4 channels | 4 channels |

These are from the hardware documentation, not measured. Where this project
has measured something on a real game (cycles per frame, which registers a
game touches) it is in the game notes, not here.

## Not covered

- NES: the undocumented 6502 opcodes some games use; the Famicom Disk System;
  the mapper chips' own registers beyond the one-line summary in
  `nes.mappers`; palette colours.
- SNES: extra chips in the cartridge (SA-1, Super FX, DSP-1 and the like), the
  SPC700 sound CPU's instruction set, and ExHiROM address translation (the
  header is read, the addresses are not).
- Game Boy: the MBC6, MBC7, MMM01 and the other rare boards' registers
  (their cartridge types are named, nothing more); the SM83's cycle counts
  at double speed.
- The 65816 is assembled and disassembled through the one middle, and so
  far only for LoROM (`snes.platform`). HiROM and ExHiROM are refused, and a
  patched cartridge's checksum is not put right. The 6502 and the SM83 have
  tables and no back end.

## Notes on the data

- **The Game Boy logo is not stored.** The 48 bytes at 0x0104 are Nintendo's
  graphic, and the boot code compares them with its own copy. A header
  builder takes them as an argument; take them from a cartridge you own.
- **6502 BRK is one byte in the table** (as assemblers write it), though the
  processor skips the byte after it. The 65816's BRK, COP and WDM are two
  bytes: the second is a signature byte the handler can read.
- **The SM83 has 11 holes**: D3, DB, DD, E3, E4, EB, EC, ED, F4, FC, FD. It
  locks up on them. CB is a prefix, so the table has 244 first-page opcodes
  and 256 on the CB page, listed as 0xCB00 plus the byte.
- **65816 immediates** that follow a width flag (`LDA #`, `LDX #`) are one
  byte longer when the flag is clear. The table gives the short length;
  `InstructionSet.length_of(opcode, wide_operand=True)` gives the long one.

## Adding a machine

1. Add an opcode table under `glorp.isa`, as an `InstructionSet`.
2. Add a package for the machine with `header`, `memory` and (if it has bank
   switching) `mappers`, following the others' names.
3. Express its address map as `machine.memory.MemoryRegion`s if it is flat,
   or with translation functions if it has banks (like the SNES).
4. Put hardware names and addresses in dicts, one per chip, and test that no
   two names share an address.
5. Check what you wrote against a real image you own, and put only built
   data in the tests.
