# Handoff

Written 2026-12-15 at `a483b67`, on `claude/glorp-setup-planning-d1be9e`,
for whoever works on glorp next. It says where things stand, what dangles
from M1 to M5, and what M6 and M7 are meant to be. Delete an item here when
it is settled, and write what settled it in [design.md](design.md).

**Updated 2026-12-16** with the author's rulings (header entries are known
entries; no emulator for the foreseeable future, and traces are enough; no
real game data; no asar) and the new milestone order in
[plan-review.md](plan-review.md), which takes in what `snesai` needs
([transplant-needs.md](transplant-needs.md)). Where this page and
plan-review.md disagree on order, plan-review.md holds.

How sure each statement is:

- **Reproduced:** run on 2026-12-15, at `a483b67`, on a made-up game.
- **Read:** seen in code or docs and not run.
- **Reported:** found earlier in the work and not run again for this note.
- **Decided:** by the author, or delegated by the author and written down.
- **Proposed:** the writer of this note's suggestion. Nobody has agreed.

## Start here

1. **S1 to S7 are fixed** (M5a, 2026-12-16), each with a test of its
   recipe that failed before. That was not a full audit: the fuzz of the
   graph is the guard against more, and more may still be found.
2. **Next work: M7c, the SM83 and Game Boy sound** (M7 is split in three:
   M7a and M7b, done; M7c for the SM83). M6c is done: glorp builds
   snesai's loader stub and sound drivers from the intermediate form, to
   asar's bytes (`examples/snesai`, `tests/glorp/examples/snesai_test.py`).
   **The author's priority (2026-12-18): the Game Boy as a platform glorp
   reads, properly in the AST, comes before the Game Boy to SNES
   translation.** The five gaps are under "The Game Boy as a read platform:
   what is missing" in M7. The switch of the machine's routines to long
   calls (`jsl`/`rtl`, so a program may span banks) was agreed and is not
   started.
3. **The decisions that blocked M6 and M7 are made.** What is left for the
   author is under "For the author".

