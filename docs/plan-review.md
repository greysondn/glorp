# Review of the plan

Made 2026-12-15 against `design.md`, `data-formats.md`, the code at f2f9d7a,
the game notes and the translators in `snesai`. The twelve decisions it first
asked for were made the same day and are written into design.md. What is
left is below. When something here is settled, write it into design.md and
delete it here. When this page is empty, delete the page.

## Questions still open

| Question | Leaning | Needed by |
|---|---|---|
| Over what span is timing surplus eaten? | between synchronising points, so fast functions can pay for slow ones | M7 |
| What is the least length that may have a shared checksum? | none yet. Real functions may not be measured (design.md, 2026-12-16), so decide by argument, or on made-up and `snesai`'s own code. M5c's `copy` refuses one under 0x1000 bytes until this is settled | M3 |
| Is the proposed verifier right? | as written in [intermediate-language.md](intermediate-language.md); for M3's PS1 bodies the registry, layout and patcher keep 1, 2, 3, 6's hazards and 7. 4 and 5 are nothing on MIPS, and 8 waits for something that writes files to share. On the 65816 widths and banks are refused as each instruction is encoded | M6 |

## Holes that need design

| Hole | Why it matters | Needed by |
|---|---|---|
| Data references | moving code misses pointers held in data, which the graph never sees | M6 |
| Interrupts | who may clobber what and re-entry. M5 settled only lowering's side: nothing live below the stack pointer, and a handler must not assume the data bank | M6 |
| Feasibility gate | "can outrun the original" is false for measured double-speed GBC games; load decides | M7 |

## Where the code differs from the plan

Each of these was run or computed, not only read.

| Found | Effect |
|---|---|
| `RAMSegment` | every address in a segment is one shared byte object: write 0x5A at 3 and 9 reads 0x5A |
| `SnesSystemRam` | cannot be built: IndexError |
| A patched cartridge's header | keeps the checksum it had, which is then wrong |

Also seen by reading:

- `snes.ram` mirrors bank 0x7E onto 0x7F, though they are two halves of the
  128 KB, mirrors the low 8 KB into 0x7F, and mirrors 0x4200 to 0x5FFF where
  it means the expansion window at 0x6000. The design already says this
  byte-by-byte model is not the one to build on.

## Order of work

**Decided:** MIPS I, then the 65816. **Decided (2026-12-16, by the author):**
the milestones below, in this order, with what `snesai` needs
([transplant-needs.md](transplant-needs.md)) worked in. Each one ends in a
test, and a test on a trace is enough (see "Testing without an emulator" in
design.md). Made-up games only.

| | Milestone | Done when |
|---|---|---|
| M0 | Repair the front end | **done**: tested in `tests/glorp/lexparse` |
| M1 | Nodes, printer, parser for the machine level | **done**: print and parse round-trips, tested in `tests/glorp/lexparse` |
| M2 | MIPS I registry, decode, encode, layout | **done**: a function rebuilds byte-identical, tested in `tests/glorp/layout_test.py` |
| M3 | Map loader, resolver, `use`, `replace`, the command | **done** on the trace: a hand-written body, applied by the command, runs on `tests/glorp/mips_trace.py`. The transport to a running game moves to the long-term goal below |
| M4 | Portable level, lowering to MIPS I | **done**: an M3 body rewritten as portable behaves the same on the trace, tested in `tests/glorp/portable` |
| M5 | The 65816 through the same interfaces | **done** on a made-up LoROM, on the trace: tested in `tests/glorp/snes`. `snes.compiler`'s table is gone. Most patches of a real game will need more map or `accept_possible_jumps` |
| M5a | One graph of known code and references, and the safety bugs | **done** (2026-12-16): the recipe of each of S1 to S7 in the handoff is refused; a fuzz run with several made-up functions that enter each other, and writes into code, finds no jump that was let through; the gate refuses a made-up access nobody accounted for, and an account with no access |
| M5b | `site` | **done** (2026-12-16): each of the ten kinds of change works on made-up code, on the trace, and each is refused when the expected instruction is not there or a known entry lands in it |
| M5c | Images | **done** (2026-12-16): a made-up LoROM source and a made-up HiROM target are named in one project with their addresses told apart; a bank is copied from one to the other and checked; the result comes out as runs; the build is run from Python, with values and imported names, several times over one analysis |
| M6 | Repoint | a function moved in a made-up game runs the same on the trace as the original, on memory the map knows; moving it back gives the original bytes; every kind of reference has a test that planting a miss fails |
| M6b | Transplant | a made-up source cartridge and made-up site lists, shaped like `snesai`'s (banks copied into a HiROM target, a bank renumbered, sites of all ten kinds, a sound program region, a stage in a new bank with its pointers), give the runs worked out for them by hand, and the gate refuses a planted access the lists miss |
| M6c | SPC700, and `snesai`'s code in the intermediate form | glorp assembles `snesai`'s loader stub and sound drivers, rewritten in the intermediate form, with no asar, and what it builds matches asar's build of the originals or differs only in ways that are explained |
| M7 | Translation and sound, 6502 and then SM83 | made-up 6502 and SM83 programs, translated, run the same on a trace of their own processor and on the 65816 trace, and each translation rule matches a model of the source processor from many starting states |

What each milestone holds:

- **M5a** is step 1 of M6 brought forward, because it is what fixes S1 to
  S5, and because sites and the gate both stand on it. One graph replaces
  the separate walks in `decoder` and `jumps`. It starts from every entry
  of the map and of the header (vectors and a PS-X EXE's initial PC are
  known entries), works on current bytes, and follows again what a write
  into code changed. The gate of transplant-needs.md section 8 is built in:
  a query for every access whose address, or block move bank, is in a
  range, marked direct, move or indirect; a linear sweep of what the flow
  does not reach, with a way to say "this is data"; and a check that fails
  on a finding nobody accounted for and on an account with no finding.
  Indirect accesses are only reported, and the report says so. S7 is fixed
  here, by checking the last slot of every known way in against the new
  first instruction. S6 is stopped here, by refusing an edited body with an
  indirect jump whose offsets changed; M6 lifts the refusal.
- **M5b** is the `site` action of design.md, with `site.next` and
  `site.target`. A hook that moves what it takes into a trampoline is
  proposed and not part of it.
- **M5c** is sections 1, 2, 3, 5, 6 (imports) and 7 of transplant-needs.md:
  two images in one project, a target that is made and not given, with its
  free space in the map, HiROM in `loaded` and `place`, the result as runs,
  names imported from a plain file, a project built in memory with values
  given to a build, and analysis kept and reused across builds, checking
  again only what the values change. M7 reuses the two images, the made
  target and HiROM. Copying a range into another image, checked by length
  and, from 0x1000 bytes, by checksum, came forward into M5c, because its
  done line needs it.
- **M6** is steps 2 to 7 of the handoff's M6. Moving moves data too, with its pointers. The old place to new place map
  fixes S6 and lifts M5a's refusal. A range can be named as another
  processor's, copied, and left out of every walk.
- **M6b** is the transplant itself, on made-up data. Whether `snesai` then
  builds through glorp is decided in `snesai`.
- **M6c** is the long-term plan of design.md for asar. M7's sound waits on
  it. M7's translation of logic does not.

**Long-term goal, not a milestone:** testing on an emulator. Recorded runs,
the transport to a running game, free space from play, and comparing M7
with `snesai`'s Excitebike and Frogger all wait on it.

The `snes.ram` rows above are left: nothing in M5 uses that code.
