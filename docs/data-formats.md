# Data formats

What the data files hold and why. The reasons for the design are in
[design.md](design.md); this page is about the files. `glorp.loader` and
`glorp.project` read them. Of what is below, `workspaces`,
`machine_specific` and the `register` and `timing` annotations are accepted
and not yet used, and `no_return` is only taken as an entry. `entry_state`
is used on the 65816, where it may say `m`, `x`, `e`, `db` and `dp`, at a
function's start or inside one. `args`, `returns` and `convention` are used
by portable bodies
alone, so what is in an argument is checked when a body needs its type.
The function action `copy` is accepted and not built: a copied function
has no name in source.

Every file has the same shape, whichever layers are in it, and any of them
can be a project.

There are three kinds of file content, and they are different layers of one
thing:

| Layer | Says | Example |
|---|---|---|
| Map | what exists, where, how to read it | a lives counter at an address |
| Bodies | what code does | a function written in the Pythonic subset |
| Plan | what to do | set this to that, when this holds |

The map describes. The plan prescribes, by naming things in the map. Bodies
are code and are never in either file.

## Header

A file begins with a `meta` block saying which game and machine it is for.

```yaml
meta:
    game: <name>
    platform: <machine>
    versions:
        usa:
            files:
                main: <SHA-1 of the whole file, 40 hex digits>
                OVERLAY.BIN: <SHA-1 of that file>
    load_extra:
        - <processor>
        - <middleware or BIOS entries to load>
    workspaces:
        ram:
            mainram: true
        rom: false
    regions:
        mainram:
            labeled:
                - name: <what is there>
                  start: 0x00000
                  end: 0x10000
            free:
                - start: 0x60000
                  end: 0x70000
                  grade: unreached
                  evidence: <how that is known>
    defaults:
        byte_order: little
        format: hex
```

- `versions` is the game's releases. A file's key is what a bank's
  `loaded_from` calls it, and is not a file name. `glorp identify` prints
  the line to paste.
- `grade` is `doubtful`, `unobserved`, `unreached` or `certain` (see
  design.md, "How sure free space is"). None is `doubtful`.
- `load_extra` names further sets of definitions to bring in: a processor's
  conventions, a middleware library's functions, a BIOS.
- A `free` stretch with `ram: true` is memory for the variables that source
  declares. Code is not put there.
- `workspaces` are the places memory lives in (RAM, ROM). `regions` split
  one into stretches. **`labeled`** regions are known to hold something and
  **`free`** regions may be written over. An `end` is exclusive, one past
  the last address, and must come after its `start`.
- The map's own `domain` (for example `MainRAM`) is an older spelling of
  `space`, and both are accepted.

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
design.md, "The one address type"). Nearly every entry needs nothing more.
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

### Images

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
- A build run from Python gives a made image back as runs (see design.md,
  "A build run from Python"). The command writes it into the folder, named
  for the image (command.md, "A new image").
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
  step 9a; no Game Boy platform yet, so what is switched in at 0x4000 is
  not yet said). It is a package now: `table` (the opcodes), `reader` and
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
  stack. Not yet: loads from an address, ldh, `jp hl`, rst, sp as a value.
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

### Names from another tool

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

## Variables

The map keeps the format already in use. The parts glorp reads are:

| Field | Meaning |
|---|---|
| `name` | what the variable is called |
| `address` | where it is |
| `length` | how many bytes |
| `format` | how to read it: `uint`, `int`, `bytes`, a colour format, ... |
| `byte_order` | `little` or `big` |
| `description` | what it is for (to be filled in; Archipelago needs it too) |
| `values` | optional names for particular values |
| `guards` | when it may be read or written |
| `type` | the struct it is an instance of, as `module::Struct`. The length must be the struct's size, and `my_variable.field` in source is its address plus the field's offset. Or an array, `UInt8[7]`, `UInt16[3][2]` or `UInt16[]` (an integer, `Bool`, `Char` or fixed-point element, then its lengths; the first may be left out and is worked out from `length`): the lengths must make `length`, and `my_variable[3]` in source is its address plus 3 elements, an index past the end failing the build. An array of structs is `type: module::Struct[4]`: its length must be the lengths times the struct's size, and `my_variable[2].field` is the element's address plus the field's offset (an array field of it is indexed in turn, `my_variable[2].table[1]`) A range for the variables source declares is an array written `Annotated(UInt8[256], "zero_page")`. |