| | State |
|---|---|
| M0 front end | done |
| M1 machine-level text | done |
| M2 MIPS I | done, for rebuilding in place |
| M3 loader, patcher, command | done on the trace. The transport is a long-term goal |
| M4 portable level | done, on the trace |
| M5 65816 | done on a made-up LoROM and the trace |
| M5a graph and safety bugs | done: S1 to S7 fixed, the coverage gate built, fuzzed on the trace |
| M5b `site` | done: the ten changes on made-up code, each refused when not as expected |
| M5c images | done: two images in one project, a made HiROM target, a range copied and checked, runs, imported names, builds from Python over one analysis |
| M6 repoint | done for the 65816: bodies and entries moved, functions copied, pointers, run the same on the trace |
| M6b transplant | done on made-up data: banks copied into a made HiROM target, one renumbered, sites of all ten kinds in the copy, a sound program named as another processor's, a stage given to the build and written into a new bank, the engine pointed at it, and the gate refusing a planted access |
| M6c SPC700, `snesai`'s code in the intermediate form | done: the SPC700 back end (all 256 opcodes, as asar builds them), modules and imports, constants with arithmetic in operands, `bool`/`str`/`char` and ascii data, `@inline`, `@env_if`, warning levels, fixed-point constants, part of an address in data, and an `snes_apu` platform. snesai's NES and Game Boy sound drivers and its bootstrap (both builds) are in `examples/snesai`, each built to asar's bytes exactly |
| M7a translation's shared ground | done: the contract is split into `Reader` and `InstructionSet`, with effects and cycles for the 65816 and the SPC700; an image may be another machine's (`platform:` on the image), its data named and copied, its code refused until translated; the command writes made images and carries them on from the receipt; translation is a pass (`glorp.translate`: rules over runs, liveness, origins, the source-to-target map, cycles per run), run on made-up 65816 and SPC700 code; and `mirror(name, bank)` names a long address through a mirror |
| M7b 6502 and NES sound | done (2026-12-18) on made-up programs and the trace: the 6502 read through the 65816's back end, an NES platform for NROM, identity and site rules to shims that keep every length, and the runtime in `glorp:nes_snes/map.yaml` (boot, interrupts, PPUCTRL, PPUMASK, PPUSTATUS, PPUSCROLL, PPUADDR, PPUDATA, the palettes, the sprites by DMA, the pattern tables, the pads, the sprite 0 hit, and the sound transport). snesai's NES driver, built by glorp as made sound RAM, is uploaded to the chip by the boot and started at its entry (`test_boot_uploads_snesais_real_driver`). Left open, in data-formats.md: 8 by 16 sprites, reads of PPUDATA, writes to OAMDATA, DMC playback, the header's checksum, a 32 KB program, and a map that names registers rather than numbers. The transport to a running game is not built |
| M7c SM83 and Game Boy sound | in progress: step 9a is done (the SM83 read: decode, flow, effects and cycles for every opcode, tested against a model of the processor). Step 9b is done (the Game Boy platform: ROM banks are `image:number` in the address's bank, the fixed bank is `image:0`, `entry_state: {rom_bank: n}` settles a jump from the fixed bank into 0x4000 and up; decided with the author, 2026-12-18, as bank plus bus address like every other machine). Step 9c is done (the board's ROM bank register is found in code: constants in registers are followed to a store, MBC1, 2, 3 and 5, so `rom_bank` no longer needs saying by hand where the code makes it plain). Step 10a is done (`glorp.gbc.to_snes`: the register mapping, a in A and b to l in the direct page, and rules for loads, inc and dec, the arithmetic and logic on a, and jumps, calls and returns, tested from many states against the model on the 65816 trace; Z and C are native, the carry of sub and cp is flipped on the spot or by the jump that is its only reader, n and h are not kept and `daa` is refused). Step 10b is done (push and pop of bc, de and hl on the 65816 stack, every shift, rotate and swap, rlca and its kin, bit, res and set, cpl, scf, ccf and add hl, each tested from many states against the model; `push af` and `pop af` are refused with the flags not kept). Step 11a is done (`glorp.gbc.access`: every access is classed by its address, plain memory in bank 0x7E, or a routine the program supplies by name, `gb_read_rom`, `gb_write_lcdc` and so on; an exact address is classed when translated, a pair or c is tested at run time; tested from many states against the model with made-up routines on the trace, including pointers into ROM, video RAM, cartridge RAM and the registers). Step 11b is done (`glorp.gbc.dispatch`: `jp hl` is a jump to `gb_jump_hl`, which `dispatch_function` makes from the known places, by bus address, with flags and a kept and a `stp` on a miss; `rst` calls `gb_rst_08` and so on by name). Step 11c is done (`rules(natives)` takes source function name to routine name, and a call or jump to a bound function goes to the routine; a jump into the middle of one is refused; the routine gets a in A and the other registers in the direct page, Z and C native). Step 12a is done (`glorp.gbc.pad`: `gb_read_joyp` and `gb_write_joyp`, the pad, from the SNES's auto-read, tested on the trace against a model of P1 for every button combination and half chosen). Step 12b is done (`glorp.gbc.vram`: video RAM is a copy at 0x7E:8000, the Game Boy's own address, with a byte a page at 0x7E:0840 marking the pages written; the vertical blank will send the marked ones to the SNES). Step 12c is done (`glorp.gbc.flush.tiles_function`, `gb_flush_tiles`: each marked page of tile data goes by DMA to the SNES's video RAM from word 0, unchanged, as a 2 bit tile is the same bytes on both machines). Step 12d is done (`flush.maps_function`, `gb_flush_maps`: each marked map page goes to the SNES's video RAM at word 0x1000 and up, the tile numbers as the low bytes by DMA and the high bytes made, 1 for numbers below 0x80 where tiles are numbered from 0x8800; the page's 256 high bytes are made at 7E:0900, with a pointer at dp 0x20, which no translated code uses). Step 12e is done (`glorp.gbc.picture`: LCDC, SCY, SCX, BGP, WY, WX, OBP0 and OBP1 are bytes at 7E:0860 that `gb_write_*` and `gb_read_*` keep, and `gb_apply_picture` tells the SNES once a frame: the screen on or blanked, BG1's map and its layer, the objects' layer, BG1's scroll less 48 and 40, and four greys from BGP; a write of LCDC that changes the tile numbering marks the maps to be sent again; a register changed part way down the frame is seen at the next frame). Step 12f is done (`flush.sprite_tiles_function`, `gb_flush_sprite_tiles`: the marked pages of the first 256 tiles go to SNES sprite tiles at word 0x4000, 16 bytes of the tile and 16 of zero to make 4 bits a pixel; run it before `gb_flush_tiles`, which clears the marks). Step 12g is done (`glorp.gbc.sprites`: `gb_build_sprites` makes the SNES's table in a buffer at 7E:0A00 from OAM at 7E:FE00 (Y plus 24, X plus 40 in nine bits, flips, OBP1 as palette 1, behind-the-background as priority 2 under background tiles that are now always priority 1; an 8 by 16 sprite is two 8 by 8 in slots 40 and up), `gb_flush_sprites` sends the 544 bytes to the OAM, `gb_clear_sprites` hides every sprite once; `gb_apply_picture` now also makes the sprites' two palettes and sets OBSEL). Step 12h is done (`glorp.gbc.border`: `gb_setup_border`, once at the start, makes an HDMA table at 7E:0C40 and sets window 1, inverted, over BG1 and the sprites, 48 to 207 across and, by the table, empty above line 41 and below 185, so only the 160 by 144 picture shows). Step 12i is done (the window layer: BG2 draws the window's map, scrolled by `gb_apply_picture` so the map's corner is at WX-7, WY; `border.build_function`, `gb_build_window`, makes window 2's two HDMA tables (channels 2 and 3, a byte a line, 224 lines) each frame, from the line WY puts the window at and across from WX; BG1 is masked inside window 2 and BG2 outside it, both outside the picture by window 1, the logic OR). Step 12j is done (`glorp.gbc.boot`: `gb_boot(entry)` goes from reset to native mode, bytes, DB 0x7E, D 0, stack 0x1FFF, blanks the screen, clears the direct page and 7E:0800 to 0FFF, gives LCDC, BGP, OBP0 and OBP1 what the boot ROM leaves, marks every page of video RAM, calls `gb_setup_border` and `gb_clear_sprites`, turns the vertical blank on and jumps to the program's name; `gb_nmi` keeps every register and runs `gb_build_sprites`, `gb_build_window`, `gb_apply_picture`, the sprites' tiles, the tiles, the maps and the OAM, in that order, then counts the frame at 7E:08C0; `gb_read_ly` makes LY from the SNES's line, the picture's 41 to 184 being 0 to 143 and the lines after 144 to 153). The Game Boy's own vertical blank interrupt is not delivered: it needs `ei`, `di`, `halt` and `reti`, and `push af`. Step 12k is done (`glorp.gbc.cartridge`: the ROM file sits in the SNES image from a bank the project names, byte for byte, so a Game Boy bank n is file offset n times 0x4000; `gb_read_rom` reads it by the bank the board's registers chose, `gb_write_rom` is made for the board (MBC1, MBC3, MBC5 or none) and keeps the registers at 7E:08D0, `gb_read_sram` and `gb_write_sram` reach RAM bank n at SNES bank 0x20 plus n, 0x6000 up, with RAM off reading 0xFF and MBC3's clock reading 0; MBC2, and MBC1's mode 1 for bank 0, are not made). Step 12l is done (`glorp.gbc.pointer`: `gb_read_hl`, `gb_write_hl`, and bc, de and c: the address's class is looked at and the routine of ROM, video RAM, cartridge RAM or the register is jumped to with the pair copied to the two bytes at ADDRESS, A kept for a write; high RAM is plain; a register with no routine, or an address from 0xFF00 to 0xFF7F the program did not list, runs `stp`). Step 12m is done (`glorp.gbc.ioports`: the other registers' routines. SB, SC, TIMA, TMA, TAC, IF and LYC are kept at their own address in bank 0x7E, DIV reads the SNES's horizontal counter, STAT is made from the selects written, the mode (1 after the picture, else 0) and LY against LYC, and a write of DMA copies 160 bytes to OAM from work RAM, its echo, or ROM, video RAM or cartridge RAM by their routines; `provided()` lists the registers that now have routines for `pointer`; the sound registers, wave RAM and the Color's registers are not made and an access to one is a build error; no timer counts and no serial byte is sent). Step 12n is done (`glorp.gbc.sound`: the sound registers 0xFF10 to 0xFF3F. A write queues its register's low byte and value in a 256-entry ring in two pages of bank 0x7E, keeps the value at its own address for reads (read ORs the bits the hardware reads as 1; the gaps 0xFF15, 0xFF1F, 0xFF27 to 0xFF2F read 0xFF and take no write), a full ring drops the write and counts it, and NMITIMEN gets the IRQ bit so the IRQ can send one entry at a time to snesai's driver). Step 13a is done (`glorp.gbc.runtime`: `all_functions(entry, board, base)` makes all 162 routines once each, `place` lays them end to end in one bank (7 KB of the bank), and the boot now ends in `jml` so the program can be in another bank; new `emit` kind `ref_long`). Step 13b is done (`tests/glorp/gbc/console.py`, `program_test.py`: a made-up program is decoded, translated, laid out with all the routines, booted and run through frames on the trace with the SNES's video RAM, palette, sprite table and DMA modelled; it draws a tile, a sprite, a palette, reads the pad and queues a sound write, all as expected. Measured in instructions: boot 4,700; first frame 38,800 (everything sent); an idle frame 5,400, of which `gb_build_sprites` 2,500, `gb_build_window` 2,000, the rest of the blank's work about 800. The blank holds about 1,500, so the frame's order is now registers, OAM and video RAM first and the builds last, the sprites one frame behind; a first or busy frame with the screen on does not fit in the blank and its DMAs would be lost on the chip, so it is only right with the LCD off). Step 12o is done (`glorp.gbc.sound.irq_function`, `gb_irq`: the IRQ pump. Per IRQ, if the chip's port 0 shows the counter last sent, it sends the ring's next entry (register, value, counter+1 on ports 0 to 2), never waits, keeps every register, D and DB and uses no direct page; with the ring empty it turns the IRQ off and looks again. The race where a write lands between the off and the second look is not tested). Step 12p is done (`glorp.gbc.upload`, `gb_spc_upload`: the driver sent over the chip's boot protocol from a table of blocks in the image (rows of source 3, chip address 2, size 2, ended by size 0, then the entry 2); the boot calls it after clearing state when `runtime.all_functions` is given the table's address, and it leaves the pump's counter at the entry's low byte. With no table nothing is sent. Not tested against snesai's built driver bytes, only a model of the boot protocol, and a block may not cross a bank). Step 13c is done (`glorp.gbc.build.image`: a whole HiROM image of a translated program: routines and program in bank 0xC0 (so a program must fit what is left below the header), the driver's table and blocks in bank 0xC1 (`Driver(blocks, entry)`, `table_of`), the cartridge file from bank 0xC2, the header with checksum and the vectors (reset to `gb_boot`, native NMI to `gb_nmi`, native IRQ to `gb_irq`, the rest to `gb_fault`, which stops). The console tests now start from the image's own reset vector and deliver interrupts by its vectors; snesai's built Game Boy driver reaches the modelled chip byte for byte, and a sound write is pumped by the IRQ vector). Left: a program over one bank (the routines once per bank), SRAM in the header, with no driver the pump's IRQ stays on and sends nothing, speed of the two builds, the routines once per bank for a program over one bank that sends the ring over the chip's ports and the upload of the driver at boot (both need the project image, step 13). Earlier: ( sprite tiles widened to 4 bits, LCDC, scroll, palettes, windows, OAM and its DMA), the memory routines for ROM and SRAM, the boot, and the sound driver with its transport. Left for step 11: sp as a value, halt, stop, di and ei. The dispatch is a chain of compares, for a handful of places; a table is for later if a game needs hundreds. The routines themselves are step 12's. Reading liveness found that a conditional return or a jump out kept nothing; `Reader.leaves` now says so The Game Boy driver is rewritten (M6c) |
| M8 structs and docstrings | structs are built in the language (parse, print, layout with pack_into and reserved, 2026-12-18; not yet constants in text or map `type:`; see language-todo.md, section 3); docstrings are built in the language (module and function, 2026-12-18; see language-todo.md, section 1); YAML docs and structs are not started. **Language work of 2026-12-18 (session "GLORP General IV"), all built and committed on `claude/glorp-general-iv-43b0b8`, 9513 tests:** capitalised types, `@constant()`, arrays in every form, opt-in `&` references, classes (methods as placed functions, `Super`, statics, inheritance, across modules), structs and classes in portable code, `Pointer[T]` pointers, charset classes (`Text("A")` and text data by charset), branches and compare-and-branch (`if reg.a >= imm8(5): goto x`, all six unsigned relations, long forms), and machine-level `while` loops, each lowered by layout and lifted by the decoder. The rulings and the spellings the author should review are at the top of language-todo.md; the limits of each are in its section. Not started from that list: the bottom-tested loop, a compare that is not directly before its branch, signed relations, `for` |

Read, in this order: this page, [plan-review.md](plan-review.md),
[design.md](design.md), [intermediate-language.md](intermediate-language.md),
[data-formats.md](data-formats.md) and [command.md](command.md).

## Rules in force

- **No emulator, for the foreseeable future.** Tests use the traces in
  `tests/glorp/mips_trace.py` and `tests/glorp/w65816_trace.py`, and a test
  on a trace is good enough to call a milestone done. Testing on an
  emulator is a long-term goal (design.md, "Testing without an emulator").
- **No real game data.** Tests, checks and measurements use made-up games.
  The only outside code known to be fine is `snesai`'s loader stub and
  sound drivers (design.md, "The legal line").
- **No asar, nor any outside assembler.** Glorp is to assemble `snesai`'s
  code itself, once it is rewritten in the intermediate form (M6c).
- **Glorp never carries a game's code,** and what records original bytes
  stays on the user's machine. The one exception is
  `gbc.memory.OAM_DMA_STUB`. See "The legal line" in design.md. Docs and
  tests use invented addresses, names and bytes.
- **Game and console facts go in the `claude_game_notes` repo.** Read it
  before tracing. Check for ROM bytes before committing: `snesai` has
  `tools/rom_leak_check.py --rom ROM --paths FOLDER`. It is only sure to
  see runs of 63 bytes or more.
- **Follow the coding standard in `claude_standards`, and never run a
  linter or formatter.** In a worktree under `.claude/worktrees` the
  imports in `CLAUDE.md` do not resolve, so open the standard by hand.
- **Commit locally after each work unit.** Push, merge, history rewriting
  and edits to other repos each need the author's word.
- **The goal that breaks ties is "identify it once":** once code is
  identified, a person should not have to think hard about the machine.
  The author left the low-level design calls to the implementer on that
  basis.

## Where the repo stands

- The branch above was merged into local `main` on 2026-12-15, as a
  fast-forward from `f2f9d7a`, at the author's word. None of it is pushed,
  nor are the 12 commits that `main` already had over `origin/master`.
- GitHub's default is still `master`. The author has to rename it there,
  then run
  `git fetch origin --prune`, `git branch -u origin/main main` and
  `git remote set-head origin -a`.
- The main checkout's old uncommitted drafts (`README.md`,
  `docs/design.md`, `docs/data-formats.md`) were set aside for the merge in
  stash `ffec5c7`, on that machine only. `7c7e9f4` has the same text but
  for three real Spyro values, which is why the stash must not be committed
  or pushed (`git push --mirror` would push it). Do not drop it without
  asking.
