---
description: Where code lives, what an entry says and how it is found.
---

# Maps and bodies

## Where code lives

**Decided.** Three kinds of thing, kept in three places:

| Kind | Holds | Written as |
|---|---|---|
| Variables | what is where in memory, how to read it | data (YAML) |
| Functions | where a function is, how to call it, what to do with it | data (YAML) |
| Bodies | what a function does | the Pythonic subset |

Data *describes and locates*. Code *implements*. A function's entry in the
data names its body by `namespace::name`; it never contains one. If a
"value" in the data would be instruction bytes, it is in the wrong place: it
is a function body and belongs in code. See
[Functions and actions](../reference/files/functions.md#variables-and-functions-are-different-kinds).

## What a function entry says

**Decided.** The entry for a function describes it and nothing inside it:

- its name and namespace, for example `main::do_stuff` or `PSX_BIOS::...`.
  The namespace says where a function belongs (a BIOS, a middleware library,
  the game);
- where it is, and how long it is;
- its processor, only when it is not the machine's main one (see below);
- its calling convention, only when it is not the processor's usual one;
- its arguments and what it returns;
- what to do with it (the actions below);
- anything it may stand in for, and anything it must not be moved from.

### Processor and convention are two facts

An early sketch had one field, `caller_type: mips_standard`, which says two
things at once: *which processor* the code is for, and *which calling
convention* it follows. They vary independently, so they are two fields:

- **isa**: the instruction set the code runs on. Left out, it means the main
  processor of the machine. It is given for coprocessor code, such as the
  SNES's SPC700. Saying so is also how coprocessor code is identified.
- **convention**: how arguments and results are passed. A convention only
  means something for one processor, so it is read *under* the isa: the
  default is that isa's usual convention, and a function that does something
  unusual says so.

Keeping convention separate is what makes the "equivalent function" feature
safe (below): two functions for the same processor can still pass their
arguments differently.

### Arguments say what, never where

An argument carries only how to read its value: its length, format, byte
order and a description. Its place in the list is its position. *Where* it
physically sits (which register, or the stack) is worked out from
isa, convention and position, by the code for that processor. Nobody writes
"this one is in `$a0`" by hand, because that is what the convention is for
and it would drift out of step.

What a function returns is its own key beside `args`, shaped the same.
Which registers a function leaves changed is taken from the convention, and
only written down for a function that breaks its convention.

## Looking functions up

**Decided.** Two collections, which are not the same thing:

- the **registry** is what exists: functions known for this game and
  machine, filled in from data, with a game's entries and the user's own
  able to override the general ones;
- the **expected set** is what should exist: the names the code is allowed
  to use, with the signature each must have.

The same name means the same thing on every machine (`init` is `init`), and
binds to a different entry on each. That is what lets one body mean the same
on a 65816 and an R3000.

A namespace is a statement of what *ought* to be in it. A namespaced function
does not need an implementation: it is reported as missing, rather than the
program refusing to start.

### When a missing function is a problem

**Decided.** Report early, fail late:

1. **At start-up**, compare the registry with the expected set and *warn* about
   every gap. Never fail. A toolkit that will not start until it is complete
   is of no use while it is being built.
2. **When resolving**, bind every name that can be bound and mark the rest.
   Marked names are not an error: code with holes in it can still be read,
   printed and reasoned about.
3. **At the point of use**, fail, and only there: when code generation or a
   live connection reaches a name that is not bound. The error says which
   name, what was expected, and that the start-up warning had it already.

**Decided.** A **compilation unit**, which is one function's body, is **all
or nothing**. It is emittable when every reference in it is bound, either to
a declared segment or to another unit that is itself emittable. This is
worked out before layout:

1. take every unit whose names are all bound;
2. take out each one that refers to a unit not in the set;
3. repeat until nothing is taken out.

It starts from everything and removes, so that two functions that call each
other can both be emitted. Being bound is not enough by itself: without step
2 a caller could be emitted with nothing at the other end of its call. A unit
left out is reported with the chain down to the name that was missing.

### Standing in for a function

**Decided.** An entry may say "this other function is pretty much the same
as me, if it is there". Different games on one machine use different
middleware or compilers, and each has its own copy of, say, a block copy.

A name is given an ordered list of candidates. It binds to the first one that
is in the registry **and whose signature matches** the one expected: same
processor, same convention, same shape of arguments and result. The check is
what stops "pretty much the same" turning into a quiet mismatch between two
functions that take their arguments differently.

### Machine-specific code

**Decided.** Code is a mix of high and low level. A low-level function is tied
to the processor it was written for; a high-level one is not. An entry can
say that a function has processor-specific code ("watch out: this is MIPS")
so that this is written down rather than remembered.

The statement can be checked: a function marked portable that calls
something marked machine-specific is not portable. That check is an analysis
to run when asked. It does not stop code being emitted.

## Finding functions that are already known

**Decided.** A tool that, given a file or a region of memory, finds the
functions that were identified earlier and says where it thinks they are.

A checksum of a function's bytes only matches it at the address it was first
seen at, because the bytes that hold addresses (a jump target, the halves of
a constant address) change when the function is somewhere else. So the
checksum is taken *through a mask*: the bytes that hold addresses are left
out and only the rest is summed. It is like sliding a stencil over the
data and looking only through the slits. A function's stencil is its own,
since where its addresses fall depends on its instructions.

A fingerprint is therefore: the masked checksum, the mask, the length and the
signature. Looking for a match goes in stages, cheapest first:

1. take only the offsets the processor can start an instruction at;
2. throw out any that cannot be the right length;
3. take a cheap checksum through the mask;
4. check what is left against the signature and the return.

- **Checksums** can be small and simple (a CRC or a sum); they are the
  quick test, not the safeguard. The safeguard is length plus signature, which
  looks at something else.
- **Several short checksums** are worth having for speed, not for fewer
  false matches: one over the start of a function rejects most offsets.
  "The legal line" limits them. Each is narrow beside the bytes it covers,
  together they stay far short of them, and one over only an instruction or
  two is worked out locally and never shared.
- **Where to look** is the processor's to say. MIPS instructions are four
  bytes and aligned, so a quarter of the offsets are enough. The 8086 has no
  such rule and must be searched at every byte, and its mask cannot be laid
  down until instructions are decoded. The search code must know none of
  this: it asks the processor for the offsets, the mask and (optionally) a
  quick "could not start an instruction here" check.
- Length is known because *you* record it when you identify a function. Finding
  where an unknown function ends is a harder problem and not part of this.

A match produces a function entry, the same kind the registry already
takes, so the finder feeds the rest of the program with nothing new to join
it up. Checksums are kept in the entries for the game's functions, where
"The legal line" allows one. A function too small for one is found from its
callers or given by address.

**Not built.**
