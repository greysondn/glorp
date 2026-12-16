# What snesai needs that glorp does not have

Written 2026-12-15 at `8953c41`, and rewritten the same day after reading the
code on both sides. The first version of this page was made from the docs
alone. Several of its needs were wrong, and some are now gone (see "What the
first version got wrong"). **On 2026-12-16 the author took the needs into the
milestones** of [plan-review.md](plan-review.md), in a different order and
with different letters from "Changes to the plan" below, which is kept as it
was proposed. The `site` action is decided in design.md. The rest is the
reading behind those decisions.

How sure each statement is:

- **Read:** seen in the code, with the file named.
- **Run:** done, on 2026-12-15. The only thing run is glorp's own suite
  (1,848 tests passed, with `ruamel.yaml` on the path). glorp was never run
  on anything of snesai's.
- **Not found:** I looked and did not find it. It may exist where I did not
  look.

Addresses below are invented, as glorp's rules ask. snesai's real ones are in
its own files.

## What snesai does, from its code

Read in `src/snesai/`: `transplant.py`, `sram_sites.py`, `sram_scan.py`,
`mechanics_sites.py`, parts of `loader.py` and `stage.py`, and
`asm/api.inc` with the shims in `asm/states/play.asm`.

1. **It copies banks out of one cartridge into a different one.** The source
   is LoROM, 32 KB to a bank. The target is HiROM, 64 KB to a bank, built by
   another tool (asar) around its own bootstrap. Bank `N` goes into the
   upper half of bank `N` of the target, so the CPU sees the same addresses
   and no instruction changes for the move. A few banks are renumbered
   because the target is smaller, and one bank is copied to a new place for
   two reads. The result is a list of `(file offset, bytes)` segments,
   built in memory. Nothing is written to disk.
2. **It then changes about 120 places** in what it copied, each found by
   address and checked first by decoding what is there. The 35 engine
   patches, 37 battery RAM sites and 47 mechanics sites are three lists of
   one kind of thing (the next section says what kinds).
3. **It refuses to build if a scan finds a battery RAM access that the list
   does not cover,** or if the list names a place the scan does not find
   an access at (`sram_scan.py`, called from `transplant.check_sram_coverage`).
4. **It copies a block of the sound program** (code and data for another
   processor, the SPC700) after checking its shape: four blocks, the third
   at a stated place and length, a stated entry. Two lists are joined into
   one, and a 111-byte routine is copied after checking its first
   instruction.
5. **It writes new data over the engine** and into a new bank: the
   compiled stage's streams, with their 16-bit pointers repointed, and a
   fill byte for the rest of the new bank.
6. **It runs again for every stage the player is dealt.** The loader calls
   `engine_segments` with that stage's patches and the build's settings and
   writes only what differs into the running cartridge.

What it does not do, and glorp is not being asked to: the bootstrap and the
shims (assembled with asar), choosing and cutting stages, and the loader.

### The kinds of change (read, `transplant.py` and `mechanics_sites.py`)

| Kind | What it does to the instruction(s) at the place | Count (all lists) |
|---|---|---|
| no-op | all bytes become `nop` | 3 + 15 + 8 |
| return | first instruction becomes `rts` or `rtl`, the rest `nop` | 7 |
| retarget a jump | `jmp` to another place in the same bank | 1 |
| always | a conditional branch becomes `bra`, same offset | 1 |
| immediate | a load from a long address becomes a load of a number, padded with `nop`. The number is a **named setting** the caller gives | 22 + 2 |
| hook | one or more instructions become a `jml` to a shim, padded with `nop`. The shim does what they did and `jml`s back | 11 + 6 |
| call | one `jsl` is pointed at a shim, or at a bare `rtl` | 4 + 1 + 6 exits |
| operand | the instruction stays, and so does what it does, but it names another address | 11 |
| byte | a data byte, with the byte expected there | 16 |
| track | nothing changes, but what is there is checked, so that a list "knows" it | 5 |

Every one checks the **mnemonic**, most check where a jump or call **goes**
(its decoded target), a hook checks the **mnemonics of every instruction** it
takes, and the ones in code that changes width are decoded **under the
accumulator width** they say (`wide`).

## What glorp has, from its code

- **One platform per project.** `Project.platform` is one machine, and its
  files are given by SHA-1 (read, `project.py`, `image.py`).
- **Address-keeping is already expressible.** An `image.Segment` is any run
  of any file at any address, so "bank `N` of the source at these file
  positions" is a segment. (Read, `image.py`.)
- **A function replacement** needs an entry with an extent and a body, writes
  it over the extent, and fills the rest with something that stops the
  processor (read, `patcher._replace`). It refuses what a known entry lands
  in the middle of.
- **A variable** is bytes at a span, with a condition and guards. The docs
  say a value to *expect before writing* is written `original`, but I found
  no check of an expected value in `patcher._set_variable` (not found).
- **State on the 65816:** `m`, `x`, `e`, `db`, `dp`, carried through code,
  and a map annotation `entry_state` that may say them "inside one" function
  (read, `isa/w65816/state.py`, data-formats.md).
- **Jump finding** follows one mapped function at a time from the places the
  map says are entered, by the state it is given (read, `jumps.Walk`).
- **Data copied from the user's copy,** inside a body: `ASTData` with a
  `source` span, which `Layout._copy_of` reads from the original (read).
- **Platform hooks:** `Platform.loaded(data)` says where a file's banks
  show, `place()` says which addresses are one place, including that work
  RAM shows in the low addresses of every bank (read, `snes/platform.py`).
- **An in-memory result:** `Patcher.apply()` returns a `State` whose
  `current` is every file's bytes (read). `output.Build.save` is what writes
  to disk, with a receipt.

## What is missing, in the order it blocks

### 1. Two images in one project

**snesai:** reads one cartridge, builds into another. Both have the same
bus addresses with different bytes.

**glorp:** `Project` has one `platform`, and `Platform.loaded` gives every
file's banks as plain bus addresses (bank `None`). `image.add_segments`
refuses two files at one address, and its message says an overlay has to be
a bank of its own (read, `image.py`, `snes/platform.py`). The way an overlay is
a bank, `meta.banks` with `loaded_from`, is for PlayStation overlays, and
`project._check_unbanked` refuses an address that does not name its bank
where banks load.

**Needed:** a way to say "this file is the source" and "this file is the
target", with their own layouts, so that an address says which it means. The
smallest reading of the existing design is that each image is a bank
namespace: `Platform.loaded` takes the name to put in each address's `bank`.
I did not check what that does to `names`, `jumps` and `lowering`, which
all hold addresses.

### 2. A target that is not an original

**snesai:** the target is built by asar and has no checksum that is shared,
and the engine goes into space of it that is empty or overlay.

**glorp:** every file a patch touches is one of the user's originals, given
and known by SHA-1; `State` copies them (read, `patcher.State`,
`output.started`).

**Needed:** a target that is made, not given: an empty image of a stated size
and fill, or a segment list with no file at all (see 5), whose free space is
declared in the map so that placement is checked against it.

### 3. HiROM, for the target

**glorp:** `Platform.loaded` raises `NotImplementedError` for any layout but
LoROM, and the platform's docstring says LoROM only (read). My
`snes.memory.rom_offset` does HiROM, and is not wired in. The handoff lists
HiROM, ExHiROM and LoROM past 4 MB as refused, and says M7's Frogger
reference is HiROM too.

**Needed:** `loaded` and `place` for HiROM, with the same address rules.

### 4. Site edits (the `site` action, now decided)

**snesai:** about 120 sites of the ten kinds above, in unmapped engine code.

**glorp:** nothing works on one instruction inside code it does not own.
`replace` needs a mapped function; variables are bytes.

**Needed.** design.md's `site` section now says it. In short:

- **Expected, by decoding:** mnemonic, **and where it goes**, and for more
  than one instruction **each mnemonic**, under a stated state (`m`, `x`,
  `db`). The state is *said* at the site, as `entry_state` already does. It
  does not have to be found by following code.
- **Changes:** at least those in the table: no-op, return (`rts` or
  `rtl`, as the call form is), retarget a jump in its bank, always, immediate
  (with a named setting), hook, call, operand, byte (with the byte
  expected), and track (check, change nothing).
- **Length rules:** the new code may be shorter, padded with `nop`, and is
  an error when longer. `nop` is the padding, and not the "stops loudly"
  fill that `replace` uses, because a site is in the middle of code that
  goes on.
- **`operand` is checked for reach:** a 16-bit absolute operand is read
  through the data bank, so a new address has to be reachable from `db`
  (snesai relies on work RAM showing in the low addresses of every bank).
  glorp's `place()` already knows which addresses are one place, so it can
  answer this.
- **A name is as good as an address** for where a hook, call or jump goes
  (see 6).

### 5. Output as segments

**snesai:** wants `(file offset, bytes)` runs for what was built, each time.

**glorp:** `Patcher.apply()` returns whole files in `State.current`. What is
written is recorded as `Written` (place and span, no bytes). I found no call
that says "what differs, as runs" (not found).

**Needed:** the result as a list of runs of the target, and no folder.

### 6. Names from outside, and what a hook returns to

**snesai:** the shims are assembled elsewhere, at fixed slots whose
addresses live in `api.inc`. A hook's shim does the displaced instructions
and then `jml`s to **addresses hand-written in the shim**: the next
instruction, or a branch's target. I read two such shims. Getting either
wrong is silent.

**glorp:** names come from the map, in YAML (`project._take_symbols`). I
found no way to bring in names from another tool.

**Needed:**
- **imports:** a plain file of names and addresses, which snesai can write
  from its own definitions, read as part of the map;
- **names for a site's own exits:** `site.next` (the address after what a
  hook took) and `site.target` (where a branch went), usable in the shim, so
  that nobody types the address;