- **Before a push:** `a153e09`, `a667cd6` and `de9e4b4` have real Spyro
  addresses and file names as doc examples, removed in `b5cf013`. They are
  not game code. Squashing them out was offered and not answered. They
  are in `main`'s history now, so squashing means rewriting local `main`.

### Running the tests

`pipenv install --dev` first (a new worktree makes a new environment, so
this is needed again in each). Then, from the repo root:

```
pipenv run invoke test
```

It runs pytest with `-o addopts=`, because `pyproject.toml` turns `--isort`
on, which the standard forbids, and `--cov`, whose tracer is slow enough to
trip a short timeout (the old command, with a 10 second timeout, died on
`snesai_test.py`). Coverage is `invoke test --cov`; the timeout is
`--timeout`, 60 seconds by default. The tests run in parallel
(`pytest-xdist`, `--workers`, one a core by default; `--workers 0` for one
process). 3,405
tests passed on 2026-12-17, at `5b20a96` on the pipenv's 3.13, in about two
minutes. 3.11 and 3.15 are claimed in `pyproject.toml` and have never been
tested. `GLORP_FUZZ_CASES` sets how many cases the graph's fuzz makes (100
by default).

## Safety bugs (fixed in M5a)

All seven were reproduced on 2026-12-15 and fixed on 2026-12-16. Each has a
test of its recipe, in `tests/glorp/snes/graph_test.py` (S1 to S5 on the
SNES) and `tests/glorp/safety_test.py` (S4 and S5 on MIPS, S6, S7), that
fails on the code before. How each is fixed is in design.md, under "Jumps
whose target is not in the instruction".

