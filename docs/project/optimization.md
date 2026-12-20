---
description: What the compilers tidy now, and what they might.
---

# Optimization

**Wanted.** Everything here is opt-in. snesai's builds are compared byte for
byte with shipped blobs (`tools/glorp_check.py`), so each pass has a switch,
and off is the default.

1. **Dead code elimination.** First, because it is safe: glorp's analysis
   already knows what is reachable. Includes unreferenced functions, data and
   unreachable branches. A function named in the map is a root, never
   removed.
2. **Compile time calculation.** Constant folding (constants are already
   worked out in operands and data), then evaluating code that builds a
   table. A `*` for constants is missing.
3. **Optimization per platform.** After the first two. Peephole passes
   written by each machine's package, from rules such as a store of zero, a
   needless `sep`/`rep`, or a load that follows a store of the same place.
   A pass may not move a labelled instruction, change a timing the map marks,
   or touch machine level code that a person wrote (their instructions are
   theirs; see "Actions" in [What glorp is for](../why/purpose.md)).

What each compiler writes today, and the passes that would take the waste
out, are in [Optimization](optimization.md) (none built).

**Open:** whether a pass runs on the portable tree, the machine tree, or
both; how a test proves a pass changes the cost and not the meaning (the
traces in `tests/glorp` are the way, since there is no emulator).

program:

- **Registers tracked** (`isa/w65816/registers.py`): A, X and Y a byte at a
  time and the carry, through a run of instructions. A load of a number or a
  `clc` or `sec` that is so already is left out, a store of zero is `stz`
  where the operand allows one, and a load of a number that another register
  holds is a transfer (idea 9, in part).
- **Constants** (idea 1, in part): a product by a power of two is a shift; by
  a number with few bits set it is shifts and adds from the top bit; an
  unsigned quotient or remainder by a power of two is a shift or a mask. Each
  is used only when it is no bigger than the loop that multiplies. A division
  by another number, and a signed one, is still the loop.
- **Direct page** (idea 8, in part): where a body is entered with `dp` known
  to be on a whole page, a variable of the low RAM in that page is reached by
  a one byte address, and stepped in place (`inc`, `dec`) as an absolute one
  is. Nothing says `dp` or `db` to a body the map gives no `entry_state`, so a
  project turns it on by saying them.

Not built from this list: calls by `jsr` within a bank, indexed forms for an
array walked in a loop, and the passes that are not about addressing.

The ground rules are those of the list this grew from and do not change, but the first
did not hold for the tidying pass and these (they are on); snesai's
byte-for-byte checks are of what a person wrote as `asm.*`, which no pass
touches:

- **Every pass is opt-in and off by default.** snesai compares its builds
  byte for byte with shipped blobs (`tools/glorp_check.py`), so no pass may
  change an existing build unless it is switched on, per project, per
  function or per pass.
- **Machine level code that a person wrote is theirs.** A pass works on what
  the portable compilers wrote, and on nothing the author spelled as `asm.*`
  (a pass may read it to learn what it clobbers; it may not rewrite it).
  Labels, and anything the map pins to an address or a length, stay put.
- **Faster is not an error.** Design.md already says timing is an aim: a
  pass that saves cycles never needs a diagnostic, and a function with a
  timing contract can still be padded back to it.
- **A pass is proved against the traces.** `tests/glorp/portable` runs a
  lowered body on a model of the machine beside Python's reading of the same
  program, over random programs, and compares every access, call, result and
  kept register. A pass is accepted when the same tests pass with it on, and
  a second test says it made the code smaller or faster on a fixed set of
  programs (so a pass that does nothing is noticed).

## The ideas, in the order they are worth building

