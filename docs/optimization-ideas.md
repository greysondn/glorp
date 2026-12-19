# Compile-time optimizations: ideas, none built

Written 2026-12-18. Nothing here is implemented. It is the "Optimization"
section of `language-todo.md` (section 6) with the detail behind it: what the
compilers write today, where the waste is, and what could take it out
before the program runs.

**Status, 2026-12-19: what is built since.** The 65816 compiler has a tidying
pass (`isa/w65816/tidy.py`: forwarding, dead writes, joined mode switches,
`inc`/`dec`, shorter jumps), and these on top of it, all on by default, as the
tidying pass is, and each run on the trace against Python's reading of the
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

The ground rules are the ones in section 6 and do not change, but the first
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

## What the compilers write today

Four small portable functions, lowered for the 65816 and for MIPS I with the
checker and lowering the tests use (`tests/glorp/portable/*_lowering_test.py`,
`lowered(...)`, then `printed(...)`). These are the evidence the ideas below
point at; line counts are what was written, not a measurement of cycles.

**65816, `seen_u16 = seen_u16 + UInt16(seen_u8) + 3`:**

```
php / rep #$38 / phy / phx / pha / tsc / sec / sbc #6 / tcs      ; open: 9
lda long(seen_u16) / sta stack(1)
sep #$20 / lda long(seen_u8) / rep #$20 / and #$ff / sta stack(3)
clc / lda stack(1) / adc stack(3) / sta stack(5)
clc / lda stack(5) / adc #3 / sta stack(1)
lda stack(1) / sta long(seen_u16)
tsc / clc / adc #6 / tcs / pla / plx / ply / plp / rts            ; close: 9
```

Eighteen instructions of frame around seventeen of work, and every
intermediate goes to a stack slot and comes straight back (`sta stack(5)`
then `lda stack(5)`): about half of the seventeen are spills.

**65816, `i = i + 1` on a `UInt8` local kept in a 16-bit slot:**
`clc / lda stack(1) / adc #1 / and #$ff / sta stack(5) / lda stack(5) /
sta stack(1)`.

**65816, `if seen_u8 > 10: ...`:**
`... sec / lda #10 / sbc stack(3) / bcc skip / brl else / skip:`. The
compare runs by subtracting into A (so A is spoiled), the operands are
swapped to make `>` a carry test, and the branch is always the long pair
whether or not the target is near.

**65816, a call:** `phd / pea #$300 / pld` before and `pld` after, the
arguments written to stack slots, read back into A, X and Y, and
`sep #$30` / `rep #$38` around the `jsr`.

**MIPS I, a loop adding to a `UInt32` global:** `lui at` is written twice for
the same global, the load's delay is a no-op, the branch's delay slot is a
no-op, and the test is `sltiu / bne` after an `andi 0xff` that the loop's
own bound already makes pointless.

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
which section 6 already lists as missing. Cheap, safe, machine independent;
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

### 5. A compare and branch that the layout can shorten (machine)

glorp already has, and snesai already uses, the machine level
`if reg.a >= imm8(5): goto label`, which layout lowers to one short branch
where the target is near and to an inverted branch over a long jump where
it is not (see "Conditionals" in `language-todo.md`). The portable
compilers do not use it: they always write the long pair (`bcc skip /
brl else`, five bytes), because they emit before layout knows distances.
Making the portable compilers emit the same compare-and-branch nodes costs
nothing at run time and saves three bytes and some cycles at every near
branch (one two-byte branch where there were two instructions). It is also
a plain structural change with identical meaning, so it is the safest of
the machine ones.
**Needs:** nothing new; the node, its lowering and its decoder exist.

### 6. Compare with `cmp`, not `sec / sbc` (machine)

`sec / lda #10 / sbc stack(3)` computes `10 - x` to get a carry, spoils A
and needs a swapped operand. The same test is `lda stack(3) / cmp #11 /
bcs`, or with idea 3, `cmp stack(3)` against a value A already holds.
`>` against a constant is `>=` the constant plus one (the machine level
compare already does this). Signed compares use the overflow flag and keep
the long form. Equality and zero tests (`x == 0`) need no compare at all
after a load, because the load set the zero flag.
**Needs:** nothing new for unsigned; the signed case wants a test of its
own.