| | Bug | Fixed by |
|---|---|---|
| S1 | A known jump onto an operand was still dismissed | one graph over all known code |
| S2 | Setting a value could turn an operand into a jump | the graph on current bytes, and every replacement checked again after a write |
| S3 | What the map says is code could still be only "possible" | every map entry a root, wherever it is, and known jumps out of a function followed |
| S4 | A later map's jump table was not checked | tables checked against earlier replacements |
| S5 | A game's own entry points were not entries | `Platform.entries`: vectors and a PS-X EXE's initial PC (the author's ruling) |
| S6 | An edited body left jump targets behind | refused unless a table's targets keep their instruction, or, with no table, the code is unchanged. M6 is to move them instead |
| S7 | A caller's load delay reached into a new body | callers' jumps and slots taken into the hazard check |

The fuzz behind the old claims followed one function at a time and changed
no values. `tests/glorp/snes/graph_fuzz_test.py` has functions that enter
each other and writes into code, and judges by running the trace: where the
patches apply, no run from a function's start may reach the fill. 100 cases
run with the suite. 10,000 were run once on 2026-12-16 (see the commit that
merges M5a).

A SNES folder built between `b17bdc0` and `ac4c1e4`, or before M5a, may
have had a real jump dismissed. Rebuild it from the originals.

## Dangling from M1 to M5

### M1: the machine level

| Item | Standing |
|---|---|
| Resolve as a pass of its own | read: not built. The check and layout bind names |
| The verifier | proposed in intermediate-language.md and not built as a pass. plan-review.md says which rules are kept elsewhere |
| Python that the text refuses (tabs, `;`, escapes, floats and others) | decided. Not a bug |
| Classes, for the object-oriented face the author wants | built (2026-12-18): see language-todo.md, section 4 |

### M2: MIPS I, addresses, layout

| Item | Standing |
|---|---|
| An address held as numbers (`lui` and `ori` or `addiu`, a pointer in data) | reproduced: one into a replaced middle applies silently. It does not follow a move either. M6 |
| Only 65 instructions are registered, on demand | decided. `rfe` and `bltzal` are two that are missing (reproduced) |
| Binding a bare number to an overlay or bank | read: designed and not built |
| Moving what jumps through a register | read: refused by layout until targets can be given |
| Folding an address-building pair, or noting it | open. Leaning: note |
| The GTE timing rule | reported: cautious, gave six findings in real code that is presumed right |
| The decoder reads straight on past returns | read: data there decodes as code. It rebuilds the same, but is not safe to edit or to take as proof of code |

### M3: maps, patching, the command, live writes

| Item | Standing |
|---|---|
| Transport to a running game (BizHawk first, SNI for the SNES) | not built. A long-term goal: no emulator for the foreseeable future. `psx.live` has only met a trace |
| The parking stub | read: cannot install itself, and its stack check sees neither other threads nor code addresses in variables |
| Conditions and guards that look at memory | read: refused when building files. They need the transport |
| `action: copy` | reproduced: accepted and does nothing. Lift and recompile rest on it |
| `equivalent_to` | reproduced: accepted unread, even naming nothing |
| `workspaces`, `machine_specific`, `register` and `timing` annotations | read: accepted and not used |
| `fixed_entry` | read: stored, and nothing moves entries to honour it |
| Expected set, start-up gap report, function finder | read: not built |
| Chaining, growing an image | read: not built |
| A real variable map | reported: the loader has only read made-up ones |
| Least length that may have a shared checksum | open, and was due at M3. Real functions may not be measured now, so decide by argument or on made-up code |
| What a variable's description must say, for Archipelago too | open |
| Putting files back on a disc | decided: the disc tool's job |

### M4: the portable level

| Item | Standing |
|---|---|
| A store at a computed address is not checked against guards | reproduced: it can write over code |
| A skipped patch can leave a caller giving the original the new body's arguments | reported. `args` in the map avoids it |
| Recursion is only seen through one project's portable calls | read |
| No wrapper: a body cannot call what it replaces | read. Needs `copy` and M6 |
| Mixed assembly only runs straight on | read |
| Other byte order, unaligned variables | read: refused by name |
| No liveness, so lowered code is long and slow | read. It matters to M7's timing bet |
| Multiply and divide are named functions | superseded 2026-12-19: `*` and `/` are operators, built on both processors (language-todo.md, section 7) |

### M5: the 65816 and the SNES

| Item | Standing |
|---|---|
| HiROM, ExHiROM, LoROM past 4 MB | HiROM built (M5c). ExHiROM and past 4 MB refused |
| Code run from a HiROM bank's mirror below 0xC0 | read: taken to run in the 0xC0 spelling, so a `jsr` to the lower half reads ROM where the processor reaches the system area |
| A patched cartridge's checksum | reproduced: left wrong |
| Jump tables of 2 byte entries, as `jmp (table,x)` uses | reproduced: refused. Only 3 byte entries can be said |
| Lowering for code entered in emulation | reproduced: refused. M7's NES reference runs in it |
| Assembly mixed into portable bodies | reproduced: refused |
| More than three words of arguments | reproduced: refused |
| Interrupts | open. A handler must not assume the data bank, and can land between the halves of a 32 bit access |
| Calls are assumed to keep widths, data bank and direct page | read: wrong maps or callees that break this mislead decoding and the jump check |
| `snes.ram` | reproduced: a segment of 16 bytes is one byte object, and `SnesSystemRam()` raises IndexError. Its mirrors are wrong too (plan-review.md). Do not build on it |
| `snes.rom` | read: older code with TODOs, checksum among them. The platform does not use it |
| SPC700 | read: no instruction set. Built in M6c, since asar is not acceptable |
| Ambiguous state at a join: specialise, or ask | open. Today it asks |
| Never run in a SNES game | the trace and the compiler had one writer, so a shared misunderstanding would not show |

## M6: repoint

**Decided:** it is the next thing to design and the main intended feature of
the recompile step. It is decode, rebind references, layout, encode, on
logical addresses, and is not a level of the language. An unresolved
indirect jump is an error unless annotated. `replace` stays strictly in
place. An entry with no flag is fixed.

**Done when** (plan-review.md, 2026-12-16): a function moved in a made-up
game runs the same on the trace as the original, on memory the map knows;
moving it back gives the original bytes; every kind of reference has a test
that planting a miss fails.

**Built (2026-12-16) for the 65816:** steps 2 to 5 below, step 6 by the
patcher's own checks (all or nothing, places in the receipt, a later map
checked against what was moved), and step 7 on the made-up game of
`tests/glorp/snes/move_test.py`. MIPS moves are not built. Step 1 below is
now M5a, and is done before M5b and M5c. M6 also takes a
range copy into another image, data moved with its pointers, and a region
named as another processor's (transplant-needs.md, 9 to 11).

