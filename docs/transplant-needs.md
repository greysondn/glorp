# What snesai needs that the plan does not have

Written 2026-12-15 at `1ad8300`, after reading design.md, plan-review.md,
handoff.md and data-formats.md, and snesai's `transplant.py`. It is a list of
needs, each with what the docs say now, so that nobody has to guess whether a
gap is known. **Everything here is proposed.** Nothing is decided until the
author moves it into design.md.

The user is `snesai`, the card game on Super Mario All-Stars. It lifts the
Super Mario Bros. engine out of one cartridge and makes it run inside a
cartridge of its own, and it injects stages into new space. It does that now
with Python and hand-found sites (`src/snesai/transplant.py`). The point of
this page is what glorp would have to add to do that job, so that snesai's
version can one day be retired.

As in the rest of glorp's docs, the numbers below are invented. The real ones
are in snesai's notes.

## What snesai does, in the terms glorp uses

1. **Read banks out of one image and write them into a different image.** The
   source is a LoROM cartridge with 32 KB banks. The target is a HiROM
   cartridge with 64 KB banks and a bootstrap of its own in its first bank.
2. **Keep every address, move only the bytes.** Bank `N` of the source goes
   into the upper half of bank `N` of the target. The CPU sees the same
   address, so no instruction in the engine changes for the move itself.
3. **Renumber a few banks,** where the target is too small to hold them at
   their old number, and change every reference to match.
4. **Turn named places into something else:** no-op an instruction, point a
   call at a shim in the target, or load a build-time value in place of a
   read of battery RAM. There are some 40 places for the battery RAM alone.
   Each is found by address, and the instruction there is decoded and
   checked first.
5. **Refuse a build if a list is incomplete.** A scanner finds every access to
   battery RAM in the engine, and the build fails if one is not in the list.
6. **Treat parts of the engine as data that runs elsewhere:** the sound
   program for the SPC700 sits in the same banks.
7. **Not write a file.** The segments are built in memory, handed to a loader
   that writes them into the running cartridge, and cleared again afterward.
8. **Take values from the caller.** The list's numbers come from a Python
   argument at build time.
9. **Inject new data into a new bank,** leaving the original alone, with
   16-bit pointers into it that the engine reads with a bank it already has.

## The needs

Each row: what snesai needs, what the docs say now, and where it would fit.
"Not planned" means that no document found says it will be built.

| # | Need | Now | Fits |
|---|---|---|---|
| N1 | A second image: read from a source, write to a target with a different layout | **Not planned.** One game's files in, a patched copy out. `copy` takes bytes from the same game | new milestone, M6b |
| N2 | An address-keeping relayout: source bank `N` to the visible half of target bank `N` | **Not planned.** The address space object is designed, with LoROM and HiROM "first" | M6b, on N11 |
| N3 | HiROM, so that the target can be described | **Refused** by the platform. The handoff says so, and that M7's Frogger reference is HiROM too | M5 follow-up, M5b |
| N4 | Move a bank to another number and rewrite every long reference into it | **Not planned.** M6 moves functions, one at a time | M6b |
| N5 | A query on the reference graph: every reference whose target is in a range | **Partly.** M6 step 1 records each reference's source, target, form and whether it is known. A query, and a build gate on its result, are not stated | M6 step 1 |
| N6 | A coverage gate: refuse the build when a reference into a range is not covered by the list | **Not planned.** `accept_possible_jumps` is the only gate | M6b, on N5 |
| N7 | A site: change one decoded instruction in a function glorp does not own | **Decided** (2026-12-15, the author): the action `site`, written in design.md under "Actions". Not built | M6b, and in place so it can come first |
| N8 | Retarget one reference to a name, without moving what it pointed at | **Not planned.** M6 step 5 rewrites references only as part of moving an entry | M6b |
| N9 | Names that come from outside: shims in the target, written in another assembler | **Not planned.** Names come from the map. snesai's are in an `.inc` file | M6b |
| N10 | A region that is code for another processor (the SPC700), skipped by the decoder and the scans | **Open.** "SPC700: no instruction set." Needed by M7 as well | M5b, region kind |
| N11 | A region as the unit of work: "these banks are code, entered here, in this state" | **Not planned.** The map is functions. A whole engine is hundreds of kilobytes | M6, M6b |
| N12 | Output as segments (target address and bytes), not only files, written to a live cartridge and cleared | **Partly.** SNI is named as a transport. Clearing is not stated | M3 transport, M6b |
| N13 | The build callable from Python, with named values from the caller | **Unknown.** The docs describe the command. I did not find a statement that the same build is a library call | M3, M6b |
| N14 | A whole new cartridge: header, size, map mode, battery RAM size, checksum | **Partly.** "A patched cartridge's checksum is left wrong". Growing an image is "a separate, later piece" | M5b |
| N15 | Move a data blob to a new place and repoint its 16-bit users, leaving the original | **Partly.** "Data references" is a hole, due M6, and M6 step 4 adds a `pointer` annotation. Moving data and not only code is not stated | M6 |
| N16 | An acceptance test that is not a made-up game | **Not planned.** The rules say tests use traces | M6b, needs the author |