### 7. Fewer mode switches (machine)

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

### 8. Cheaper addressing where the bank and page are known (machine)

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

### 9. Small peepholes (machine, one rule file per processor)

Written by each machine's package, as section 6 already says. A first set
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

### 10. Fill delay slots (machine, MIPS)

The emitter says it itself: "Lowering puts nothing in a delay slot but a
no-op". A branch's slot can take the instruction before the branch when it
does not feed the branch's condition; a load's delay can take the next
independent instruction. The hazard rules (`hazards.py`) already say what
may not follow what, in the same words for the game's code and ours, so the
check that a fill is legal exists. Up to four no-ops in the loop above would go.
**Needs:** the register read and write sets for MIPS (`Effects`).

### 11. Dead code, dead stores, unused locals (portable and machine)

First in section 6 and still first for safety. Beyond unreachable code and
unreferenced functions: a local that is written and never read, a store
whose value is overwritten before any read (including the stack-slot
stores 3 leaves behind), and a branch whose condition the ranges of 2 decide
at compile time. A function named in the map is a root and is never
removed.

### 12. Share exits and identical code (machine and layout)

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

### 13. Evaluate at compile time what the program computes once (portable)

`@constant()` already exists for values. The larger step is a pure function
called with constant arguments, or a table built by a loop (a sine table, a
square table, a lookup that replaces a multiply, a charset's inverse), run
by the checker's own meaning of the program and its result put into data. The
meaning exists: the tests already run a body under Python's reading of the
same program and compare it with the machine's. Promoting that reading from
a test oracle to a build step gives glorp compile time evaluation for the
price of a purity check (no reads of mutable memory, no calls that are not
themselves pure, a step limit) and a rule that the output must fit its
declared type. Section 6 item 2 asks for the first half of this ("evaluating
code that builds a table").
**Needs:** the evaluator pulled out of `tests/glorp/portable/random_program`
into the package, and a decorator naming what is meant to run at build.

### 14. Loops (portable)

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

### 15. Calls (machine)

The sample call writes arguments to the stack, loads them back into
A, X and Y, swaps the direct page (`phd / pea / pld`) and switches mode on
both sides. With the convention known at the call (glorp has the callee's
`entered` facts), arguments that are already values in A or in a slot the
callee reads can be left where they are, and the direct page swap is
needed only when the callee uses direct page at all. Highest risk of the
list, because it changes how two functions meet: do it only behind a
per-callee map flag, and only after 3 and 4 have shown how much of the
cost is really there.

## Measured: snesai's four small states, portable against handwritten

The first real comparison. snesai's credits, title, menu and options states
were written twice, once in asm and once in portable code, and checked
frame by frame in an emulator to behave the same. Shipped blobs: 1787 bytes
by hand, 3915 portable. The 3505 bytes of lowered functions were listed
and each kind of waste counted. Counts are over all four states; "saves" is
bytes, counted from the listing, not guessed.

| Waste in the listing | Seen | Saves | Idea |
|---|---|---|---|
| `address_of(x)` split into low word and bank by a 16 step shift loop (about 27 bytes each, 21 loops), though the address is a constant | 21 | about 600 | 1, 13 |
| A byte store of a constant written `rep / lda #imm16 / sep / sta` (5 bytes more than `lda #imm8 / sta`) | 62 | 310 | 2, 7 |
| Frame: `php rep phy phx pha tsc sec sbc tcs` ... `tsc clc adc tcs pla plx ply plp rtl`, on every function | 11 | 253, more with 4 | 4 |
| `bne over / brl far` where a short `beq` reaches | 36 | 108 | 5 |
| `rep` after a `jsl` and `sep` before one, the callee's exit width not known | 62 | 124 | 7 |
| `and #$ffff` on a 16 bit value | 21 | 63 | 2 |
| `cmp #0` straight after an op that set the flags | 19 | 57 | 9 |
| `sta X ; lda X` | 7 | 14 | 3 |
| Every local lives in a stack slot: 374 `lda/sta stack(n)` | 374 | 748 bytes spent, perhaps half saved | 3 |
| Variables in bank $7E reached with a 4 byte long address | 114 | up to 114 | 8 |

Adding the first nine rows: about 1500 of 3915, which would leave about
2400 against 1787. The two rows with the most still in them are the stack
slots and the long addresses. The handwritten code keeps `cursor` in the
accumulator or a direct page word and reads `mailbox_*` through absolute
addressing with the data bank set to zero.

What each does, and what it needs:

1. **Fold the constant `address_of`** (idea 1, 13). `UInt16(text & 0xFFFF)`
   and `UInt8(text >> 16)` of a symbol are known once the layout is
   fixed. Treat `address_of` as a link-time constant with a known low word
   and bank, so `& 0xFFFF` and `>> 16` become the two parts directly. This
   is the biggest single item and is the only one that needs a new idea:
   the value is not known to the portable level but is known to the
   machine level, so the fold belongs after layout, or the portable level
   gets `low(...)` and `bank(...)` as operations on an address (the asm
   level has them already).
2. **Narrow a constant store** (idea 2, 7). A value stored into a `UInt8`
   needs no 16 bit register. Keep an eight bit mode across a run of
   byte stores and write `lda #imm8` once.
3. **Frames only when needed** (idea 4). A frame that holds one or two
   words can be `pha pha` and `pla pla`; a function that never calls and
   uses no locals needs none. Saving `php/phy/phx/pha` is only needed for
   registers the body really changes and the caller expects kept, which
   the convention can say.
4. **Say how a function leaves its registers** (idea 7). `entry_state` says
   how the callee is entered. A matching exit width in the yaml
   (`exit_state`) would remove the `rep` after every call to the bootstrap.
5. **Branch layout** (idea 5): already in the notes; this is the third most
   common waste, and it is mechanical.
6. **A value stays in the accumulator** (idea 3), with the stack slot only
   when two values are live across a call. `choice(cursor)` is the
   clearest case: `sta stack1; lda #1; sta stack3` written, then
   `lda stack1; cmp #0`, where the compare could be `cmp` straight on the
   argument.
7. **Long addresses to absolute** (idea 8). The bootstrap's mailbox is at
   $7E1E.. and the glorp convention for it is data bank 0, where the
   absolute form is a byte shorter. Needs a statement of the data bank at
   entry (`assume(db(0))` exists in asm; the portable level has no way to
   say it).

Language features that are missing, as far as this experiment found:

- **Asm among portable statements** is refused on the 65816, so every state
  needs an asm `entry` and an asm-only function for anything like `wai`.
  An `asm_block` statement the lowering treats as an opaque, register
  clobbering call would let a portable function use `wai`, `sei` and
  `rep/sep` where it really needs them.
- **`low(x)`, `bank(x)` on an address** at the portable level (above).
- **A `UInt8` multiply or shift by a constant** that uses `asl` repeated,
  not a loop (`item << 7`, `item + item + item`).
- **A statement of the data bank** and of exit register widths.
- **Function lengths** are pinned in the yaml and had to be found by running
  the build and reading the error. A mode where a function with no pinned
  length takes the next free address would remove the repacking loop.

The target the author gave, equal to or smaller than the handwritten code,
is plausible for these states once items 1 to 7 are in: the handwritten
code does not do anything the compiler could not (it keeps values in
registers, uses absolute addressing, and sets the width once), and the
portable source has fewer places to be clever. The unknown is the stack
slot traffic; whether it reaches parity depends on item 6.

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

## Questions for the author

1. **Switches.** One flag per pass, one level (`-O1`, `-O2`), or both?
   Section 6 says "each pass has a switch"; a level is a convenience over
   the same switches.
2. **Where a pass is allowed to be wrong about timing.** Faster code
   changes lag frames in a translated game (design.md). Should a pass that
   shortens a function with a timing contract pad it back by default, or
   report and leave it?
3. **Calling convention changes (15).** Is a second, cheaper convention
   for glorp-to-glorp calls wanted at all, given that snesai's hook slots
   and the game's own code call into glorp code with the first?
