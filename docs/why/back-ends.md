---
description: One package for each processor, built as it is needed.
---

# Back ends

## Instruction classes

**Decided.** An instruction's encoding and its behaviour live together, as
long as the instruction itself stays the same. A set of plain "pure"
instructions (an opcode and how its operand is laid out) is the definition.
One instruction class reads a definition and deals with state.

- An instruction's definition is data, and is added to its processor's
  registry **explicitly**, by that processor's package. Nothing registers
  itself by being defined or imported. A definition added twice is an error.
- A subclass is written only for an instruction that behaves differently,
  and it is added to the registry the same way.
- A **context** (`ctx`) carries what an instruction needs to know about the
  processor, such as the flags that make an immediate one byte or two on the
  65816. It belongs to the back end for that processor and does not cross into
  the middle.
- What an instruction does that is specific to a mode is left undefined. Nobody
  can foresee what every console will want, so for now definitions hold opcodes
  and the structure is kept loose enough that mode-specific behaviour can be
  added later.

The instruction set tables in `glorp.isa` are the opcode data the
definitions will be built on. **Built:** the tables, MIPS I's definitions,
registry and instruction class, and the 65816's definitions and registry,
made from its table. The SPC700 and the 6502 were built after this.

Keep the three populations apart: functions known to the registry (data),
instruction definitions (added by each processor's package) and the machines
themselves (brought in by `load_extra` in the file's `meta`). They look alike
and are not the same thing.

## Building a back end: on demand, and loudly

**Decided.** Two rules for every processor's back end. They come from one
wish: that what to implement next is never a mystery.

- **Build on demand.** An instruction, a decoder or a lowering is written
  when real work first needs it, and not before. Nobody sets out to cover an
  instruction set. Most patch work touches a small fraction of one, each
  entry added is one more thing that can be subtly wrong (a function code, a
  field width), and a small set that has been read and checked is worth more
  than a large one nobody has looked at. The tables in `glorp.isa` are the
  reference to copy from; what is *registered* grows with need.
- **An unregistered entry is a hard error, in both directions.** Encoding an
  operation that has no entry, and decoding bytes that have none, both raise.
  The error names what was missing: the mnemonic, or the opcode (with its
  prefix or sub-opcode) and the address it was found at. There is no
  "unknown" operation, and no placeholder that lets the run carry on, because
  a quiet stand-in is a wrong answer that looks like a right one. The error
  is the to-do list: it says which entry to write next.

This is the same stance as the start-up report above, applied to code and not
to names: gaps are allowed to exist, and they fail at the point of use, saying
exactly what is missing. A consequence worth knowing: decoding a stretch of
*data* as if it were code stops at the first byte pattern nobody registered,
or worse, decodes it to something plausible. The remedy is the `inline_data`
annotation (see below), not a fallback in the decoder.

## One processor, one package, one registry

**Decided as direction. Built for MIPS I**, behind the interface in
`glorp.contract`. Each processor's package owns its own
registry of operations and shows the rest of the program the same small face:
encode an operation at an address, decode the bytes at an address, add an
entry. Nothing outside the package looks inside the registry. How it is keyed
and searched is the processor's business, and it differs a good deal:

- MIPS: the primary opcode, then whatever tells its group apart (see
  "Operation codes"). Every instruction is four bytes.
- 6502 and 65816: one byte, with the mode part of what the byte means.
- Z80 and SM83: one byte, or a prefix byte first (`CB`, and on the Z80 the
  `DD`, `ED` and `FD` prefixes too).
- x86: prefixes, then opcode, then mode bytes. Decoding is a small state
  machine and not a lookup. (x86 and the Z80 are named as wished-for
  processors. Nothing here plans them.)

The aim is that **a new processor is a copy of an existing package's layout**
with its own entries written in. The middle does not change, and no processor
shares a table with another by accident. Each registry holds *both*
directions from one table, so that encode and decode cannot drift apart.

- An entry is a definition: data, read by the processor's instruction class,
  or by a subclass for the few that behave differently. The contract the
  registry depends on is small (encode, and decode back from bytes).
- The registry is **per processor, never one global**.

Which registry a definition joins is never inferred: the package that owns
the registry adds it.

## What processors share, and what they do not

**Decided.** One back end is built, completely and concretely, before
anything is lifted out of it. A shared base written from one example has the
wrong shape, and the second processor is what shows where the seam is.
MIPS answers the general questions with the plain answer (every length is
four, there is no mode state, nothing needs relaxing in RAM), so it proves
the interfaces without stretching them. The 65816 and the rest turn on
what MIPS leaves dark.

What is shared is machinery. What is not shared is every answer it asks
for.

- **Shared, written once:** the layout fold and its fixed point, the
  resolver, the tracer's flow and join logic, the memory map, the
  composite segment.
- **Per processor:** field layouts, lengths, the register set, mode state,
  what each instruction reads, writes and clobbers.

The processor meets the rest through a small contract, and no common
ancestor class is needed for that:

- what a processor produces satisfies a few small interfaces: how long it is
  given the context, how it emits given the context, and what it reads,
  writes and clobbers. These are Python `Protocol`s.
- a processor also states plain facts about itself: byte order, word size,
  alignment, its registers and regions, whether it has mode state and whether
  anything in it relaxes.

Consistency lives at that seam. Inside, MIPS's three formats and x86's byte
soup have nothing in common and are not made to.

**The question that decides where a difference goes:** does this processor
need different *behaviour* here, or only different *data*? Different data is
a parameter, not a subclass. The tracer is the example. Its flow, join and
"unknown" logic is the same for every processor, and the register file and
each instruction's effects are the data it is given, so it stays one generic
tool. Mode state is the same: the mechanism that threads a state through
layout is shared, what the state is belongs to the processor, and MIPS's is
empty. Specialise only when a processor really needs a different behaviour,
and let that processor argue for it. A shared base class is for duplication
that has actually turned up between two real back ends.

**Choosing a container.** The operation chosen decides the structure, not the
noun. Objects nest for what contains what: a segment holds instructions, a
struct holds fields. A separate index reaches into them for lookup: address to
object, name to object. The hierarchy owns the objects and the index finds
them, and neither stands in for the other. Anything that must be reached by
address needs an index; anything reached by name needs a map.

## First target: MIPS

**Decided:** MIPS I is first (see "How the plan got here"). **Proposed:**
the scoping below, which was worked out for modding a MIPS game.

If MIPS is the only target at first, most of the machinery is not needed yet:

- **Lifting is nearly absent.** There is nothing to lift until existing code
  is being read, which is a later step of the ladder. Bodies are written by
  hand in the Pythonic subset.
- **Compiling is real, and built.** A body is lowered to MIPS operations
  and encoded ([Lowering to MIPS I](../internals/lowering.md#lowering-to-mips-i)).
  One tree node may become more than one instruction: a call to a known
  function is a jump-and-link plus its delay slot.
- **Known functions are what make it useful.** A call names a function. The
  name is bound from the registry when the body is lowered, not when it is
  written, so a body written once stays correct as more of the game is
  identified. An unbound name is an error at that point and nowhere before.
- **A patch is a body and an injection address.** The address is passed in
  when the body is assembled, so every offset inside it comes out right for
  where it will actually sit. Turning that address into a position in the
  file is the address space's job (see below). A body that does not fit is an
  error, as with `replace`.

The MIPS facts the back end has to get right, and where each belongs:

- **Delay slots.** The instruction after a branch or jump runs before the
  branch takes effect. The assembler does not reorder for the author. *Lowering*
  owns the policy for what goes in the slot, and the default is a no-op. A
  patch written over an existing branch must also not land on its slot (see
  "Other things on the list").
- **Load delays and the other hazards** are glorp's to keep. See "Hazards"
  below.
- **Branch offsets** are signed 16 bit counts of *words*, taken from the
  address of the delay slot: `(target - (pc + 4)) / 4`. A target that is out
  of range, or not word aligned, is an error and is never truncated.
- **Jump targets** are 26 bit word addresses whose top four bits come from the
  address of the delay slot, not from the target. A target in another 256 MB
  region cannot be encoded and is an error.
- **Length** is four bytes per instruction, always. The rule that length is
  asked of the operation still holds; on MIPS the answer is only trivial for
  one *operation*. The number of operations a tree node lowers to is the
  lowering's to say.
- **No pseudo-instructions at first.** `li`, `move`, `la` and the like are
  not instructions; they are lowerings. Each is written when a body needs one,
  by the same rule as everything else above.
