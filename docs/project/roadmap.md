---
description: What is wanted and not built.
---

# Roadmap

## The language

Where something is said here of MIPS I or the 65816, it was tried or read on that processor.

### Portable code

- **Loops.** Built (2026-12-19): `for (start; condition; step):`,
  `do while (condition):`, and `match`/`case` (below).
  `while True` is refused (a condition is a comparison). `break`,
  `continue`, `+=` and its like, and `do ... while`, are not wanted, by
  design, and are no part of this list.
- **Loop forms (built 2026-12-19, for the author to review).**
  - `for (start; condition; step):` reads as the start, then a `while`
    whose block ends in the step. Start and step are one assignment or call,
    each may be left out (`for (; (n < 4);):`), the start may declare
    (`for (i:UInt8 = 0; (i < 10); i = i + 1):`), and the condition is in the
    parentheses the header already has. There is no `ASTFor`: the printer
    shows the two statements, as `elif` is shown as nested ifs.
  - `do while (condition):` is the bottom-tested loop. The block runs once
    at least, then goes round while the condition holds. The author chose
    the spelling: it is a `while` header with a `do` before it, so the
    condition is read, wrapped and checked as a `while`'s. It is an
    `ASTDoWhile`, a kind of `ASTWhile`, so each pass that knows a `while`
    knows it. Lowering is the while's, without the jump in to the test. `do`
    is a reserved word now.
  - `match (subject):` with `case 1, 2:` and `case _:` reads as an `if`
    with an `elif` for each case, `==` against each value joined by `or`,
    tried in order with the first that holds done alone, and no falling
    through. `case _:` is the `else`, last, and there has to be a case before
    it. The subject is tested once for each case, so it has to be a name, an
    element or a field, not a call: give a call's result to a variable first.
    Values are any expression, so they are as the checker takes `==`.
    Cases nest like `elif`s and so share their depth limit of 64.
  - `if`, `elif` and `else` are as they were, with the condition in
    parentheses, and `elif` is the spelling (not `elsif`).
- **`Bool`, `Char` and fixed point** work for scalar locals, parameters and
  results ([The tree and the passes](../internals/tree-and-passes.md)), and not yet elsewhere: an array
  element or a variable is given its integer, so `v + 1` on a fixed point
  variable adds one of its smallest steps. `@inline` functions and references
  do not take them. Fixed point cannot be multiplied or divided by fixed
  point.

### Structs and classes

- A class by value in a field or an array, so no local array of them; copying
  one with an array of classes inside. (As a local, parameter or result it
  works: [The tree and the passes](../internals/tree-and-passes.md).)
- A constant worked out of a field's offset (`N = Pair.y + 1`), the `Offset`
  class that is to replace the offset forms, and declared statics.
- `@inline` that gives a value (refused: a call is laid out as statements).
- A method called on a class held in a struct field, or on an element of an
  array of classes declared in source (an array in the map works).
- A method bound to an existing translated routine, and calling conventions:
  the functions made take the compiler's own.
- Method placement on the 65816 was tried for one method in one bank; other
  banks were not.

### Pointers

- In a struct field or a variable; a pointer to an array.
- `p[i]`, `p - q`, and stepping a pointer to a struct.
- A local array of pointers.
- Lowered and run on the trace on the 65816 and MIPS I; raised on neither.
  Raising needs two things the raiser lacks: the decoder does not name a
  direct page operand (so `lda [ptr],y` has no `ptr` to give a `*`), and the
  raiser is told only how many bits a variable has, never what it points at.
  Both are plumbing, not design; nothing is raised as a guess in the meantime.

### Charsets

- Lowered when building (a character is its byte, a text its bytes), on every
  processor, since it is worked out before any is chosen.
- Not raised: a byte in a machine's code does not say it is a character, and
  which charset it is of is nothing the bytes hold. It could be raised only
  where the map says a variable or table is `Text`; that is not built.

### Arrays and text

- An array result (ruled: nothing to build until use shows what is wanted).
- A whole constant array given to a function, by value or by `&`.
- `data(...)` is ruled to go. Nothing written in the library uses it now (the
  NES runtime's header, vectors and tables are `@constant()` arrays, built to
  the same bytes), and it stays only as what a lifted function prints for
  bytes it cannot read, and as the tree's form of an array. Two things an
  array cannot say yet keep it so: a range of the original image
  (`source(0x100, 0x110)`), and an address plus a number as an element
  (`game.table + 8`). Removing it from what the parser reads waits for those.

### Machine level

- Lifting loop shapes to `do while` where a function has one (the decoder
  gives a `while` at the machine level only).
- A compare that is not directly before its branch, and signed relations.
- A label inside an `if` or `while` in portable code, and the short `bra` for
  a portable `goto`.
- Assembly is not to be mixed into a portable body on the 65816 (the author,
  2026-12-19): what has no portable meaning is a machine level function that
  portable code calls, and the platform starts the machine for a `Main` (below).