### N7, the site action (decided, not built)

design.md says that a patch which turns instructions into no-ops to disable a
check "is a function rewrite in disguise" and should become a real
replacement. For a function glorp owns, that is right. snesai's case is the
other one: an engine of hundreds of kilobytes, and some 40 single
instructions in it to change. Replacing 40 whole functions to change 40
instructions is not what anyone would want, and lifting them to do it brings
every risk in the handoff.

**Decided, and written into design.md (named `site`, because `patch` already
means what, to what and when).** The proposal, as it was put to the author:
an action of its own, that is the same rule as
`replace` at the size of one instruction. It names an address, says the
instruction expected there as decoded (never as bytes), says the change
(`no_op`, `call: NAME`, `load: VALUE` into the same register) and states why.
It is strictly in place, so it is the first level of injection and costs
nothing in M6. A change that is longer than the instruction is refused, as a
replacement is. Written so, it is the stated intent the design asks for, and
the receipt records the place and never the bytes.

Widths matter: the length of an instruction on the 65816 depends on the
state at that address, so the expected instruction is decoded under the state
the map gives there, and a missing state is asked for, not guessed.

## Changes to the plan

### Before M6 (not new, but the order matters)

- Fix S1 to S7, as the handoff proposes. N5 and N6 stand on the same graph
  that fixes them.
- **Decide about an emulator.** N16 and M6's own "done when" both need one. I
  see no way to say that a transplant works without it.

### M5b: the 65816 for a whole cartridge (new, small, before M6)

**Proposed.** Done when a made-up HiROM cartridge can be described, read
and written, and its header and checksum come out right:

- HiROM, ExHiROM and LoROM past 4 MB are accepted (N3), with the address
  space object from design.md converting in both directions;
- header and checksum written, battery RAM size and map mode settable (N14).
  The code for the header and checksum exists in `glorp.snes.header` and is
  checked against real images, but it is not wired to the output;
- a region kind for code of another processor, which the decoder, jump check
  and scans leave alone (N10);
- `snes.ram` is retired or rebuilt. Nothing uses it, and it is wrong.

### M6: repoint, with two changes

- **Step 1 (the graph) also gets a query and a gate** (N5): every reference
  whose target is in a range, with its form and whether known, and a way to
  fail a build on one that is not accounted for. This is small if the graph
  is built for it and awkward if it is added after.
- **The unit may be a region** (N11): "banks 3 to 12 are code of this
  processor, entered at these places in this state". A function map for a
  whole engine is not wanted, and the decoder reads straight on past returns
  today (the handoff's M2 row), which is the wrong behaviour for a region
  that is mostly code. The region should be walked from its entries and the
  rest reported as unreached, not decoded.
- **Step 3 (`copy`) takes a region** and can name a *source image* (N1).
- **Step 4 (moving) can move data,** with its pointers (N15).

### M6b: transplant (new milestone)

**Proposed.** Between M6 and M7, because M7's NES and Game Boy work needs the
same two pieces (a second image, and sites in code that glorp does not own).

| | Milestone | Done when |
|---|---|---|
| M6b | Transplant | a made-up LoROM game, entered from a made-up HiROM host, runs on the trace with its banks at their old addresses and its listed sites changed. On the author's machine, snesai's own engine banks come out of glorp byte for byte as they come out of `transplant.py` |

What it is made of:

1. **A second image** (N1). A project names a source and a target, each with
   its own layout. `copy` and `use` say which.
2. **A relayout that keeps addresses** (N2), and one that renumbers (N4), both
   as one rule and not as a set of moves. The renumbering rewrites every
   reference into the bank, as M6 step 5 does for an entry, and the coverage
   gate proves there is none that it missed.
3. **The `patch` action** (N7), and a retarget of one reference to a name
   (N8). A site list is a data file in the same shape as the others: no
   bytes, only places, the expected instruction and what to do.
4. **Names from outside** (N9): an imports file of plain names and addresses,
   so that a call can be pointed at a shim that something else assembled.
5. **A coverage gate** (N6): "no reference into this range may be left out of
   the list", failing the build and printing each one that is. snesai's
   scanner is the reference for what it must catch.
6. **Output as segments** (N12) and a build that Python can call with named
   values (N13). The command stays, over the same call.

The acceptance test (N16) is the only one that cannot use made-up data. It
**must run on the author's machine only,** reading the user's own copy, and
nothing it reads or writes may go into any repo. snesai's `rom_leak_check.py`
is the check before any commit.

### M7: unchanged, with a note

M7's sound work needs the SPC700 (N10), and its Frogger reference is HiROM
(N3). Both are done by M5b if M5b is done.

## What I did not check

- I did not read `project.py`, `patcher.py` or `layout.py` for what they do
  now beyond their docs. A need marked "not planned" may be half there in
  code.
- N13 may already be true. The command could be a thin layer over a Python
  call. The docs do not say so.
- I assumed one build per target. snesai also builds state blobs and a
  bootstrap with asar, and glorp is not expected to replace that.
- The size of M6b is a guess. N1, N2 and N4 are the parts that could grow.