"Where" says which level a pass works on: **portable** (the checked tree,
before a processor is chosen) or **machine** (the instructions one
processor's compiler wrote).

### 1. Fold and strength-reduce constants (portable)

Constants in operands and data are already worked out. Not yet:
`2 * 8 + 1` as an expression, `x * 2**n` as a shift, `x // 2**n` and
`x % 2**n` as a shift and a mask (unsigned only, or signed with the
correction), `x + 0`, `x * 1`, `x & 0xFF` on a value already known to fit,
`not not x`, a comparison of two constants. It needs `*` for constants,
which is also missing. Cheap, safe, machine independent;
the checker already knows every value's type, so it knows the widths.
**Needs:** nothing new.

### 2. Know how wide a value really is (portable, then both compilers)

The compilers keep a `UInt8` in a 16-bit slot and mask with `and #$ff` after
every add. A range for each value (a type's own range, narrowed by a
constant, by a mask or by a compare that dominates it) says when the mask
cannot matter: `i + 1` where `i < 5` was just tested; `seen_u8 + 1` stored
straight into a `UInt8`, where the store takes the low byte and the mask is
done by the store itself. It also says when an add needs no carry clear
(the first add after a constant) and when a 16-bit compare could be 8-bit.
**Needs:** a range per checked node, held beside `Checked.types`. The same
facts drive 3, 6, 9 and 13, so it is worth doing first among the larger
ones.

### 3. Stop spilling: keep the last result in the accumulator (machine)

Every intermediate is stored to a stack slot and loaded again, even when it
is the next instruction's operand. Track "A holds this value" and "slot N
holds this value", and drop a load that finds A already holding what it is
about to load (`sta stack(5) / lda stack(5)`), and a store whose slot is
never read again (dead store, see 11). On the 65816 this is the largest
single saving in ordinary code: two instructions in three of the arithmetic
above. On MIPS the equivalent is giving a temp a register for its whole
life instead of a fresh one each time (the compiler already uses
`v1`/`a0`, so it is already close).
**Needs:** the `Effects` each instruction set already writes (what it reads
and writes, flags as `p.c`), so liveness can be written once.

### 4. A leaf function does not need a frame (machine)

The open and the close (nine instructions each in the sample) save P, A, X
and Y, then move the stack pointer for the temps. Three separate savings,
each opt-in:

- **Save only what the body clobbers.** Today all four are saved because the
  convention says the function keeps them. If the body never writes X, X is
  not saved. The `Effects` already say which registers a body writes; calls
  count as writing whatever the callee's declared convention says.
- **No temps, no frame.** When idea 3 leaves no stack slots, `tsc / sbc /
  tcs` and its undo both go.
- **Direct page scratch for a leaf.** A leaf function with a few temps can
  keep them in a reserved run of direct page (`lda dp` is 3 cycles and 2
  bytes, `lda stack` is 4 and 2, `lda long` is 5 and 4), because nothing it
  calls can overwrite them. A map entry would reserve the run.

**Needs:** a convention the map can name ("this function's callers need
only A kept") or a whole-program view of what each function really
clobbers (the layout step already sees every function).

## 7. Fewer mode switches (machine)

`sep #$20 / lda long / rep #$20 / and #$ff` is a byte load made into a
16-bit value, one switch pair per access. Two passes, both from the state
facts glorp already carries for decoding (`m`, `x`, `db`, `dp`):

- **Group** consecutive 8-bit work into one `sep`/`rep` region.
- **Drop** a switch when the state is already what the next instruction
  needs (the caller's `sep #$30` before a `jsr` whose callee is entered in
  8-bit mode is already written from the callee's known entry; the pair
  after it is the part that can go when the caller's next code is 8-bit
  too).

**Needs:** a small dataflow over the function's own flow; the decoder has
the lattice.

## 8. Cheaper addressing where the bank and page are known (machine)

`lda long(seen_u16)` (4 bytes, 5 cycles) is written because a variable's
bank is not assumed. The state carries `db` and `dp`; where the data bank is
known at that point and the variable is in it (or in the low 8 KB mirror of
a bank `00`-`3F` when the data bank is one of those), the absolute form
(3 bytes, 4 cycles) is the same access. Likewise a variable in the current
direct page is `dp` (2 bytes, 3 cycles). A **profile-free hot variable
rule** could rank variables by use counted per loop depth and offer the
top few direct page slots.
**Needs:** the data bank to be declared at entry (a map fact) or set by
the program in a way the state can follow.

## 9. Small peepholes (machine, one rule file per processor)

Written by each machine's package, as was already said. A first set
that the samples above show or imply:

| Pattern | Becomes | Needs |
|---|---|---|
| `sta X / lda X` | `sta X` | A not changed between |
| `lda #0 / sta X` | `stz X` | A dead after |
| `clc / adc #1` | `inc a` | carry dead after |
| `sec / sbc #1` | `dec a` | carry dead after |
| `lda X / cmp #0` | `lda X` | only zero and negative read |
| `rep #$20 / sep #$20` | nothing | mode not read between |
| `and #$ff` after an add whose result is stored as a byte | nothing | the store keeps only the low byte (see 2) |
| `jsr f / rts` | `jmp f` | no epilogue between (see 4) |
| `tsc ... tcs` with the pointer unchanged | nothing | stack unused between |

MIPS has the same shape: `lui at` repeated for one global within a block is
done once while `at` is not written in between; `addu x, y, zero` becomes
the move it is. A pass may not move a labelled instruction or cross a
branch target.

## 10. Fill delay slots (machine, MIPS)

The emitter says it itself: "Lowering puts nothing in a delay slot but a
no-op". A branch's slot can take the instruction before the branch when it
does not feed the branch's condition; a load's delay can take the next
independent instruction. The hazard rules (`hazards.py`) already say what
may not follow what, in the same words for the game's code and ours, so the
check that a fill is legal exists. Up to four no-ops in the loop above would go.
**Needs:** the register read and write sets for MIPS (`Effects`).

## 11. Dead code, dead stores, unused locals (portable and machine)

First on the older list and still first for safety. Beyond unreachable code and
unreferenced functions: a local that is written and never read, a store
whose value is overwritten before any read (including the stack-slot
stores 3 leaves behind), and a branch whose condition the ranges of 2 decide
at compile time. A function named in the map is a root and is never
removed.

## 12. Share exits and identical code (machine and layout)

- **Cross-jumping.** Each `return` in a body writes its own epilogue (nine
  instructions above). With more than one return, jump to one copy.
- **Identical function folding.** Two functions with the same bytes after
  relocation share one (not when the map pins both, or when a pointer to
  either is compared).
- **Tail merging of data.** A string that ends another string (`"END"` in
  `"THE END"`) is stored once, as a charset-aware suffix; identical
  literals and tables are stored once. The data side of this is cheap
  because data is already placed by glorp.
- **Placement as packing.** Free space placement could pack best-fit
  decreasing rather than first-fit, which matters when a project is close to
  full (snesai's states are pinned contiguous from 0xC10000, so they are
  already exactly packed; this is for unpinned code).

## 13. Evaluate at compile time what the program computes once (portable)

`@constant()` already exists for values. The larger step is a pure function
called with constant arguments, or a table built by a loop (a sine table, a
square table, a lookup that replaces a multiply, a charset's inverse), run
by the checker's own meaning of the program and its result put into data. The
meaning exists: the tests already run a body under Python's reading of the
same program and compare it with the machine's. Promoting that reading from
a test oracle to a build step gives glorp compile time evaluation for the
price of a purity check (no reads of mutable memory, no calls that are not
themselves pure, a step limit) and a rule that the output must fit its
declared type. The older list asks for the first half of this ("evaluating
code that builds a table").
**Needs:** the evaluator pulled out of `tests/glorp/portable/random_program`
into the package, and a decorator naming what is meant to run at build.

## 14. Loops (portable)

After 2 and 13. Each needs a proof, so each is opt-in per loop with a
decorator rather than a global switch:

- **Count down to zero** when the counter is used only to count and its
  order does not show: the test becomes the zero flag the decrement already
  set, and the compare goes.
- **Hoist** a value that does not change in the loop (the MIPS `lui` above
  is the cheap case).
- **Unroll** a loop with a small constant trip count, for a stated size
  budget (a map says how many bytes this function may grow by).
- **Inline** a leaf called once. `@inline` exists and is manual; the same
  decision could be made for a function called from exactly one place.

## 15. Calls (machine)

The sample call writes arguments to the stack, loads them back into
A, X and Y, swaps the direct page (`phd / pea / pld`) and switches mode on
both sides. With the convention known at the call (glorp has the callee's
`entered` facts), arguments that are already values in A or in a slot the
callee reads can be left where they are, and the direct page swap is
needed only when the callee uses direct page at all. Highest risk of the
list, because it changes how two functions meet: do it only behind a
per-callee map flag, and only after 3 and 4 have shown how much of the
cost is really there.

## Order and cost

| Order | Idea | Level | Effort | Risk |
|---|---|---|---|---|
| 1 | 11 dead code and stores | both | small | low |
| 2 | 1 constants | portable | small | low |
| 3 | 5 portable branches use the layout's own | machine | small | low |
| 4 | 9 peephole rules, the first few | machine | small each | low |
| 5 | 6 `cmp` for compare | machine | small | low |
| 6 | 3 keep the accumulator | machine | medium | medium |
| 7 | 2 ranges | portable | medium | medium |
| 8 | 4 leaf frames | machine | medium | medium |
| 9 | 7 and 8 mode switches, cheaper addressing | machine | medium | medium |
| 10 | 10 delay slots | machine | medium | low |
| 11 | 12 sharing and packing | layout | medium | low |
| 12 | 13 compile time evaluation | portable | large | medium |
| 13 | 14 loops, 15 calls | both | large | high |

The first five need nothing that is not already in the tree; they are
rules over facts glorp has (`Effects`, the state lattice, the layout's
branch lowering). The order is the author's to change: it is cheapest
first, not most valuable first. If it is value that counts, 3, 4 and 7
are where the 65816 samples above lose the most.