Read first in design.md: "Three levels of injection", "Addresses are
logical, not file offsets", "The one address type", "Jumps whose target is
not in the instruction" and "Occupancy: touched, free, unknown".

### Settled before code

**Decided (2026-12-16, delegated by the author, who adopted these as
proposed).**

| Question | Answer |
|---|---|
| What is moved first? | The body, with a jump left at the old entry (the chaining level). It works with fixed entries, and an unseen reference to the entry still arrives. Entries themselves move after that |
| What is at the old place? | That jump, then the stopping fill. Once an entry itself moves, only the fill, so that a miss is loud |
| Where may it go? | Only free space of the grade the patch takes. Growing images and handing out banks are a separate, later piece |
| How are pointers in data known? | By the map, with a new `pointer` annotation giving width and bank. A scan may report candidates and never rewrites one |
| What of a candidate nobody confirmed? | Refused, with a per-patch acceptance like `accept_possible_jumps`, counted in the receipt |
| What does a person write? | A patch naming the function, and at most the space. Glorp finds the references |
| Interrupts? | Nothing, for builds into files: vectors are fixed entries and nothing is running. Who may clobber what is for live moves, which are not built |
| The verifier? | As written in intermediate-language.md |

### The work, in order (proposed)

1. **One graph of known code and references** (done in M5a). It replaces the
   separate walks in `decoder` and `jumps`, starts from every entry of the
   map and the header, works on current bytes, and is what fixes S1 to S5.
   Each reference records its source, target, form, and whether it is
   known. It also answers "every access into this range", for the gate.
