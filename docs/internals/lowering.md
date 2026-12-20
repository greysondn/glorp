---
description: How portable code becomes MIPS I and 65816 instructions.
---

# Lowering

## Lowering to MIPS I

**Decided (2026-12-15, the choice delegated) and built.**

- o32. A caller extends narrow values, and neither the callee nor, for a
  result, the caller trusts that the other did.
- A local has one home for the whole body, a register while there are any
  and then the stack. There is no liveness, so lowered code is longer and
  slower than a person's would be.
- Delay slots get a no-op, and so does a load that what follows would read
  too soon.
- The result is an ordinary tree at the machine level. It prints, with each
  statement's source as a comment, and parses back to the same bytes.

## Lowering to the 65816

**Decided (2026-12-15, the choice delegated) and built.**

- **The convention has to be said,** for the body and for each thing it
  calls: `jsr` where it returns by `rts`, `jsl` where by `rtl`. There is no
  usual one, and a wrong guess loses the stack.
- **Arguments are words in A, X and Y,** a 32 bit one as two with the low
  first. More than three words is not built and is refused. A result is in
  A, its high word in X. A narrow value is extended to its word, and neither
  a caller nor a callee is trusted to have done it.
- **Everything else is as it was found:** A, X, Y, the flags, the data bank,
  the direct page and the stack pointer, whichever widths it is entered in.
- **A function may be free with its registers (2026-12-20, `@free_registers`,
  the author's choice of an opt-in per function).** It does not keep A, X and
  Y for its caller: it takes its arguments straight from them, and leaves its
  result in A and, for a 32 bit one, X. It still keeps the flags, the data
  bank and the direct page. A function that replaces one in a game is not
  free, as the game's callers may count on the registers; a body that is new
  may be, which saves about six bytes of pushes and pulls and some of the
  moves of the arguments. A frame over ten bytes that is made through A still
  keeps them, for a function that is given arguments.
- **A callee's widths have to be said,** by an `entry_state` at its address
  with `m` and `x`, unless it is lowered as well. Where that says `db` or
  `dp`, lowering sets them for the call. A word is never passed through X or
  Y to or from what is entered with `x: 1`: that is an error.
- **What is known when building is worked out then (the author, 2026-12-19),**
  as far as it reasonably can be. A checked body's locals are followed: a
  number given to one is put where it is read and worked out, an `if` that is
  then settled is only the block that runs, and a local nothing reads is not
  given its number (`glorp.portable.folding`, for every processor). Not yet
  followed: what is in memory (a class local's fields, an array's elements),
  what a call gives back, and what a loop changes.
- **A value is one or two words on the stack.** There is no register
  allocation. Lowering gives each value it works out a slot of its own, and
  the body is then tidied (`glorp.isa.w65816.tidy`): a value is read from
  where it first was rather than from a copy, what writes only what nothing
  reads is left out, and needless width switches are joined. Only registers,
  flags and the body's own frame are touched, never other memory. A frame past what stack-relative reaches, 255 bytes, is
  an error.
- **Variables are reached long,** so no bank need be known. A computed
  address is reached by setting the data bank for that one access, so **an
  interrupt handler must not assume the data bank**. Nothing live is ever
  below the stack pointer.
- **What is on the stack at a known place is reached from the stack pointer,**
  with no address worked out: a local array at a constant index, or a field of
  a local class. A constant offset from an address that is worked out goes in
  the instruction, and is not added first.
- **32 bits are two accesses,** low first, as the processor has no wider.
  An interrupt can fall between them.
- **`address_of(name)`** is a `UInt32`, as no portable type is three bytes.
- **`stack_push(T, v)` and `stack_pull(T)`** are `pha` and `pla`, a long as two
  words with the high one first; a push is pulled in the block it is in.
