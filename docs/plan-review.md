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
| What is the least length that may have a shared checksum? | none yet; measure on real functions | M3 |
| Is the proposed verifier right? | as written in [intermediate-language.md](intermediate-language.md); for M3's PS1 bodies the registry, layout and patcher keep 1, 2, 3, 6's hazards and 7. 4 and 5 are nothing on MIPS, and 8 waits for something that writes files to share. On the 65816 widths and banks are refused as each instruction is encoded | M6 |

## Holes that need design

| Hole | Why it matters | Needed by |
|---|---|---|
| Data references | moving code misses pointers held in data, which the graph never sees | M6 |
| Hardware vectors | a vector into the middle of a replaced function is not noticed, with or without `accept_possible_jumps`, unless the map has an `inner_entry` there. The header gives them, so they could be known entries | the first patch of a real SNES game |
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

**Decided:** MIPS I, then the 65816. **Proposed:** the milestones. Each one
ends in a test.

| | Milestone | Done when |
|---|---|---|
| M0 | Repair the front end | **done**: tested in `tests/glorp/lexparse` |
| M1 | Nodes, printer, parser for the machine level | **done**: print and parse round-trips, tested in `tests/glorp/lexparse` |
| M2 | MIPS I registry, decode, encode, layout | **done**: a function rebuilds byte-identical, tested in `tests/glorp/layout_test.py` |
| M3 | Map loader, resolver, `use`, `replace`, RAM transport | a hand-written body runs in a PS1 game. **Built but for the transport**, with the command and the parking stub, and tested on a trace. Waiting on: permission to run an emulator |
| M4 | Portable level, lowering to MIPS I | **done**: an M3 body rewritten as portable behaves the same on the trace, tested in `tests/glorp/portable`. Not run on a console or an emulator |
| M5 | The 65816 through the same interfaces | a body runs in a SNES game; `snes.compiler`'s table is gone. **Done on a made-up LoROM**, on a trace: tested in `tests/glorp/snes`. A lowered body was also put in a temporary copy of a real LoROM and called on the trace, with none of the game's code run. Not run with a real game, an emulator or a console, and most patches of a real game need more map or `accept_possible_jumps` |
| M6 | Repoint | a moved function's recorded run shows no unexplained difference |
| M7 | Translation and sound, 6502 and then SM83 | matches snesai's Excitebike, then Frogger |

The `snes.ram` rows above are left: nothing in M5 uses that code.

**Proposed, not agreed:** [transplant-needs.md](transplant-needs.md) lists,
from a reading of both codebases, what snesai needs that this table does not
have. It suggests M5b (images) and M5c (sites) before M6, and M6b
(transplant) between M6 and M7. The `site` action in design.md is decided.
