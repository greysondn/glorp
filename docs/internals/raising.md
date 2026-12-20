---
description: Turning machine code back into the portable form.
---

# Raising

## Back to the Pythonic form

**Decided as a ladder.** Printing a tree as Python is simple and needs
nothing but a printer for each kind of node. Getting from a game's *bytes* to
a tree is where the difficulty is, and it comes in steps, each useful on its
own and none needing the one after it:

1. Print a tree that was written by hand. Nothing to recover.
2. **Assembly wrapped in Python.** Disassemble copied bytes, and write each
   instruction as a call (`asm.beq(...)`) that is a node in the tree. It is
   ugly and always right, it goes through the whole pipeline, and it can be
   edited and rebuilt. **This is what is wanted first.**
3. Split into blocks and build the graph of jumps between them.
4. Recover `if` and loops from the graph. This is the hard research step, and
   it is a pass that turns one tree into a better tree. Nothing below it
   changes when it is added.

At step 2, a jump or address that lands on something the registry knows
is written with its name (`jal do_stuff`, not `jal 0x8001a4`). That is a
lookup, which is right or absent, so it is not guesswork. Everything else
stays as the processor's own instruction. No cleverness at this step: an
idiom guessed wrongly is worse than none, because the point of the step is
that the result can be trusted enough to rebuild.

**Open:** when two instructions together build an address (a high half, then
a low half) it is not yet decided whether to fold them into one named
reference or to leave both and note the address in a comment. The leaning
is to leave both with a comment, because folding is the first step of
recognising idioms. That would do for now.

## One name for what is the same on every machine

**Wanted.** One name for what is the same on every machine.

- **Decided (the author, 2026-12-19): there is no `add()`.** The operators
  are the names: `+`, `-`, the bitwise operators and shifts mean the same on
  every machine, and each is the dedicated method of its class (`add`, `sub`,
  `mult`, `div`, ... in [Everything is a class](../reference/language/everything-is-a-class.md)), which is built. What
  [The tree and the passes](tree-and-passes.md) asked of `add(a, b)` is `a + b`.
- **What is left of this section** is the other direction: reading a
  machine's own instructions back as those operators, so that a decoded
  function can say `x + 1` and not `clc` and `adc`. The first part is below.
  Whether `asm.adc` and a sum may mix in one function is still open; while
  asm is not allowed in a portable body, a function is raised whole or not
  at all.
- **Built (2026-12-19): the machine's own operations read as sums.** The
  author asked for the add, subtract and the rest to be transparent: raised
  to something as plain as `x = x + 1`, and lowered back. At the machine
  level, where the operand is the processor's and no variable is, that is
  `reg.a = reg.a + 5` (`ASTRegisterOperation`), the same step as
  `if (reg.a >= imm8(5)): goto top` already is for a compare and a branch.
  `+` is the carry cleared and then the add (`clc`, `adc`), `-` the carry
  set and then the subtract (`sec`, `sbc`), and `&`, `|`, `^` are `and`,
  `ora`, `eor`. Layout gives the instructions (`Reader.operate`) and the
  decoder reads them back (`Reader.operated`) only where layout would give
  exactly the same instructions, so the raise is never a guess. The portable
  form of an immediate is the literal: `imm8` and `imm16` are for lowering
  to choose, from the register's width in the state (`asm.adc(imm(5))` is
  as wide as `m` says, and is refused where `m` is not known). An `adc`
  with no `clc` directly before it, or with a label between, stays an
  `asm.adc`, as it takes in whatever carry arrived. A branch on the carry
  after it still reads what the operation set. Built for the 65816 and the
  6502, which share the accumulator's operations, and then for the rest
  (2026-12-19). The 6502 and the Game Boy are read and not written, so they
  raise only; the SPC700 and MIPS I raise and lower. The operations are `+`,
  `-`, `&`, `|`, `^`, and a shift left or right by a number: by one on the
  accumulator machines, which have no more (`asl a`, `lsr a`, `sla a`,
  `srl a`), and by 0 to 31 on MIPS. The statement is `reg.a = reg.a + 5`
  where the instruction works on the register it sets, and where it does not
  (MIPS) it has the other one: `reg.t0 = reg.t1 + reg.t2`, `reg.t0 = reg.t1 +
  5`. A subtract of a number on MIPS is the add of its negative (`addiu`), a
  number has to fit the instruction's immediate (16 bits signed for an add,
  16 for the logic, 5 for a shift) or is refused, and a write to `zero`
  (the nop) and a shift that fills with the sign (`sra`) are not raised.
  The Game Boy needs no carry set, and the SPC700 clears it (`clrc`) for an
  add and sets it (`setc`) for a subtract, as the 6502 family does. There is
  no multiply or divide on any of these to raise (they are calls).