- **proposed, not needed to match snesai:** a hook that moves the displaced
  instructions into a trampoline and returns by itself. It is the safer form.
  It needs relocation of what is taken, and refusal where the instruction
  cannot be moved (a relative branch out of range).

### 7. Build-time values, and a build that Python can run again

**snesai:** builds for each stage with that stage's bytes and the settings
the caller names, in one process, many times.

**glorp:** a project is read from files on disk (`Loader(path)`), and a
patch's value is in the YAML. `Patcher.__init__` runs
`_check_known_entries` each time. I did not measure the time.

**Needed:**
- a project built in memory, or values given as arguments of a build;
- **analysis once, apply many:** what is learned about the original (what
  jumps where) is kept and reused, and only what the values change is
  checked again. Without it each stage pays for the whole walk.

The classes (`Loader`, `Project`, `Patcher`, `State`) are importable now, so
this is not a command line gap, but nothing says the call is supported.

### 8. The coverage gate

**snesai:** `sram_scan.py` finds every access to a range of addresses in the
code, by following the code from its entries **and sweeping the rest
linearly** (which finds data that only looks like code). It says what each
finding is: a **direct** 24-bit address in the range, a **block move** with a
bank in the range, or **indirect** (through a pointer, and cannot be judged).
The build fails on a direct or block access the list does not cover, and on
a list entry with no access there. A list of places that are data, not code
(`not_sram`), settles the false hits.

