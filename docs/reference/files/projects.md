---
description: The project file, its addresses, images and names.
---

# Projects and images

## A project

```yaml
include:
    - game.yaml
sources:
    - src                      # where modules are found; left out, this file's folder
bodies:
    -   file: src/better.glorp # a module the build starts from
```

Paths are from the file they are written in. What is included is read
first, and once. A name defined twice is an error.

- An include that starts `glorp:` names a file that ships with glorp, in
  its `runtime` folder: `glorp:nes_snes/map.yaml`. That folder is always a
  source root, so its modules are named from it (`nes_snes.shims`). Built
  M7b, step 6.

- A file of bodies is a module, named by its path under the source root it
  is in: `src/nes/apu_tables.glorp` is `nes.apu_tables`. A file under no
  root, or one module name under two roots, is an error.
- `bodies` names the modules a build starts from. What they import comes
  with them, so it is not listed.
- `namespace` on a file of bodies is an error that says to move the file:
  its path is its name. (Decided 2026-12-16, the owner, and built.)

### Addresses in a file

An `address` is written as a disassembler or an emulator shows it (see
[The one address type](../../why/addresses.md#the-one-address-type)). Nearly every entry needs nothing more.
An entry may add `space` (or the map's older `domain`) when it is not on the
main bus, and `bank` when it is in an overlay or a switched bank. Banks are
declared once, in `meta`. An address where overlays load has to say its
bank, as glorp will not guess:

```yaml
meta:
    banks:
        -   name: title
            start: 0x80100000
            end: 0x80104000
            loaded_from:
                space: OVERLAY.BIN
                start: 0x20000
```

## Images

A project may name its images, when it has more than one cartridge or
executable with the same addresses, such as a source copied from and a
target built into (built for the SNES). Each image is a bank of its own,
and its name is the bank its addresses say:

```yaml
meta:
    images:
        -   name: source
            file: main                # a file's key in versions
        -   name: target
            made: {size: 0x400000, fill: 0xFF, layout: HiROM}
    regions:
        rom:
            free:
                -   {start: 0xC10000, end: 0xC20000, bank: target,
                     grade: certain, evidence: it is made empty}
functions:
    -   {name: main, address: 0x808000, bank: source, length: 0x100}
```

- An image is a file of the release (`file`) or is made (`made`): `size`
  bytes of `fill` (0 when not said), wired as `layout` (`LoROM` or
  `HiROM`). A made image has no header, so it says its layout; a file's
  header says its own.
- Each image's addresses are read with its own layout, so `0x008000` is
  `0x808000` in a LoROM image and `0xC08000` in a HiROM one.
- An address where an image loads has to say `bank:` with the image's name,
  and what names an image has to be in what it loads. RAM says no image.
- Free space in a made image is declared in the map like any other.
- A build run from Python gives a made image back as runs (see [A build run from Python](../python.md)). The command writes it into the folder, named
  for the image ([A new image](../../how/apply.md#a-new-image)).
- A release of no files (`versions: {built: {files: {}}}`) is all made: it
  is the release when no file of the project is given. A program built from
  nothing is such a project.
- An image may be another machine's: its `platform` names the machine its
  file is for, as meta's `platform` does, and meta's is the machine the
  build is for. That image's addresses are read and its file is placed as
  its own machine does (built M7a, 2026-12-16):

  ```yaml
  meta:
      platform: snes                # the target
      images:
          -   name: sound
              file: sound
              platform: snes_apu    # a source of another machine
          -   name: target
              made: {size: 0x10000, fill: 0xFF, layout: HiROM}
  ```

  Its data may be named and copied into the target. Its functions and
  annotations are set apart from the build's own (the project's
  `source_functions` and `source_annotations`): its code is followed with
  its own processor (`Project.source_code`), from its header's entries,
  its functions and what its jump tables hold, and is translated, never
  patched where it is, so a function there that is replaced or copied is
  refused. A machine glorp has not got is refused by name.
- The NES (`platform: nes`) is such a machine, and only that: a build is
  never for it. Its addresses fold work RAM and the picture registers'
  mirrors into one spelling; an iNES file of NROM (mapper 0) places its
  program at 0x8000, one bank showing twice, and its three vectors are
  entries. A board that switches banks is refused by its number. Its
  processor is read through the 65816's back end (`glorp.isa.mos6502`):
  the same opcodes and bytes, its own cycles, and a `jmp` through a
  pointer on a page's last byte is a broken rule, as the 65816 reads it
  otherwise. Built M7b, step 4.
- The SM83 (`glorp.isa.sm83`) is read, not written: `Reader` decodes,
  follows, and tells effects and cycles for all 500 opcodes (built M7c,
  step 9a; the Game Boy platform, below, says what is switched in at 0x4000). It is a package now: `table` (the opcodes), `reader` and
  `effects`. Operands are written as the top of `reader.py` lists. The
  conditions of jr, jp, call and ret are `if_nz()`, `if_z()`, `if_nc()` and
  `if_c()`, since `c` is also a register. A call and an rst come back; a
  `jp hl` goes where a register says. Effects name `a` to `l`, `sp`, the
  flags `f.z`, `f.n`, `f.h` and `f.c`, and `ime`; a pair is its halves, so a
  write to `l` and a read of `hl` meet; a flag an instruction leaves alone is
  neither read nor written; a conditional call or return has a stack of
  None. They are tested against a model of the processor written for
  the tests from the opcode's bits (`tests/glorp/sm83_model.py`), on random
  states: whatever changes is in the writes, whatever changes what it does is
  in the reads, and memory and the stack are as said.
- The Game Boy (`platform: gb`, `glorp.gbc.platform`) is read from, never
  built for (M7c, step 9b). A cartridge is a run of 16 KB ROM banks in the
  file, whatever the board, so no board is refused; a file whose header
  checksum is wrong says nothing. An address in ROM is a bank and the number
  on the bus, as every machine's is here, and the bank is named
  `image:number`: bank 3 of the image `game` is `game:3`, and the fixed bank
  is `game:0`. Bank 0 shows at 0x0000 to 0x3FFF always (whatever bank is said
  for an address there is folded to `game:0`), any other at 0x4000 to 0x7FFF;
  from 0x8000 up nothing is switched, so an address has no bank, and echo RAM
  is one spelling with work RAM. A map says a bank as `bank: 'game:3'`; the
  image of a bank is what is before the last colon (`glorp.address.image_of`),
  and the project finds the machine, the source functions and the checks by
  it. The entry point (0x0100) and each interrupt vector whose first byte is
  not 0xFF are entries. Code in a switched bank stays in it, a call to
  0x0000 to 0x3FFF is the fixed bank, and a jump from the fixed bank into
  0x4000 and up is in the bank the state says: `entry_state: {rom_bank: 2}`
  on the function, or an `assume` (`rom_bank(2)`), or a store to the board's
  bank register that the code makes plain (`ld a,2` then `ld (0x2000),a`,
  or through hl, bc or de); said nothing, the target has no bank and is not
  followed. The platform tells the reader the board from the header's
  cartridge type and ROM size (`Reader.set_board`), and
  `glorp.gbc.mappers.select` says what each board's register takes (MBC1,
  MBC2, MBC3 and MBC5; a board of none switches nothing). The reader keeps
  constants in registers for that (`glorp.isa.sm83.tracking`): loads, copies,
  `xor a`, inc and dec; any other write forgets a register and a call forgets
  all of them but keeps the bank. A store whose address or byte is not
  known, or whose address a label hides, is not told from a store to RAM
  (the byte not known is, and leaves the bank not known); say the bank with
  an `assume`. The bank of an MBC1 board with over 32 banks needs its high
  register, which is not followed. `Reader.settled` is
  how the flow engine turns a target found by bytes alone into one the state
  settles; every processor has it, and only the SM83's changes anything.
- SM83 to 65816 rules are `glorp.gbc.to_snes.rules()` (built M7c, step 10a).
  Registers: a is A (8 bits, X and Y are scratch), b, c, d, e, h and l are
  direct page bytes (`OFFSETS`, each pair a word, low byte first), Z and C
  are native, n and h are not kept. A rule that spoils Z wraps itself in
  php and plp where Z is read afterwards. sub, sbc and cp leave the carry
  inverted on the 65816: it is flipped on the spot where read, and a sub or
  cp whose only reader is the next jr or jp on c or nc is one run that
  flips the jump instead. Jumps reach any distance (the opposite branch
  over a `jmp`, `jsr` or `rts`) and only to a name. Tested from many
  states against `tests/glorp/sm83_model.py` on the 65816 trace.
  Built the same way in 10b: push and pop (`pei` and two pulls on the
  65816's own stack, so a pushed byte is read only by its pop), every shift,
  rotate and swap, bit, res and set, cpl, scf, ccf and add hl. Where a rule
  has to spoil Z and Z is read, it puts it back from a scratch byte or the
  stack. Loads from an address, `ldh`, `jp hl` and `rst` came in step 11; `sp` as a value is not built.
  Memory (10a's rules reworked in 11a): `glorp.gbc.access` classes each
  address (wram, oam, unusable, hram and ie are bank 0x7E at the same
  offset, echo is the work RAM it shows, rom, vram and sram have a routine
  each, and each register has one of its own, named by the register). An
  exact access is classed when translated; through a pair it tests the high
  byte at run time and does a plain indirect access for 0xC0 to 0xFE, else
  calls `gb_read_hl` (or `bc`, `de`; `c` for 0xFF00 plus c). The routines
  are the program's, by name, and a name with none is an error at build.
  They take and give the byte in A and may spoil X and the flags, nothing
  else. After a call or a plp the registers are bytes (`emit.eight_bit`).
  Computed jumps (11b): `jp hl` is `jmp gb_jump_hl`, a routine
  `glorp.gbc.dispatch.dispatch_function` makes from the places a program
  is known to jump to (Game Boy address to the name of what it became): it
  compares hl with each, jumps with the flags and a as they were, and runs
  a `stp` for any other, so a jump nobody found stops and is seen. `rst n`
  is a call to `gb_rst_NN` by name, as the memory routines are.
  A source function bound to a native routine (`rules(natives)`, source
  name to routine name) is called or jumped to by the routine's name; the
  routine takes a in A and the other registers at `OFFSETS` in the direct
  page, with Z and C native. A jump into the middle of one is an error.
  The pad is `glorp.gbc.pad` (step 12a): `gb_write_joyp` keeps bits 4 and 5
  at 0x7E:0820, and `gb_read_joyp` waits for HVBJOY's read to end and makes
  P1's byte from JOY1L and JOY1H, a clear bit for a button down.
  Video RAM is `glorp.gbc.vram` (step 12b): a copy at 0x7E:8000 to 9FFF
  that `gb_write_vram` stores to and marks the 256 byte page of in the
  bytes at 0x7E:0840, and `gb_read_vram` reads.
  `gb_flush_tiles` (`glorp.gbc.flush`, step 12c) runs in the vertical
  blank and DMAs each marked page of tile data, as it is, to the SNES's
  video RAM at word 128 times the page's number, and clears the mark.
  `gb_flush_maps` sends the two maps to words 0x1000 and 0x1400. The tile
  number is the low byte; the high byte is 0, or with tiles numbered from
  0x8800 (the byte at 7E:0830 is 1) is 1 for a number below 0x80, which
  are tiles 0x100 and up at 0x9000.
  The picture's registers are `glorp.gbc.picture` (step 12e): kept at
  7E:0860 and up, and `gb_apply_picture` sets the SNES's from them in the
  vertical blank. The 160 by 144 picture is in the middle of the 256 by
  224, unscaled: BG1's scroll is SCX less 48 and SCY less 40.
  `gb_flush_sprite_tiles` sends the marked pages of the first 256 tiles
  again as sprite tiles at word 0x4000: a SNES sprite tile is 4 bits a
  pixel, so each is the Game Boy's 16 bytes and 16 of zero. It leaves the
  marks for `gb_flush_tiles`, so it runs first.
  Sprites are `glorp.gbc.sprites` (step 12g): `gb_build_sprites` turns
  OAM into the SNES's table at 7E:0A00 (an 8 by 16 sprite is two 8 by 8,
  the second in slot 40 plus the first's), `gb_flush_sprites` sends it,
  and the map entries are always priority 1 so that a sprite behind the
  background is priority 2.
  The border is hidden by `gb_setup_border` (`glorp.gbc.border`, step
  12h): window 1 inverted over BG1 and the sprites, 48 to 207 across, and
  channel 1's HDMA makes it empty above line 41 and below line 185.
  The window layer (step 12i): BG2 holds the window's map, scrolled to put
  its corner at WX less 7 and WY; `gb_build_window` makes window 2's edges
  each frame (left WX plus 41 from line WY plus 41, right 255), and BG1 is
  masked inside that window and BG2 outside it. A WX under 7 is not
  special-cased.
  `glorp.gbc.boot` (step 12j): `gb_boot(entry)` is the reset, `gb_nmi` the
  vertical blank, which runs the picture's routines in the order of
  `FRAME_ORDER` and keeps every register, and `gb_read_ly` reads LY from
  the SNES's line. No interrupt of the Game Boy's own is delivered yet.
  `glorp.gbc.cartridge` (step 12k): the ROM is in the SNES image as the
  file, so bank n is at file offset n times 0x4000, which is 0xC00000 plus
  it with the image at bank 0xC0; the board's registers are at 7E:08D0 and
  up; the cartridge's RAM is SNES bank 0x20 plus the RAM bank, from 0x6000.
  `glorp.gbc.pointer` (step 12l) makes the routines an access through hl,
  bc, de or c calls where the address is not work RAM: by the high byte it
  jumps to the ROM, video RAM or cartridge RAM routine, or by the low byte
  to the register's own, and an address nobody listed is a `stp`.
  `glorp.gbc.ioports` (step 12m) makes the rest of the registers' routines:
  the kept ones at their own address in bank 0x7E, DIV, STAT, and a write of
  DMA, which copies 160 bytes into OAM; `provided()` says which registers
  have routines. Sound, wave RAM and the Color's registers are not made yet,
  so an access to one fails where the program is built.
- `glorp.gbc.sound` makes the routines for the Game Boy's sound registers
  (0xFF10 to 0xFF3F): `gb_write_<name>` queues (low byte, value) in a ring
  (`REGISTERS`, `VALUES`, indices in `STATE`) and keeps the value for
  `gb_read_<name>`, which sets the bits the hardware reads as 1.
  `gb_irq` is the pump that sends the ring to the sound chip's ports.
  `glorp.gbc.upload` sends the driver at boot from a table of blocks (7-byte
  rows, a size-0 row, then the entry).
  `glorp.gbc.build.image` makes the HiROM image: code bank 0xC0, driver bank
  0xC1, the cartridge file from bank 0xC2, a header and the vectors.
- `glorp.gbc.runtime` collects every routine the Game Boy's machine needs
  (`all_functions(entry, board, base)`) and lays them out end to end in one
  bank (`place`), each with the facts it is entered with (`entry_facts`).
- `tests/glorp/gbc/console.py` runs a translated Game Boy program on the
  65816 trace with the SNES's video RAM, palette, sprite table and channel 0
  DMA modelled, delivers the vertical blank between instructions, and counts
  instructions per routine (`profile`, `nmi_profile`).
  `Reader.leaves` tells liveness that a conditional return or a jump to a
  place that is no label of the function may leave it.
- A translated NES program runs on the SNES with what
  `glorp:nes_snes/map.yaml` holds (built M7b, step 6). The project makes a
  HiROM image named `rom` of 128 KB, and lays a 16 KB program out at
  0xC1C000, where bank 0x01 shows it at the NES's own addresses with work
  RAM and the registers below. The program runs in emulation mode with the
  data bank 0x01. Bank 0xC0 holds the boot, two interrupt stubs, a header
  and the vectors; the boot copies the program's three vectors into work
  RAM and jumps through them, so it names no address of the program. The
  shims are in the lower half of bank 0xC1, their state at 0x0800-0x081F
  of work RAM (where the NES has mirrors). `glorp.nes.shims` gives the
  site rule every NES register as a place, at each mirror, and names the
  shim for each access by register, instruction and mode, or none, which
  the translator refuses. Shimmed so far: PPUCTRL, PPUMASK, PPUSTATUS
  (lda, ldx, ldy, bit), PPUSCROLL, PPUADDR, and the pads, latched from the
  SNES's auto read on the strobe's fall (A or X is A, B or Y is B), and
  (step 6b) PPUDATA's stores, OAMDMA, and OAMADDR (taken, not used). The
  picture: BG1 is mode 0 with the NES's two pattern tables at words 0 and
  0x1000 (PPUCTRL bit 4 picks), its 64 by 32 tilemap at word 0x1800 (the
  two nametables side by side, the other two their mirrors, as vertical
  mirroring has them; horizontal mirroring is not made), a tile written
  to the low byte of its word and an attribute to the palette bits of the
  16 words it covers, the palette through a 64 colour table into CGRAM
  (backgrounds at entries 0-15, sprites at 0x80, 16 to a palette) and a
  write to a pattern table ignored, as the program's CHR is ROM. Sprites:
  8 by 8 only (PPUCTRL bit 5 is not read), their tables at word 0x4000
  and 0x5000 (bit 3 picks, in each sprite's bit 0), and the DMA of a page
  from work RAM pages 0-7 is converted into the SNES's OAM, from a copy at
  0x0900-0x09FF. The project puts the program's pattern tables, made as the SNES
  draws them by `glorp.nes.tiles` (`background`, 8 KB, and `sprites`,
  16 KB), at 0xC10000 (`nes_bg_tiles`) and 0xC12000 (`nes_sprite_tiles`);
  boot sends them to the VRAM by DMA. Sound (step 7a): every sound register's store
  (and `sta` indexed, and a write to 0x4017) queues its register and value
  in a ring of 256 at work RAM 0x0A00 and 0x0B00 and turns the SNES's
  H-IRQ on; the IRQ sends one write when the chip has answered the last,
  never waits, and turns itself off when the ring is empty (a brk, which
  the timer's flag tells apart, goes to the program's IRQ). The driver:
  boot uploads it over the chip's boot ROM protocol from `nes_spc_blocks`
  at 0xC02000 (rows of source 3 bytes, chip address 2, size 2, ended by a
  size of 0; zeros upload nothing) and starts it at `nes_spc_entry`
  (0xC02040). Their writes to the chip are the NES driver's own protocol:
  register, value, counter. The shims for the registers are written by
  `tools/make_nes_apu.py`. The sprite 0 hit (step 8): worked out from the SNES's beam, at the
  sprite's first row (Y + 2 on the SNES), when the sprites and the
  background are both shown, reported 3 lines early (a program's writes after
  it take that long) and kept through the blank. Mid-picture, the control
  and X scroll writes only wait, and the Y write applies the horizontal
  scroll at the end of the hit's line (or of the beam's own line when no hit
  was seen): the NES takes only X mid-picture, at the line's end. Shims keep
  their scratch in work RAM that an NMI in the middle of one would spoil. Not
  yet: the hit's dot and where the sprite's pixels meet the background's
  (it is taken at the first row), the raster waits as a program's own
  loops count them
  PPUSTATUS, reads of PPUDATA and writes to OAMDATA, 8 by 16 sprites, and
  the header's checksum. A 32 KB program has no room for the shims there, and a
  program that names its registers in the map, not by number, is not seen
  by the site rule: both are open.
- The SNES's sound processor is a platform of its own, `snes_apu`: its
  space is `apu`, sound RAM, and a made image of it says `layout: ram` and
  is at most 64 KB. A program for it is built into made sound RAM, for the
  main processor's code to copy in.

## Names from another tool

A file may import plain files of names, one name to a line:

```yaml
imports:
    - api.txt
```

```text
# name          address     image (where an image loads it)
api.hook_slot   0xC10000    target
api.work        0x7E0200
```

A name is written as in source (`api.hook_slot`, or `api::hook_slot`) and
is bound once, like the map's own. Addresses are hex with `0x`.