2. **Old place to new place, for every instruction of a function.** It
   fixes S6, and is the source-to-target map that M7 needs as well.
3. **`copy`,** as bytes bound to a name on the user's machine, with its
   source ranges. Nothing of it may reach a file that is shared.
4. **Move a body, entry left as a jump.** Rebind what is inside: labels,
   names, jump tables (2 and 3 byte), split halves with their carry, and
   what is relative to a bank. Refuse what cannot be bound, and print the
   address and the partial trace.
5. **Move an entry,** where `fixed_entry: false`. Rewrite every known
   reference by decode and encode. Check that each still reaches: branch
   range, the 256 MB jump region on MIPS, the program bank on the 65816,
   and callers' hazards (S7).
6. **Keep the patcher's promises:** one fold, batch the same as serial, all
   or nothing, places and never bytes in the receipt, and a later map
   checked against earlier moves.
7. **The comparison of traces,** original against moved, on memory whose
   meaning the map knows. Timing drift is reported and explained, and is
   not by itself a failure. A recorded run of real play is the long-term
   goal, once an emulator may run.

### Testing it

- On the traces, with made-up games: a moved function differs only in
  references; moving it back gives the original bytes; made-up games run
  the same on both traces; every kind of reference has a test that planting
  a miss fails. **This is enough to call M6 done** (2026-12-16).
- Not on real files. M2 once moved 547 functions cut at call targets in
  Spyro (467 moved as far as bytes show, 77 refused for register jumps, 3
  for branch range). That was before the ruling on real game data and is
  not repeated. Made-up games need the same mix of register jumps and
  branches near their range.

### Not in M6

Decompiling, symbolic execution, timing padding, translation, and finding
where an unknown function ends.

## M7: translation and sound

**Decided:** 6502 first and then SM83, both to the 65816, machine level to
machine level and never up through portable. A translator is rules for one
pair of processors. Use `snesai`'s sound drivers. Port what generalizes
from `snesai`, when it is needed, and reference the rest. Behaviour stays
the same, quirks included. Carry the game's own logic across and make only
the register boundary new. Timing is an aim and not a guarantee.

**Done when** (plan-review.md, 2026-12-16): made-up 6502 and SM83
programs, translated, run the same on a trace of their own processor and on
the 65816 trace, and each translation rule matches a model of the source
processor from many starting states. Matching snesai's Excitebike and
Frogger needs the real games and an emulator, so it is part of the
long-term goal and no longer the test. M6c built what the sound steps
waited on (no asar). Two images, a made target and
HiROM come from M5c.

Read first: "Translating between processors" in intermediate-language.md,
and in design.md "The larger project this serves", "Behaviour must stay the
same" and "Hardware the translated code talks to".

### What snesai's versions are

These are in the `snesai` repo, read and not run for this note. They are
now references for how the translation is done, and comparing with them
is the long-term goal.

| | Excitebike (NES) | Frogger (Game Boy Color) |
|---|---|---|
| Method | code copied to its own addresses, hardware sites patched to shims | every instruction translated, with lazy flags |
| Runs as | LoROM, in emulation mode | HiROM, native, 8 bit A |
| Code | `nes_snes`, `nes_sites`, `nes_excitebike`, `asm/nes/` | `gb_snes`, `gb_snes_lib`, `gb_sites`, `gb_snes_ppu`, `gb_snes_sound`, `asm/gb/` |
| Judge | `tools/nes_snes_difftest.py`: each frame's RAM, picture, OAM, counter and speed over a 1,500 frame script | `tools/gb_snes_difftest.py`: aligned by main loop pass, memory, picture and sound writes |
| Allowed difference | random numbers are fed in the test build only. The shipped one differs | three listed exceptions, in section 17.3 of its notes |
| Never covered | other tracks, design mode, game over, hardware | level 3 on, two players, name entry, hardware |
| Notes | `docs/excitebike-patcher.md`, `docs/excitebike-notes.md`, `docs/nes-sound-notes.md` | `docs/frogger-gbc-notes.md`, `docs/gb-sound-notes.md` |