**glorp:** nothing finds references by their target. `jumps` follows
**jumps** in mapped functions. The reference graph is M6 step 1 and is not
started, and the handoff says the walks in `decoder` and `jumps` are
separate and wrong in places (S1 to S5).

**Needed:**
- a query: every instruction, in these ranges, whose address, or block move
  bank, is in this range, with what it is (direct, move, indirect);
- the linear sweep for what the flow does not reach, with a way to say "this
  is data";
- **a gate that fails a build on a finding nobody accounted for,** and on an
  account with no finding;
- **indirect accesses are only reported.** snesai clears them by watching
  the range while the game is played. That is an emulator, which glorp
  will not run for the foreseeable future. The gate has to say so and not
  pretend.

### 9. Copying banks, and checking what was copied

**snesai:** copies whole banks, and checks the sound program's shape and a
routine's first instruction.

**glorp:** `copy` is accepted and does nothing (data-formats.md, handoff).
A body can include data from the user's copy by span (`ASTData.source`),
which is bytes in a function and not a bank.

**Needed:** a copy of a range of the source to a place in the target, at the
same address or another. It is checked first: by length, and for long
ranges by a checksum of the range, which design.md allows (short
checksums are what it forbids). Where a range is the other processor's
program, a shape check by name is wanted (see 10). **Where it came from is
never put in a file that is shared.**

