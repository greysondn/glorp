# Review of the plan

Made 2026-12-15 against `design.md`, `data-formats.md`, the code at f2f9d7a,
the game notes and the translators in `snesai`. The recommendations are
**proposed**. When one is decided, write it into design.md and delete it
here. When this page is empty, delete the page.

## Decisions needed

### 4. What does the timing contract promise?

"An unaudited function is safe" by eating cycles does not hold in general:

- a translation can be slower, and then there are no cycles to eat (the
  Frogger run drifts 14 frames through slower screen set-up);
- a function's cycles depend on its path, so one total is not its budget;
- padding changes lengths, lengths change branch forms, and those change
  cycles, so padding and layout depend on each other.

**Recommend:** promise exact cycles for annotated functions only, frame-level
parity elsewhere, and report any overrun.

### 5. May named values hold a game's instruction bytes?

"The legal line" says original bytes are never shared. Both documents allow
a shared map entry whose `default` value is the original instruction.

**Recommend:** no. `default` means "restore from the user's copy". An
expected value is stored as a checksum.

### 6. What room may `replace` use?

It may use "the empty space after" a function. The occupancy rules say
allocate only from **free**, and empty is not free. It also makes an exact
fit an error ("not smaller than"). Zero fill is BRK on the 65816, and a jump
into the middle of the old body lands in it.

**Recommend:** the extent plus space marked free, an exact fit is allowed,
the fill is the processor's to say, and known inner entries are an error.

### 7. When is a compilation unit emitted?

"All or nothing" is said to remove contamination tracking. It does not: if A
calls B, B is bound but not emittable, and A is emitted, then A calls
nothing.

**Recommend:** a unit is emittable when everything it references is declared
or is itself emittable. Work that out to a fixed point before layout.

### 8. Is an unresolved indirect jump an error, or an unknown?

"Jumps whose target is not in the instruction" says error. The trace rules
say unknown is never an error, and step 2 of the ladder needs neither.

**Recommend:** unknown while reading and for an in-place rebuild. An error
for repointing and translation, unless a run-time dispatch table covers it.

### 9. Are range ends inclusive or exclusive?

`data-formats.md` is exclusive (one region ends at 0x10000 and the next
starts there). `machine.memory.MemoryRegion` is inclusive, and is built.

**Recommend:** exclusive in files and code, changing `MemoryRegion` in its
own commit.

## Holes that need design, after those

| Hole | Why it matters | Needed by |
|---|---|---|
| Identity of the input image | every address is wrong on another revision; functions have no `versions` | M3 |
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
| `builtin_init`, so `compile` | always raises: `lda` and `sta` are unwritten |
| Reset vector $00:8000 | is file offset 0, and code is written at file offset 0x8000 ($01:8000) |

Also seen by reading: `snes.compiler` has its own opcode table and mode enum
beside `isa.w65816`, against "one table".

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
| M6 | Repoint | a moved function's recorded run stays in step |
| M7 | Translation and sound, 6502 and then SM83 | matches snesai's Excitebike, then Frogger |

The SNES rows above are not repaired in M0: M5 replaces that code.