### Larger pieces, not started

- What is left of everything being a class, and of overloading ([Everything is a class](../reference/language/everything-is-a-class.md)).
- One name for what is the same on every machine ([Raising](../internals/raising.md)).
- Optimization (its own [page](optimization.md)).
- Doc comments on map entries.
- A map for each platform ("Variables, maps and platforms"). The SNES's
  vectors, registers, register bits and RAM ranges are built (2026-12-19), and
  the registers, bits and RAM ranges of the NES, the Game Boy, the PlayStation
  and the SNES's sound processor. Their entries (a `Main`) are not.
- Bringing the data format hints up to the types ([Types](../reference/language/types.md)).

**For the author to review:** the spellings and rulings I made while
building, which were marked "not decided" or not discussed: `Pointer[T]`,
`to_pointer(T, a)` (not `pointer`, a name in use) and stepping by element
size; the charset class (`CHARS` and `CODES` statics, a capitalised data
format naming it, `Text("A")` as the lookup); the branch condition spellings
(`flags.zero`, `not flags.carry`, `reg.a == reg.b`, `reg.a >= imm8(5)`),
unsigned compares only, `>` and `<=` made by a constant one more or two
branches; and the machine-level `while` as a top-tested loop. Each is in its
section, and each is cheap to change now.
The sections on variables and typed text each list rules of their own to
review.

### What has to change for classes

**Proposed**, in this order:

1. The primitives as classes, whose methods the compiler supplies, in place
   of type names it has special cases for (`held_values.py` among them).
   The registry is built, and the integer helpers read it. Still special
   cased by spelling: `INTEGER_TYPES` in the tree, `fixed_parts`, and the
   checks in `held_values.py`, `constants.py` and the checker.
2. Operators as methods, with overloading. Built for the operators (`*` and
   `/` included). Still to come: `load`, `store` and the conversions as
   methods or overloads.

The search for what is used follows ordinary calls only, not the operands of
assembly or `address_of`. Not tried: what a function reached only that way
does.

## Also open

- How `self` is passed: by value, which needs no address, or by reference,
  as [Classes](../reference/language/classes.md) has it now, which a method that writes it needs.

## Found by writing real states

An experiment rewrote `snesai`'s small states as portable code, and found these missing.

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

## The verifier

Run between passes. Each rule is an error that names the node and its origin.

1. A function has one isa at machine level.
2. Every label is defined once, and every local branch finds its label.
3. Operand kinds and widths are ones the registry has.
4. A written width agrees with the decoding state that reaches it.
5. Every path to a join agrees on that state, or an annotation states it.
6. Delay slots are filled, nothing branches into one unless marked, and no
   hazard rule is broken, except as the user's copy already does ([Hazards](../internals/mips.md#hazards)).
7. Before encoding, every reference is bound to something that will exist:
   a declared segment, or a unit that is itself emittable (see [When a missing function is a problem](../why/maps-and-bodies.md#when-a-missing-function-is-a-problem)).
8. No node holding a game's bytes reaches a file meant for sharing.

The nodes already hold to rule 1 as they are built, the registry to rule 3
as it encodes, and layout to the hazards of rule 6 and to rule 7 as far as a
name having an address. The verifier as a pass is not built.

## Finding and reading code

- A function finder, and a report at start-up of what the map lacks.
- Chaining of patches, and growing an image.
- Binding a bare number to an overlay or bank.
- A real variable map: the loader has only read made-up ones.
- `glorp decode` and `glorp identify` for the Game Boy and the NES.

## Memory and the running game

None of this can be tested until there is an emulator to test against, which is not soon.

- A transport to a running game: BizHawk first, SNI for the Super NES.
- A parking stub that can install itself and see other threads.
- Free space learned from play.
- Comparing translated games with `snesai`'s own translations.

## Transplanting

- The real engine has not been built through glorp. That check belongs in `snesai`, so that no game data comes here.
- No test writes over a copied range.
- A state's palette, font and sound tables are pasted into the examples. They could be given to the build as bytes.

## Other things

- **Testing on an emulator**, a long-term goal (see "Testing without an
  emulator").
- **Assets**: graphics, then audio, after code. `glorp.machine.tiles` and
  `color` are the first part.
- **More machines**: see "Adding a machine" in [Machines](../reference/machines/index.md).
- **Patches that change functions.** The patch format is kept for variables.
  A patch that turns instructions into no-ops to disable a check is a
  function rewrite in disguise. For a function glorp owns, it should become
  a real replacement, so that the change is stated ("this check always
  passes") and not as bytes that may collide with another patch or land on a
  branch delay slot. For one it does not own, and wants to change in a few
  places, it is a `site` (see "Actions"), which states the change the same
  way. Small named alternatives at one fixed place (the instruction is
  either `default` or `disable`) are fine as data until what they want to do
  no longer fits in the space. `default` is then a place in the user's copy,
  never the bytes (see "The legal line").
