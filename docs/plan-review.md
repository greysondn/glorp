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
| Are the proposed node details, spelling and verifier right? | as written in [intermediate-language.md](intermediate-language.md) | M1 |

## Holes that need design

| Hole | Why it matters | Needed by |
|---|---|---|
| Identity of the input image | every address is wrong on another revision, and `original` values rest on it; functions have no `versions` | M3 |
| One address type (space, bank, offset) | files use bare integers, PS1 addresses have three segments (KUSEG, KSEG0, KSEG1), translation has two machines at once | M2 |
| Output | no patch format, checksum fix-up, ROM growth or bank allocation | M3 |
| How a person runs it | no project file, command or order of loading | M3 |
| Data references | moving code misses pointers held in data, which the graph never sees | M6 |
| Free-space grades in the file | the design requires grades and the format has only `free` | M3 |
| Annotations: no return, inner entry | inline-table jump engines never return after the call; `replace` must know inner entries | M3 |
| Interrupts | who may clobber what, re-entry, widths on entry | M5 |
| Writing live PS1 code | the instruction cache can hold the old code, the write can land mid-execution, and overlays reuse addresses | M3 |
| Feasibility gate | "can outrun the original" is false for measured double-speed GBC games; load decides | M7 |
| MIPS load delay and HI/LO hazards | only branch delay slots are in the plan | M2 |
| MIPS code fields | SYSCALL, BREAK and COPz have fields outside the "closed" vocabulary, so decoding them loses bits | M2 |
| Patch shape | the example names no variable, and calls its condition a guard | M3 |

## To check against the legal line

- `gbc.memory.OAM_DMA_STUB` holds ten bytes of machine code, described as
  the routine games copy to high RAM. It is the widely documented routine,
  but it is stored game-style code in the package, and the Game Boy logo
  was left out for less. Keep it, or build it from the instruction table
  when there is an assembler. It is not pushed yet.

## Where the code differs from the plan

Each of these was run or computed, not only read.

| Found | Effect |
|---|---|
| A file ending in a newline or a space | the lexer raises IndexError |
| Two calls in one body, or two functions | the parser refuses them |
| A call at top level | silently dropped |
| A dedent of several levels | one DEDENT is emitted for all of them |
| `#`, digits and `.` | not lexed, so step 2 text cannot be read |
| 65816 immediate width with `m` | backwards: 2 bytes where 3 are right, and the reverse |
| `sep`, and the native-mode macro | do not update the tracked state |
| `RAMSegment` | every address in a segment is one shared byte object: write 0x5A at 3 and 9 reads 0x5A |
| `SnesSystemRam` | cannot be built: IndexError |
| `builtin_init`, so `compile` | always raises: `lda` and `sta` are unwritten |
| Reset vector $00:8000 | is file offset 0, and code is written at file offset 0x8000 ($01:8000) |

Also seen by reading:

- `snes.compiler` has its own opcode table and mode enum beside `isa.w65816`,
  against "one table";
- `snes.ram` mirrors bank 0x7E onto 0x7F, though they are two halves of the
  128 KB, mirrors the low 8 KB into 0x7F, and mirrors 0x4200 to 0x5FFF where
  it means the expansion window at 0x6000. The design already says this
  byte-by-byte model is not the one to build on.

## Order of work

**Decided:** MIPS I, then the 65816. **Proposed:** the milestones. Each one
ends in a test.

| | Milestone | Done when |
|---|---|---|
| M0 | Repair the front end | every front-end row above has a passing test |
| M1 | Nodes, printer, parser for the machine level | print and parse round-trips |
| M2 | MIPS I registry, decode, encode, layout | a function rebuilds byte-identical |
| M3 | Map loader, resolver, `use`, `replace`, RAM transport | a hand-written body runs in a PS1 game |
| M4 | Portable level, lowering to MIPS I | an M3 body rewritten as portable behaves the same |
| M5 | The 65816 through the same interfaces | a body runs in a SNES game; `snes.compiler`'s table is gone |
| M6 | Repoint | a moved function's recorded run shows no unexplained difference |
| M7 | Translation and sound, 6502 and then SM83 | matches snesai's Excitebike, then Frogger |

The SNES rows above are not repaired in M0: M5 replaces that code.