- **Built (2026-12-19): a function of sums and copies of variables is raised
  whole, and not byte for byte (the author).** `glorp decode --portable` (and
  `decoder.raise_function`) writes `lda x`, `clc`, `adc #1`, `sta x` as
  `x = x + 1`, for the fragments in `isa/w65816/raising.py`: a sum or a
  logic of two things stored in a third, a few `inc a` or `dec a` between a
  load and a store, `inc` or `dec` of memory, and a copy of a variable or a
  number, with a shift of one as well. Each variable has to be as wide as A
  is where `sep` and `rep` of the function put it, and `rts` or `rtl` has to
  be the last statement. It is all of a function or none, as assembly is not
  mixed into a portable body. The fragments are said once in tokens
  (`glorp/raising.py`) and each processor says what its instructions are
  (`isa/*/raising.py`): the 65816, the 6502 (bytes), the Game Boy (`ld a, [P]`
  and `ld [R], a` of a whole address) and the SPC700 (`mov a, P` and `mov R,
  a`, of a whole address: the decoder does not name direct page operands, as
  what they reach depends on the direct page flag). MIPS I follows what its
  registers hold instead (below).
  What lowers back is the compiler's smallest form, which is not the hand's
  bytes, so this is a rewrite of the function and not a read of it.
- **Built (2026-12-19): the smallest form, and then the fastest.** Where
  equal in meaning, the compiler picks the form with the fewest bytes and,
  of those, the fewest cycles (`isa/w65816/forms.py` counts both from the
  manual's tables). `x = x + y` on a byte or a word of memory, with `y` a
  number or a variable as wide, is the load, the operation and the store in
  the width of `x`: no copy to the frame, and for a byte no widening and
  masking. A step of a few is `inc` or `dec` of A, or of memory where a 16
  bit address reaches it, whichever is smaller (`x - 3` on a word is three
  `dec a`, and `x - 1000` the subtract). A 32 bit value and an expression of
  more is still the general form.
- **Built (2026-12-19): loops, branches and fields.** `glorp decode
  --portable` now raises a function that branches, where all of it is
  fragments and structures (`raising.py`). A load of a variable, a compare
  with a number or a variable and the branch on it, with its labels, is:
  - `if (x < 5):` where the branch skips a block, and its `else:` where the
    block ends in a jump over another;
  - `while (x < 5):` where a label at the top, the test, the block and a
    jump back to the label make the loop;
  - `do while (x < 5):` where the test is at the bottom and jumps back;
  - a branch on zero after a load (`beq`, `bne`) is `x == 0` or `x != 0`.
  Each label has to be gone to the way its structure says, so the jumps
  nest; a structure that ends where another does (an `if` holding a loop
  that exits where it ends) shares the label. A block may not change the
  width the processor has noted (a `sep` or `rep` inside it), as it is done
  or not done. Anything else, a jump out of the middle, a signed branch, a
  branch not directly after a load, keeps the function as instructions. It
  works on the 65816 (raised and lowered, run on the trace against the
  original bytes), and is read-only on the 6502, Game Boy and SPC700, whose
  tests read the text.
  The fields of a map variable that is an instance of a struct are named
  where the decoder reads them (`Project.field_variables`): `player.hp`, and
  `player.pos.x` for a struct in it, each one number; an array field is not
  one. A function of them is raised as `player.hp = player.hp + 5`.
  **MIPS I (built, straight-line only)** follows what its registers hold
  (`isa/mips_i/raising.py`): a `lui` and an `ori` or `addiu` make a number,
  and a load or store off a register that holds one is the variable at that
  address (any mirror of it), so `lui`, `ori`, `lw`, `addiu`, `sw` is `x = x +
  1`. A register holds a number, a variable, or one operation of those, until
  it is stored; a narrow variable is only worked where the result is the same
  at its width (not a right shift). The loads that extend the sign are left
  out (a variable has no sign there to say which), a load's result may not be
  read by the next instruction (the delay slot gives the old value), and the
  function has to end in `jr ra` and a nop. Run on the trace against the
  original. A branch or label on MIPS is not raised yet, so no `if` or
  `while` there.
  **Methods are not built**: a method takes its instance as `self` by
  reference, which a function the game wrote for one fixed instance does not,
  so raising it as a method would be another function. What it needs is the
  map to say the function is a method, and which `self` the calls pass.

**Long formulas and compound conditions (raised, built 2026-12-19).** A load,
any number of steps and a store is one assignment, worked from the left as the
accumulator was: `lda a`, `clc`, `adc b`, `sec`, `sbc c`, `and #m`, `asl` is
`x = a + b - c & m << 1`, with the parentheses the printer needs where the
precedence differs from the order (`(x | 0xf) & 0x3f0`). A step is a sum or
difference with its carry made ready, an operation of a variable or a number,
a shift of one, or a run of `inc` or `dec`. A condition is a run of tests, each
a load of a variable and a jump on it, or a compare and jump on what the last
test left in A (a range is `cmp #3`, `bcc`, `cmp #9`, `bcs`): a test that jumps
over the block is an `and` with what follows, and one that jumps to the start
of the block is an `or`, and the nesting is read from where each jumps, so
`(a >= 3) and ((a < 6) or (a >= 10))` raises. An `if` and a `while` read them,
with the `else`. Two jumps to one label from a block that is then in another is
read as an `and` of the two, not as a nested `if`: they are the same program.
Tried on the trace against the instructions, on the 65816, and as text on the
6502. **Not raised:**
- **A formula that needs a place to keep a part.** A group, which an
  accumulator can only hold by storing it (to a variable, which then is a
  statement of its own, as it is) or on the stack. Raising stored parts as
  statements works now; the stack form (`pha` of the group, then an operand
  that is the stack) is not read, nor is a formula that stores part way and
  goes on with what A holds.
- **A condition across widths** (a byte test then a word test): the `sep` or
  `rep` between the tests is not skipped, so each is a nested `if`.
- **A `do while` of more than one test.**

**Multiply, divide and modulo loops (raised, built 2026-12-19, 65816).** The
processor has neither, so a hand writes the textbook loops over named
variables, and `isa/w65816/loops.py` reads two of them whole, a turn for each
bit with the count in X. The shift-and-add (`lda n`, `lsr a`, `sta n`, `bcc`
over `lda r`, `adc m`, `sta r`, then `lda m`, `asl a`, `sta m`, `dex`, `bne`)
is `r = m * n` where `r` was made 0 just before, else `r = r + m * n`; the
loop shifts both operands away, so `m = 0` and `n = 0` are written after it,
which is what the instructions did and keeps the raised function equal on the
trace. The shift-and-take-away (`d` shifted left, the bit rotated into `q`,
`bcs take` for a bit out of the top, `cmp v` and `bcc next`, `take:` `q - v`,
`d | 1`) with `q` made 0 first is `q = d % v` then `d = d / v`; a divisor of 0
gives all ones and the dividend, as lowering's loop does, so it is the same
for every divisor. Only the exact forms are read: the turns have to be the
bits of the variables, the variables all different, each label gone to once.
Division needs the variables to be unsigned, which the map says (`format:
uint`, passed to `raise_function` as `unsigned`); a variable that may have a
sign, or a field (whose format is not looked up), is left as the
instructions, as a signed `/` rounds another way. A product is the same low
bits of signed numbers, so it does not need that. Not read: the loop with
fewer turns than bits (a byte multiplier in a word), shifts done in memory
(`lsr` of an address, which the decoder does not name), the loop lowering
writes itself (its slots are the frame's, and the function around it is not
raised yet), a loop with the multiplier kept in A, and a division with no
`bcs` for the bit out. The 6502, Game Boy and SPC700 have the same loops and
are not read yet.

**Arrays (built 2026-12-19, constant indexes).** Lowering: an element of a
map's array at an index known when building is the array's name and the bytes
past it, on the 65816 as on MIPS I. The 65816 used to work the address out as
the body ran (the bank pushed, X loaded, an indexed load: about 20 bytes); it
is now `lda long(table + 2)`, the same four bytes as a variable
(`isa/w65816/expressions.py`, `_place`). Raising: where the bytes after an
array's name are a whole element inside it of the width the accumulator is,
the operand is `table[2]`, so `lda long(table+2)`, `sta` is `x = table[2]`
and `table[1] = x`, on the 65816, the 6502, the Game Boy and the SPC700
(`raising.variable_of`). The map says where the elements are, so the decoder
may name an address that is inside an array (`Project.array_elements`, a
`Decoder` argument); nothing is guessed from nearness. A map array of one
dimension of numbers, `Bool`, `Char` or fixed point is read.
**To do, for arrays:**
- **A variable index.** `lda table,x` with X loaded from a variable is
  `table[i]`. On the 65816 and the 6502 that is `ldx i` (or `lda i`, `tax`),
  then the indexed load or store, so the vocabulary has to follow what X
  holds, as the MIPS raiser follows registers; a byte element is the index, a
  wider one is the index scaled (`asl`) before it is moved to X. The decoder
  does not name direct page operands, so a direct page index variable is not
  read until it does.
- **MIPS I.** `addu base, base, index` and then a load: the register holds a
  number (the array's start) and a variable, which is an array and an index.
  `Held` in `isa/mips_i/raising.py` needs that third kind.
- **More than one dimension, and an array field of an instance**
  (`player.table[i]`), and a local array (in the frame, not the map's).

**To do: `if`, `while` and `do while` on MIPS I.** The structure of
`raising.py` (labels gone to as the structure says, nested, ending where
another does) is not processor specific, but its condition is: it reads a
load and a compare and branch on the accumulator. MIPS has no flags and no
compare: it branches on two registers being equal, and writes every other
comparison with a `slt` family instruction into a register, then branches on
that against `zero`. How:
- Give `isa/mips_i/raising.py` the labels, jumps and branches, and keep the
  register values it already follows (numbers, variables, one operation) at
  each label. Where two jumps reach a label, the values that differ are
  dropped (not known), as `flow.py` joins state for the decoder.
- Read a condition as a branch: `beq a, b` and `bne a, b` of two held values
  is `a == b` or `a != b`; a `slt`, `sltu`, `slti` or `sltiu` into a register
  and then a `bne`/`beq` of it against `zero` is `a < b` (unsigned for the
  `u` forms) and its reverse, so the `>=`, `>` and `<=` forms are a `slt`
  with the operands swapped and the branch reversed. Signed `slt` has no
  portable form yet (signed relations are a language gap), so only `sltu` and
  `sltiu` are read at first.
- Treat the branch's delay slot: it is done either way, so it is read before
  the branch, and a delay slot that is not a nop or that the target reads is
  refused.
- Share the shape code (`_if`, `_while`, `_do_while`, `_only_inside`) with
  the accumulator raiser, by asking the processor for the condition and the
  state to compare, so that it is written once.
- Test as the 65816's are: the bytes run on the trace against the raised
  text lowered again.