Game facts are in `claude_game_notes`, under `NES/Excitebike` and
`GBx/Frogger`. `snesai` says its Game Boy work is parked, and its slow
translator tests are off unless `SNESAI_SLOW_TESTS=1`.

### What glorp lacks for it

- **Two machines in one project.** A project has one platform and one main
  processor. Translation reads one machine's file and builds another's.
- **Building an image.** Output today is the same files at the same size.
  This needs a new cartridge, with header, vectors, banks and checksum.
- **Back ends to read with.** The 6502 and SM83 have opcode tables and no
  decode, flow or platform. `glorp.contract` mixes what a source needs with
  what a target needs, and a source should not have to lower.
- **Effects of instructions.** The contract has no flags or registers read
  and written and no cycles, so there is no liveness and no timing.
- **Banks as state.** On both machines a store into ROM space switches
  banks, and has to be found or said.
- **HiROM,** for Frogger, and **emulation-mode shims,** for Excitebike.
- **An SPC700 back end.** snesai uses asar, an outside program, which is
  not acceptable. M6c built it, and snesai's drivers build on it.
- **A judge.** `tests/glorp/w65816_trace.py` is a small test trace.
  snesai's interpreter counts cycles but has native mode only, 8 bit A and
  no decimal mode, so it cannot judge the NES translation.

### To settle before code (all proposed)

Settled 2026-12-16: "matches" is now the trace test above; asar is not
used (M6c); snesai's interpreter may be a test oracle on made-up code,
like the traces, and does not run a real game's recorded baselines.

| Question | Suggestion |
|---|---|
| Where is timing surplus eaten? | open. Leaning: between points that synchronise, such as a frame |
| How is padding emitted, and a checkpoint list verified? | open |
| When is a game feasible? | open. "Can outrun the original" is false for measured double-speed Game Boy Color games, so measure load before translating one |
| Shims: a registry by pair or one-off; per game or parameterised? | open. Start with one game's, and generalize at the second |
| How far does this reach? | open: the line for 32 bit registers on a 16 bit bus. Not needed for these two |

### The work, in order (proposed)

**M7a: shared** (done when, decided by the author 2026-12-16: made-up
translations run through the pass from the 65816 to the 65816 and from the
SPC700 to the SPC700, both being the SNES's, with effects and cycles from
both back ends)

1. Split the contract into reading and writing, and add effects and cycles.
2. Give a project a source and a target machine, and build a new image from
   the user's file at run time.
3. Make translation a pass: rules over a node or a label-free run, each new
   node recording its origin, and a source-to-target map out of layout.

**M7b: 6502, then Excitebike** (done when, decided by the author
2026-12-16: a made-up NES program decodes from its vectors and is
translated by the identity and site rules into a made HiROM image, with
the NES driver in made sound RAM and the transport that uploads it, all
built and checked. The picture, pad and boot shims are written new in
glorp, not ported from snesai's Excitebike files. There is no NES trace,
so the made-up program is the test)

4. Decode and follow 6502 from the vectors and map. Table jumps,
   pushed-address jumps and inline data are known or are errors.
5. The identity rule and site rules, each site going to a shim of its
   length so that nothing moves.