### 10. A region that is another processor's

**snesai:** a sound program for the SPC700 sits in the same banks, copied
as data and sent to the sound chip.

**glorp:** the SNES platform has the 65816 only. `entries.Reader._check_isa`
refuses a function whose `isa` is not the machine's, so there is no way to
name a function of another processor, and no SPC700 table. A range that is
not a function has no `processor` at all (not found). The handoff's M5 row says "no
instruction set", and that M7's sound needs an answer.

**Needed for transplant:** only that such a range can be named, copied, and
left out of every walk and scan. **Needed for M7:** the instruction set.

### 11. Data written into a new bank, and its pointers

**snesai:** a stage is bytes in a new bank, with pointers repointed, and
the engine's bank byte for it changed (an operand).

**glorp:** variables set bytes in the files. Pointers in data are a hole in
plan-review.md, due M6, and M6 step 4 adds a `pointer` annotation.

**Needed:** nothing beyond 2, 4 (operand), 7 and the pointer annotation. A
stage compiler stays in snesai, and glorp is given its bytes.

## What the first version got wrong

- **A relayout that keeps addresses** (old N2) is not a separate feature. A
  `Segment` already maps any address to any file position. It needs 1, 2 and
  3.
- **Renumbering banks** (old N4) is not a feature either. snesai does it by
  listing nine operand sites and one copy. What makes it safe is the gate in
  8 (no reference into the old number is missed).
- **A region as the unit of work** (old N11) is needed by the copy and the
  scan, not by the sites, which are single instructions in unmapped code.
- **The header and checksum of a patched cartridge** (old N14) does not
  matter here: the transplant writes into the overlay of a running cartridge
  whose header is snesai's. It matters to glorp's own patching.
- **The site change list** in design.md had three kinds (no-op, call, load)
  and now has the ten that snesai uses.
- **Acceptance by byte equality** was right, and its cost was understated:
  every one of the 120 sites needs its expectation written in glorp's
  terms, and most need a name that exists first (6).

## Changes to the plan

**Taken in, 2026-12-16.** The plan as it stands is the milestone table in
[plan-review.md](plan-review.md). What changed from the proposal that was
here:

- The graph (M6 step 1) comes first, as **M5a**, with the gate (8) built
  into it, because it is what fixes S1 to S5 and sites stand on it.