`symbol` gives the name in source where the one worked out will not do
(see design.md, "Names"). `versions` is how releases differ: what is under
the release's name is laid over the entry. It works the same on functions,
annotations, banks and free space, and is required on them all when a game
has more than one release. `readonly: true` is the guard `never`. Other
fields in existing files (`default`, `aliases`) are ignored.

- **`values`** are written name first, then the number. Some existing entries
  have the number first; they should be turned round, and a loader may build
  the other direction when it needs to read a value back as a name.
- **`aliases`** is for the case where two entries name one address. If two
  variables share an address and a table of values, one of them is an alias
  of the other.

```yaml
-   name: game state
    description: which screen or mode the game is in
    versions:
        usa:
            address: 0x12340
            format: int
            length: 1
            byte_order: little
            values:
                "gameplay": 0x10
                "paused": 0x20
```

(Invented addresses and names; real ones are game facts and belong with the
game's notes.)

### Guards and conditions

A guard on a variable says when it may be touched at all. A condition on a
patch says when that patch applies. They are written in the same shape, and
they are **not the same thing**:

- a *guard* is a standing rule of the memory itself: this is read-only; this
  is safe to write in some game states and not in others;
- a *condition* is a part of one action: only apply this after the player
  has an item.

A write must satisfy both. The shapes available:

```yaml
- type: always
- type: never
- type: memory_equals
  params: {name: <variable>, value: <named value>}
- type: and          # or: or
  params:
      next: [<shape>, <shape>, ...]
```

A shape the loader does not know is an **error**, not "always". Do not
write the type and its value without a space, as in `type:always`: that is a
plain string in YAML, not a key and a value, and an unchecked loader would
let it through.

Some patches can only be written at certain times even when the address is
otherwise writable, and some only once the player holds an item. That comes
from how Archipelago works, which is why conditions are in the patch and not
only in the map. Several patches may also touch one region of memory; for
variables that stays as it is.

## Functions

A new kind of entry, in the same file as the variables. The fields below
are agreed in meaning. A key that is not here is an error, as a misspelt
one would be a fact silently lost. `fingerprint` and `equivalent_to` are
kept for later and read by nothing.

| Field | Meaning |
|---|---|
| `name`, `namespace` | the name, and where it belongs |
| `symbol` | its name in source, if the one worked out will not do |
| `space`, `bank`, `versions` | as on any entry with an address |
| `description` | as on a variable |
| `docstring` | what it does |
| `address`, `length` | where it is and how long (a function the game owns) |
| `isa` | its processor, if not the machine's main one |
| `convention` | its calling convention, if not that processor's usual one. The 65816 has no usual one: `jsr` (ends in `rts`) or `jsl` (ends in `rtl`) |
| `args` | its arguments, in order |
| `returns` | what it gives back |
| `action` | what to do with it |
| `fixed_entry` | the entry may not be moved |
| `equivalent_to` | other names it may stand in for |
| `machine_specific` | it contains code tied to its processor |
| `fingerprint` | what the finder looks for (see design.md) |

```yaml
functions:
    -   name: do_stuff
        namespace: main
        docstring: does stuff
        address: 0x01000
        length: 0x20
        args:
            -   name: potatoes
                docstring: how many potatoes to do stuff with
                length: 1
                format: uint
            -   name: more_potatoes
                length: 1
                byte_order: big
                format: uint
        returns:
            length: 1
            format: uint
        action:
            type: use
```

- Arguments carry **no location**, only how to read them. Position in the
  list is the order. Where an argument goes comes from `isa`,
  `convention` and that order.
- `returns` is at the same level as `args` and shaped like one argument.
- `isa` and `convention` are left out for the common case. The old
  `caller_type: mips_standard` is replaced by these two.
- `fixed_entry` defaults to true.
- The function's **body is not here**. For `replace`, the action names it.

### Actions

```yaml
action:
    type: use                 # call it where it is
```

```yaml
action:
    type: copy                # take its bytes as a function of our own
```

```yaml
action:
    type: replace             # put our own function in its place
    body: main::do_stuff_better
```

`use_and_copy`, as written in an early sketch, is two actions and is not an
action: copy first, then use. A mix is a plan of several steps.

### Variables and functions are different kinds

An entry is one kind or the other, and a loader should say when one is on
the wrong side. The test is simple: **a "variable" whose values are
instruction bytes is a function.** For example, an entry that holds the four
bytes of an instruction and names `default`, `enable` and `disable` for
three byte sequences is behaviour written as data.

Such entries work today and can stay while they are *small named choices at
one fixed place* (a flag that is one instruction or a no-op). They become
functions when what is wanted no longer fits where it sits: when it adds
behaviour, or grows.

The loader's check should warn, and refuse only if asked to.

**Such an entry never holds the game's own bytes.** A named value that is the
game's original is written `original`, and is read from the user's copy at
this entry's address and length when it is needed. The same goes for a value
to expect before writing. Values the user wrote are written out. (The word
`original` is provisional, like the other names.)

```yaml
-   name: some check
    address: 0x12400
    length: 4
    format: bytes
    values:
        "default": original
        "disable": [0x00, 0x00, 0x00, 0x00]
```

It has no checksum of its own, as four bytes are too few to have one (see
"The legal line" in [design.md](design.md#the-legal-line)). What says the
copy is the right one is a checksum of the image or file it sits in.

## Annotations that are not functions

Alongside functions, a game's file needs a few more things a
person asserts about its bytes, because they cannot always be worked out. The
kinds and their meaning are in
[design.md](design.md#annotations-that-are-not-functions). Each says where
and how long, and none holds the game's bytes.

```yaml
annotations:
    -   address: 0x8000            # decoding facts on entry, to break an ambiguity
        kind: entry_state
        state: {m: 0, x: 1}
    -   address: 0x8123
        kind: jump_table
        count: 12
        entry_size: 4              # may be left out; only an address's size is built
        owner: main::do_stuff      # goes when that function is replaced
    -   address: 0x8150
        kind: inner_entry          # entered from outside, inside a function
    -   address: 0x8180
        kind: no_return            # a call to this does not come back
    -   address: 0x8200
        kind: inline_data          # bytes after a call that are not instructions
        length: 4
    -   address: 0x700000
        kind: watched              # every access here is accounted for
        length: 0xE0000
        label: battery ram
    -   address: 0x808123
        kind: accounted            # the access here is handled
    -   address: 0x80F800
        kind: pointer              # a whole address held in data
    -   address: 0x828000
        kind: processor            # bytes another processor runs
        isa: spc700
        length: 0x1000
    -   address: 0x4016
        kind: register
        device: joypad_port_1
    -   address: 0x8340
        kind: timing
        original_cycles: 1364
        checkpoints: [212, 704, 1100]   # visible writes must land here
```

- `address` is a *logical* address (bank and offset), not a file offset.
- `checkpoints` is only for a function that touches the picture or sound
  hardware part-way through. The common case is one total and no list.
- A `pointer` holds an address of the machine's full width (three bytes on
  the SNES). A move of an entry writes one that names it again, and a move
  is refused when one names the middle of what moves. Narrower pointers,
  which need a bank, are not built.
- A `processor` range is a program for another processor, such as the
  sound processor's, carried in the image. It is data to this one: never
  decoded, and a function may hold it as it holds `inline_data`. `isa`
  names the processor it is for.

## Plan

A patch is **what** (a name in the map), **to** what, and **when**.

```yaml
patches:
    -   name: unlock first world
        what: first world
        to: unlocked               # one of that variable's named values
        when:
            type: always
    -   name: better stuff
        what: main::do_stuff
        to: main::do_stuff_better  # a body
        accept: unobserved         # weaker free space than code asks for
```

- `what` is the map's name or the name in source.
- `to` for a variable is a named value, `original`, a number or a list of
  bytes. For a function it is a body, and may be left out when the
  function's action already names one.
- `when` left out is `always`.
- A function whose action is `replace` is a patch named by its full name,
  unless a patch here is about that function. Those go first, in the
  functions' order, then the patches in theirs.
- `accept_possible_jumps: true`, for a processor like the 65816, accepts
  bytes that only may be jumps into what is replaced. Left out is `false`. It
  is for that patch only, of a function or a variable: the later of two
  patches is the one that answers. It never covers a known jump, and is an
  error on a processor where every jump found is known, as on MIPS.
- `overwrite: true` lets a patch write over what an earlier patch in the
  same build wrote, as a site in a copied bank does. Left out, writing
  twice to a byte is refused, so that two patches never quietly fight.
  It answers only that: the checks on known code and jumps still apply.
- The older shape (`value`, and a `guard` on a patch) is an error that says
  what to write: it named no variable, and called its condition a guard.

A patch that puts no-ops over instructions in a function glorp owns should
in time be a function change: say what behaviour is wanted, and let a
replacement achieve it. In one it does not own, it is a site.

### Sites

A patch may say `site` in place of `what` and `to` (built for the 65816):

```yaml
patches:
    -   name: skip the check
        site:
            address: 0x808123
            state: {m: 1, x: 0}       # what the instructions decode in
            expect: [lda, beq]        # each instruction's mnemonic
            goes_to: 0x808140         # where the jump, call or branch goes
            change: no_op
    -   name: start where the build says
        site:
            address: 0x808200
            state: {m: 1}
            expect: lda
            change: load
            value: start_level        # a number, or a setting's name
    -   name: hook the reader
        site:
            address: 0x808300
            state: {m: 1}
            expect: [lda, sta]
            change: hook
            to: shims::reader         # a name or an address
            label: main::reader_hook  # names reader_hook.next and .target
settings:
    start_level: 3                    # a build may be given others
```

- `change` is one of `no_op`, `return` (with `returns: rts` or `rtl`
  where no function's `convention` says), `retarget` (a `jmp` in its own
  bank goes to `to`, or a `jsr` becomes a `jmp` there, same length), `always` (a conditional branch becomes `bra`), `load`
  (`lda`, `ldx`, `ldy`, `adc`, `and`, `cmp`, `eor`, `ora` or `sbc` from an
  address becomes the same of the number `value`; the same of a number gets
  the new number, in the width it had), `hook`
  (a `jml` to `to`), `call` (a `jsr` or `jsl` to `to`), `operand` (an
  absolute or long address becomes `to`, which the data bank in `state`
  must reach), `byte` (`byte` is the byte expected, `value` the new one,
  and there is no `expect`), and `track` (checked, nothing changed).
- What is left after a shorter change is `nop`. A longer one is an error.
- `goes_to` is needed exactly when one of the instructions jumps, calls or
  branches, and is an error otherwise. A site over several of them gives a
  list, one target for each, in order.
- `label` names the address after what the site covers (`label.next`) and
  where a branch in it went (`label.target`), for a body to use.
- A site accounts, in the coverage gate, for an access at its address.
- `bank` names the image the site is in, and the image a number in `to` or
  `goes_to` is in.
- A site in a copy is checked against the bytes copied there, and in the
  coverage gate it accounts for the access in the range it was copied
  from as well. A site there says `overwrite: true`, as it changes what
  the copy wrote.

### Copies

A patch may copy a range of one image into another, or into itself:

```yaml
patches:
    -   name: the engine's bank
        copy:
            from: {address: 0x818000, bank: source}
            length: 0x8000
            to: {address: 0xC18000, bank: target}
            checksum: <SHA-1 of the range>   # only for 0x1000 bytes or more
        accept: unreached                     # the weakest free space
```

It is checked before anything is written: the range is all loaded, it has
the checksum said, and where it goes is all free space of the grade the
patch accepts (`unreached` or surer when not said). A checksum of fewer than
0x1000 bytes is refused, as a checksum of something short is a copy of it.
Copying a function, as an action, is not this: see "Moves" below.

### Writes

A patch may write bytes that are not in any image, given to the build by
name when it is run from Python (see
[design.md](design.md#a-build-run-from-python)):

```yaml
patches:
    -   name: the stage
        write:
            to: {address: 0xC60000, bank: target}
            value: stage           # the name the build is given it by
            length: 0x10000        # left out: as long as what is given
            fill: 0xFF             # what follows it to the length; 0 if not said
        accept: unreached
```

The bytes go in as they are, then the fill to `length`. Where they go has
to be all free space of the grade the patch accepts. A build not given the
name, or given more bytes than `length`, is refused. Each build of one
analysis may be given different bytes.

### Vectors

A program of its own says this with a `Main` class instead (see
language-todo.md, "Variables, maps and platforms"); this is the patch it is
made into, for a project that has no `Main`. A patch may point an interrupt
vector at a body of source (built for the SNES):

```yaml
patches:
    -   name: own the frame interrupt
        vector: native_nmi        # as the header names it
        bank: rom                 # the image; left out for the only one
        to: engine::on_frame      # a body
```

The body is put in free space like any body no function binds (and what it
calls with it), and the two bytes of the vector are written to where it
went. No address is written anywhere. The names are the header's:
`native_cop`, `native_brk`, `native_abort`, `native_nmi`, `native_irq`,
`emulation_cop`, `emulation_abort`, `emulation_nmi`, `emulation_reset` and
`emulation_irq`.

- A vector holds two bytes, so the body is put only in free space in the
  first bank, from 0x8000. A map with none there is refused, as one with no
  room is.
- The body ends in `rti`, and saves what it uses. Nothing may call it: a
  call to it is a build error. A body that several vectors name is one body.
- The patch writes the vector, so it is refused over bytes an earlier patch
  wrote, unless it says `overwrite: true`.
- `accept` says the weakest free space that will do, as for any body.

### Moves

A patch may move a function (built for the 65816):

```yaml
patches:
    -   name: make room
        move: main::worker
        to: {address: 0x80C000, bank: source}   # may be left out
        accept: unreached
    -   name: and its callers
        move: main::far
        entry: true                    # the map says fixed_entry: false
        accept_possible_pointers: true # a number in it is not an address
functions:
    -   name: helper
        address: 0x808300
        length: 0x20
        action: {type: copy, to: 0x818000}   # a function of our own
```

- The body goes to `to`, or else to the first free space of the grade the
  patch accepts, in its own image and its own bank first. Each instruction
  is written again for its new place, and a `jmp` (or `jml` across banks)
  to it is left at the old entry, then fill.
- With `entry: true` nothing is left but fill, and every known jump and
  call to the entry, and every jump table and `pointer` that names it, is
  written again. The entry has to be one the map frees with
  `fixed_entry: false`.
- A function moves whole: each of its bytes has to be a known instruction
  or data the map says (`inline_data`, `jump_table`, `pointer`), and
  nothing may enter it anywhere but its entry.
- A number in it that may be an address inside it (a word immediate, or an
  address read through a data bank nobody said) stops the move, unless the
  patch says `accept_possible_pointers: true`. The receipt counts them.
- `rts` and `phk` tie code to its bank, so a body with either moves only
  inside its bank.
- A function whose action is `copy` with `to` is copied there, written
  again for that place, and its name in source is the copy. The original
  is left as it was.

## Things to fix in the files this format came from

Found on reading the existing Spyro map (which is not in this repo), and
worth fixing as it is touched:

- `type:always` with no space (see above).
- `values` written number first in a few entries; make it name first.
- A region whose `end` is before its `start`.
- Two entries at one address with identical value tables.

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