6. Port the picture, pad and boot shims, cut free of the game. The game's
   site table stays data for that game. Split in two:
   - 6a (built 2026-12-16): the boot, the interrupt stubs, and the shims
     for PPUCTRL, PPUMASK, PPUSTATUS, PPUSCROLL, PPUADDR and the pads, in
     `src/glorp/runtime/nes_snes`, included as `glorp:nes_snes/map.yaml`;
     `glorp.nes.shims` names them for the site rule. Checked on the trace,
     which now has emulation mode, a HiROM bus and the instructions they
     use (`tests/glorp/nes/shims_test.py`). Layout and limits are in
     data-formats.md, under "Images".
   - 6b (built 2026-12-16, 8 by 8 sprites and vertical mirroring; see data-formats.md): PPUDATA (nametables, attributes, the palette through an NES
     colour table into CGRAM), the sprites (OAMADDR, OAMDATA, the DMA at
     0x4014, converted to the SNES's OAM), and the pattern tables uploaded
     at boot, NES planes to the SNES's 2 bits a pixel. PPUCTRL already
     picks BG1's tiles at word 0 or 0x1000, so both tables go there.
7. Bring in the NES driver, cut free of snesai's image builder. M6c
   rewrote it (`examples/snesai/nes_sound`, built to asar's bytes as a
   project of made sound RAM). What is left is putting it in a translated
   game's image and uploading it. Its tables are snesai's generators'
   output, pasted in: porting the generators is for when the sound is
   tuned again. DMC sample playback is not built there.
7a. (built 2026-12-16; see data-formats.md) Write the transport in glorp: the CPU side that uploads a driver over
   the IPL and forwards register writes (snesai's `asm/nes/boot.asm` and
   `asm/nes/shims.asm`, not yet translated). Read "What went wrong on the
   way" in snesai's sound notes before changing it.
8. Test on made-up NES programs, on the traces. Comparing with snesai's
   Excitebike is the long-term goal.

**M7c: SM83, then Frogger**

9. HiROM, banked addresses, and decode that carries the bank.
10. Liveness, the one register mapping, and rules over runs for the
    inverted carry. Test each rule from many starting states against an
    independent model, as `tests/test_gb_snes.py` does in snesai.
11. Accesses classed exact, region or dynamic, computed jumps through a
    dispatch that stops loudly on a miss, and native block routines bound
    by name.
12. Port the picture layer and pad, and bring in the Game Boy driver
    (`examples/snesai/gb_sound`, rewritten in M6c) with the transport of
    7a.
13. Test on made-up Game Boy programs, on the traces, and measure speed
    there with everything on. Comparing by pass with snesai's Frogger is
    the long-term goal.

Code that no recording reached must trap loudly. Neither driver reads
channel status back, both mixers are approximations, and each has been
proved on one game.

### The Game Boy as a read platform: what is missing

Found 2026-12-18 by decoding a made-up cartridge (a valid header, two
functions) with the project's `platform: gb`. What works: `Platform` reads
the header, the entry points and vectors, the bank layout and the boards;
the SM83 `Reader` decodes every opcode into the AST, with flow, effects and
cycles; `Decoder` and `Printer` give glorp assembly (`asm.ld(reg.a,
imm8(0xe4))`, `asm.call(absolute(0x170))`, labels for jump targets). Five
gaps, in the order they were found:

1. **`glorp decode` cannot read a source image.** It looks the function up
   among the functions of the images the project builds, so for a Game Boy
   (or NES) image it says "'start' is the name of 0 functions". The way in
   is `Analysis(...).project.source_functions[image]` and `Decoder`, as the
   tests do. The command should take a source function too.
2. **`glorp identify` does not try the Game Boy.** It loops over
   `PLATFORMS`, which has no `gb` or `nes` (those are in `MACHINES`), and
   reports any file as loading into the sound chip's memory ("loads at apu
   0x0 to 0x8000"). It should try the machines, and a file no platform
   claims should not be given to the sound chip.
3. **Calls print as numbers.** A `call` to a function the project names
   printed as `absolute(0x170)`. The command passes the decoder a table of
   names by address, which my check did not, so it may already print the
   name. Not checked either way; if it does not, a call into a switched bank
   is the case to look at, since its name depends on the bank.
4. **Nothing finds functions.** Each function and its length must be named
   in the map. The platform lists the entry point and the interrupt vectors
   (`Platform.entries`), but nothing follows jumps and calls from them to
   propose the rest, which a cartridge of thousands of functions needs.
5. **Code is not told from data, and a call into a switched bank has no
   target.** Tables inside code (jump tables, data after a `call`) are only
   known by the author's annotations, and `call 0x4000..0x7FFF` goes to
   whichever bank is switched in at run time, which static reading cannot
   say. The translator's `dispatch` is a run-time answer (by the ROM bank
   register); the read side needs a static one, from the bank register's
   value at the call where it is known and a recorded unknown where it is
   not.

### Not in M7

Other machines, general asset conversion, recovering `if` and loops, and
tidying translated routines (which would lose their quirks).


## M8: structs and docstrings

**Decided** (2026-12-16), to come after M7:

- **Structs, never classes.** A struct defines a type: named, typed fields
  laid out in order, each with its offset. The value a field is given in
  the definition is its initial value. A variable of the map may be of a
  struct's type, and code names a field as `pulse1.duty`, which is an
  address like any other. snesai's channel structures are the case: today
  their offsets are loose constants.
- **Docstrings** in triple quotes, on a module and on a function, as Python
  writes them. Built 2026-12-18: the lexer, parser, tree and printer.

## For the author

| Decision | Recommendation | Blocks |
|---|---|---|
| Rename on GitHub, squash, push | rename, decide on the squash, then push | anyone else seeing this work |
| `--isort` in the pytest config | take it out | running the tests plainly |
| The shortest range a checksum may cover (design.md leaves it open) | 0x1000 bytes, as M5c's `copy` refuses below that | sharing a checksum of a copied range |

### Dangling outside this repo

Neither is glorp's to fix without asking.

- `claude_game_notes`, `PSX/0 - Console/bios-and-psyq.md`: its count of
  COP2 instructions looks several times too high by a recount made in M2.
- Saved Spyro `memory.yaml` copies still have the free range from before
  the correction in that repo (`aa62f2b`,
  `PSX/Spyro the Dragon/free-space.md`). Building from one can put code in
  kernel memory.

## Older lines in the docs that mislead

Besides the overstatements under the safety bugs:

- machines.md says the PlayStation has no machine package. It has
  `glorp.psx`.
- data-formats.md says `no_return` is only taken as an entry. The jump
  check also stops following after one.
- intermediate-language.md heads the portable level "built for MIPS I". It
  is built for the 65816 too.
- design.md marks "Addresses are logical" as not built and decoding as flow
  as only proposed. Both are partly built (`glorp.address`, the platforms,
  `glorp.flow`).

## What has been checked on real games

All read only, or in temporary copies, and none in an emulator. The scripts
were scratch and are not in the repo. **These were made before the
2026-12-16 ruling on real game data, and are not to be done again.** They
are kept as what was learned.

| Check | Last result | How to do it again |
|---|---|---|
| Spyro's executable, replace in place | 524 identical, 23 refused | cut functions at `jal` targets, decode each, apply it back, compare |
| The same, portable `pass` | identical to an assembly return in all 524 | apply both, compare |
| All-Stars + World, false entries with no map | 41%, 70% and 83% of spans of 16, 64 and 256 bytes | scan with `direct_targets`, test random spans |
| The same, repeated `jsl` targets at 128 bytes | 530 of 589 have a possible entry | scan, count entries from outside each |
| The same, applying | 10 clear: all applied. 10 obstructed: refused, and applied with the opt-in | apply a small portable body, run only that body on the trace |

The last row does not show that any accepted byte was data.