- Sites come before images: **M5b** is sites (4, 6's `site.next` and
  `site.target`), **M5c** is images (1, 2, 3, 5, 6's imports, 7). The
  proposal had the two letters the other way round.
- **M6** takes the range copy into another image (9), data moved with its
  pointers (11), and a region named as another processor's (10).
- **M6b**, the transplant, is tested on made-up data shaped like snesai's,
  and not on the author's copy: no real game data is used (design.md, "The
  legal line"). Whether snesai builds through glorp is snesai's decision.
- **M6c** is new: an SPC700 back end, and snesai's loader stub and sound
  drivers rewritten in the intermediate form and assembled by glorp. asar
  is not acceptable (design.md, 2026-12-16).
- The emulator question is answered: none, for the foreseeable future.
  Traces are good enough, and emulator testing is a long-term goal.

## Still missing, at `4a12a72` (2026-12-16)

Written after the milestones through M7b step 6a were built, by reading the
code again and checking each of snesai's 119 sites against what `site` can
say. glorp's suite passed (3,322 tests). Most of the above is built:
images, HiROM, runs, the ten sites, the gate, range copies, the `processor`
annotation, imports and `Analysis`. snesai's bootstrap (both builds) and its
NES and Game Boy sound drivers build to asar's bytes in
`tests/glorp/examples/snesai_test.py`. snesai's current `asm/bootstrap.asm`,
assembled with asar, equals the bootstrap reference exactly, so that
reference is not stale. The sound drivers' references were not checked again.

**Update, 2026-12-16 (later): items 1 to 4 below are built.** `load` takes
`adc`, `and`, `cmp`, `eor`, `ora` and `sbc`, and a load of a number (item 3)
takes a new one in the width it had; `retarget` makes a `jsr` a `jmp`
(item 2); and item 4 was already there: `overwrite: true` on a `write`
patch over a copy is tested (`test_a_write_over_the_copy_says_overwrite`).
Items 5 and 6 stand.

What is left, by how sure it is:

1. **Read, `sites.py`: `load` is only `lda`, `ldx` and `ldy`** (its `LOADS`).
   One of snesai's battery RAM sites is an `adc` from a long address that
   becomes `adc #setting`. Needed: the other instructions that have an
   immediate form (`adc`, `and`, `cmp`, `eor`, `ora`, `sbc`), as snesai
   lists them.
2. **Read, `sites.py`: `retarget` needs a `jmp` already there.** One site
   turns a `jsr` into a `jmp` to another place in its bank, to skip the
   code it ran. `hook` is a 4-byte `jml`, which does not fit a 3-byte
   `jsr`. Needed: a change that makes a call a jump in its own bank.
3. **Read: a load of an immediate cannot be changed.** One site changes the
   number in an `lda #imm`. `load` refuses it (it wants an address). A
   `byte` site on the operand does it, but `byte` takes only a number,
   not a setting's name (`_byte`), which is enough for that site, as it is
   fixed.
4. **Read: nothing writes a build's bytes over data that is already
   there, at a place that varies.** snesai's stage compiler repoints entries
   in the engine's area tables, and which entry depends on the stage. A
   `write` takes given bytes into free space, and a `byte` site is a place
   and a number written in the project. It looks workable by writing each
   whole table as given bytes with `overwrite: true`, since a copy's
   target stays claimed free. **Untested:** no test writes over a copy.
5. **Not tried: the real engine.** glorp has never been run on real SMB1
   data, by its own rule. snesai has to write the project in glorp's files
   (the map and its annotations, the three site lists, the settings, the
   watched ranges, the checksums of the banks), then check that what glorp
   builds equals what `transplant.py` builds, and time it on about 320 KB.
   That check belongs in snesai and runs on the author's machine, so that no
   real data enters this repo.
6. **A limit, not a bug: indirect accesses cannot be cleared.** The gate
   reports them and says so. snesai's run-time watch of battery RAM is what
   makes "no game touches it" true, and stays snesai's.

Not needed for the transplant, listed so that they are not mistaken for
gaps:

- snesai's states (play, decks, menu, options, title, credits; about 9,100
  lines of asm) are not written in glorp. They matter only if asar is to go
  entirely. The play state holds the shims that the engine's hooks reach.
- The bootstrap's palette and font, and the sound drivers' tables, are
  baked into the examples as data. A change to `rom_build.py`,
  `nes_sound.py` or `gb_sound.py` means changing the example too, as
  `examples/snesai/README.md` says. Feeding them to a build as given bytes
  would end that, and needs nothing new.

## What I did not check

- That glorp's `names`, `jumps` and `lowering` hold up when two images share
  addresses (1). I read where addresses are created and did not read all
  that uses them.
- How long a build takes on a whole engine (7). Nobody has run one.
- Whether the patcher checks an expected value before writing a variable. The
  docs say it should, `_set_variable` does not, and I did not search the rest
  of the file.
- `overlays.py`, the loader's SNI side and `stage.py`'s compiler, beyond the
  parts named. They are snesai's and may hold a need I did not see.
