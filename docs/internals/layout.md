---
description: Reading code, placing it again and proving what reaches it.
---

# Decoding and layout

## Reading code: operations and decoding state

**Decided.** The first-class thing is a single **operation**, and code is
moved in and out of the tree by decoding and encoding operations. An
operation is a small pluggable unit (one definition per opcode) and not
a method of one huge class per processor. This is the same population as the
instruction classes above: the aim is that adding or fixing one instruction
never means editing a file that holds all of them.

Each operation is a pair of inverses:

- *decode* turns bytes into an operation, and *encode* turns it back into the
  same bytes;
- *lift* turns an operation into a tree node (`asm.lda(...)`, step 2 of the
  ladder below), and *lower* turns the node back into an operation.

Repointing depends on the symmetry: decode, change an address held in the
tree, then lower and encode, with no separate encoder to keep in step.
Fixing the length of an operation needs the context, because on the 65816
whether an immediate is one byte or two depends on the flags. So *length is
asked of the operation, given the context*, and is never read from a table.

**Built** (`glorp.flow`). Decoding is the same problem as flow analysis,
and does not need an emulator. What changes how bytes decode is a small,
fixed set of facts (on the 65816: the `m`, `x` and emulation flags, the
program and data bank, the direct page). Instead of running the processor,
carry each fact forward through the control-flow graph as *known value* or
*unknown*:

- an instruction that sets a fact (`sep`, `rep`, a long jump) updates it;
- a branch passes it to both ends;
- where two paths join, the facts are merged, and a fact on which the paths
  disagree becomes unknown.

An unknown fact that decoding needs is an **ambiguity**, and it is reported,
not guessed. The fix is an annotation giving the fact at that address (see
below). This holds for every path at once, which a single emulated run cannot
claim, and that is the reason to prefer it. The flow engine is written once,
in the middle, and is driven by each processor's operations; the NES needs
almost none of it.

**Open:** when a join is ambiguous, whether to *specialise* (emit one copy of
the code per incoming state) or to *demand one stated truth* and report any
caller that disagrees. Specialising is automatic but grows the output and
complicates repointing. A single truth is simpler and costs annotations. No
preference yet.

**Decided**, with the two levels: an operation's *occurrence* is a machine
level node, which is plain data in the tree. Its *definition* (how it
encodes, what it does) stays in the processor's registry. So there is still
no second language, and the middle still imports no machine.

## Segments, layout and the assembler

**Decided as direction, partly built.** Code is assembled as segments that
resolve against each other. `glorp.layout` places functions, encodes the
whole pool or none of it, and has the checks run. Declared segments are only
a table of names and addresses so far, and packing is the caller placing
one function at the end of the last.

- A **segment** answers how long it is, lays itself out, and emits itself. An
  instruction is a leaf. A function is a segment made of segments, and so is a
  region of free space that several functions are packed into. Length and
  emission both distribute over what a segment is made of, so the same fold
  works at every scale.
- A segment's inside is laid out relative to its own start. Its absolute base
  is assigned when it is placed, and emission takes that base and the context.
  So a segment can be placed anywhere without being rebuilt.
- A segment is **defined** (it has a body and contributes bytes) or
  **declared** (a function the game owns: an address and a signature, no
  body). They answer the same questions and a caller cannot tell them apart.
  A declared segment is the **use** action, in code.
- The **pipeline** is: expand pseudo-instructions, lay out, encode. Nothing
  encodes while laying out. The context given down to an operation holds only
  facts: its own address, and a lookup from a name to an address. An operation
  never reaches into the assembler.
- **No patching afterwards.** Every address is known before encoding starts.
  Addresses the game owns are constants loaded into the symbol table up front.
  Functions glorp places are given theirs during layout. So a forward
  reference is resolved by the second walk, not by a placeholder filled in
  later. A relocation record would only be needed for a symbol that does not
  exist when assembling, and none is planned.
- **Where the addresses come from is both.** The game's are fixed in advance.
  Our own functions are placed at modification time, and in the worst case
  packed into free regions, where the length of one decides where the next
  starts. So layout runs over the whole pool of segments, and a unit is not
  encoded alone.

### Layout is a fold that carries state

**Decided.** Layout walks the operations in order carrying the state that
changes their length (on the 65816, the `m` and `x` flags), asks each for its
length *given that state*, lets it change the state, and adds the lengths
up. A function's start is the fold up to it, and the next function starts
after it. Variable length costs nothing extra: it is what the fold does
anyway. On MIPS the length is always four and the state is empty.

**Built,** with one change that the 65816 needs: the state follows the
branches and not only the order (`glorp.flow`). Where two ways in disagree
the fact is unknown until an `entry_state` says, and a call is taken to
come back with `m`, `x`, `db` and `dp` as they were.

On the 65816 a written width is meaning, so nothing relaxes by itself: a
branch out of reach is an error that names `brl`.

There are two reasons a length can vary, and they are different:

- **Intrinsic.** The length follows from the opcode, the addressing mode or
  the processor state. It depends on what the code *is*, never on where it
  sits, so the first walk settles it.
- **Relaxation.** The length depends on a distance, so on addresses, so on
  the lengths of everything between. Only this needs repeating.

**Proposed.** Relaxation starts every operation short and promotes the ones
that do not reach to the longer form. A promoted operation stays promoted:
it is never put back, even when a later pass would let it. Growth only ever
goes one way, so the loop must end, and without that rule two branches
that straddle each other's limits could trade places for ever. The walk
repeats until a pass promotes nothing.

MIPS does not need this now. A branch reaches 128 KiB each way, so a branch
inside a function cannot miss. A jump reaches anywhere that shares the top
four bits of the address, which is all of main RAM. "Branch offsets" and "Jump
targets" above stay errors when out of range, and nothing here changes that.
The walk is shaped so that processors that do relax can, and the 65816 is the
first that would.

**Built, for finding jumps into what is replaced.** Where instructions
vary in length, each byte of the game could start one. The scan tries every
byte, and what it finds is one of three:

- **A jump:** an instruction starts there, in a body glorp wrote or reached
  by following known code (below). A value written over a reached
  instruction counts too. Always refused.
- **Inside an instruction:** in a body glorp wrote, or reached before any
  call in a function that could all be followed. Left out.
- **Possible:** all else, including what merely follows a return, what
  follows a call, and all of a function that runs off its end or cannot be
  read, other than the jumps reached in it. Refused, unless that one patch
  says `accept_possible_jumps: true` (the author's decision, 2026-12-15).
  Its step says how many it accepted. A later map that makes one known is
  refused, as the word never covered that.

**Built (M5a, 2026-12-16; the design delegated): one graph of known
code** (`glorp.jumps.KnownCode`). It follows every root at once: every
entry the map gives (functions, `inner_entry`, `no_return`), every target
of a jump table, and the header's entries, wherever they are. A known jump
or call out of a function is followed into wherever it lands, so what one
function enters in another is known. It works on the bytes as they now
are, and is built again after any write, and every replaced function is
checked again after each write, so a value that shifts code into a jump is
caught. Each reference it meets (source and target) is kept, and so is the
state each instruction was decoded in, for the coverage gate. Running off
the end of a mapped function, an indirect jump with no table it owns, and
what cannot be decoded each make that function unsure, and code in no
function makes all such code unsure: nothing in what is unsure is ever
"inside". It replaces `jumps.Walk`; `glorp.decoder` still has its own walk,
for turning a function into source.

A linear decode proves nothing here: a byte of data after an `rtl` puts it
out of step and hides a real jump. After a call neither does flow, as a
jump engine takes what follows for its table. So following assumes only
that the map's extents and widths are right, that both ways of a branch can
be taken and that no instruction overlaps another that is reached.

In a real 2.5 MB LoROM with no functions mapped, 41% of 16 byte spans had
something possible, 70% of 64 and 83% of 256, and so did 530 of the 589
places that two or more `jsl`s go to, at 128 bytes.

**Decided (2026-12-16, by the author): a header's entries are known
entries,** by definition. The cartridge's interrupt and reset vectors and
a PS-X EXE's initial program counter are given by the `Platform`, and are
treated as an `entry` of the map would be: a replacement they land in the
middle of is refused, and no opt-in covers them. **Built** (M5a):
`Platform.entries`, every SNES vector by name and a PS-X EXE's initial PC,
roots of the graph and entries for every check, a later map's included.

**Built (M5a): an edited body keeps what is jumped through to.** A body
with an indirect jump is refused unless each target, inside the function,
of a jump table the function owns holds the same instruction at the same
place. With no table, the body's code has to be unchanged. Moving those
targets is M6's. **And a caller's slot is checked:** on MIPS the hazard
check of a replaced function takes in each jump or call of the game's own
code into it, with its delay slot, and excuses only what the user's copy
already did there.

### The coverage gate

**Built (M5a, 2026-12-16; the design delegated, for `snesai`).** A map
can say that every access to a range of memory has to be accounted for:

- `watched` names a range (`label`, `address`, `length`);
- `accounted` names the place of one instruction whose access is handled;
- what is data is said with `inline_data`, as for the graph.

The gate looks at the user's copy before any patch. In known code it
decodes each instruction in the state the graph reached it in; in all else
it sweeps straight through, in bytes unless told, which is a search and
not a proof, and finds data that only looks like code. An instruction
whose address is in a watched range (data bank, program bank, bank zero or
long, as its mode says; mirrors are one place) is a **direct** access, and
a block move naming a watched bank is a **move**. Either, with no account,
refuses the build, and so does an account with no access at its place.
**Indirect** accesses, and **unbanked** ones (an absolute address where the
data bank is not known, a direct page one where the page is not), cannot be
judged from bytes: they are counted in the refusal and do not cause it.
Only a running game can clear them, which this project does not have.
Built for the 65816 only. M5b's sites will be accounts of their own.

**Open:** what any other pointer enters is not seen unless the map says so
(the `pointer` annotation of M6).

**Proposed.** A call is a segment that picks its form once its target is
resolved: `jal` for a target in range, loading the address into a register
and jumping through it otherwise, `JSR` or `JSL` on the 65816. On MIPS in
main RAM it is always the first, and the choice is there for the other
processors.

A join where two paths reach a label with different `m`/`x` states makes the
length after it unknown. That is not inferred, and it is not a layout
problem: it is the *entry state* annotation below, given by the author.

## Where the code goes

**Decided, partly built.** The middle of the program does not know any
machine. Machines sit at the edge, and the dependency runs one way:

- the tree and the code that builds it depend on nothing about a machine;
- the resolver, registry and descriptors depend on the tree, not on a
  machine;
- a machine's package depends on the middle, never the other way round.

If the middle ever imports a machine, that machine's assumptions start to
leak into everything. **Built:** the SNES and the PlayStation are both
under the one middle, through `glorp.contract`. The SNES assembler that was
the top of the tree is gone.

Most of the layout that exists already follows the rule: `glorp.isa` holds
processors apart from the machines that use them, and `glorp.machine` holds
what machines share.

## Jumps whose target is not in the instruction

**Proposed.** Direct jumps are the easy case (above). An indirect jump or call
takes its target from memory or a register, and in general that cannot be
known without running the code. The rule is to *prove what can be proved, and
say so when it cannot*, in this order:

1. **Flow facts** settle direct jumps and the state that decoding needs.
2. **Idiom matching.** Work backwards from the jump through whatever
   computed the target. The common 6502-family shape is two indexed loads from
   adjacent tables feeding a pointer that is then jumped through. Recognise the
   shape, then find the table's length from the bounds check that guards the
   index, and read the table straight out of the cartridge.
3. **Annotation.** Where the shape is not recognised, or the bound is
   checked somewhere far away (say, once at level load), a person states the
   table and its length.
4. **Symbolic execution** is a possible later step for a shrinking set of
   hard cases. It can fail to finish, so it is never the main tool. Not
   planned now.

**Decided: whether unknown is an error depends on what is being done.**
Analysis never guesses. It answers *unknown*, and the operation asking
decides what that costs:

| Operation | An unresolved indirect jump is |
|---|---|
| reading, printing, tracing | unknown, and reported |
| rebuilding at the same address | fine: every target is where it was |
| proving space is never reached | no proof for whatever it might reach |
| repointing | an error, unless an annotation gives its targets |
| translating | an error, unless annotated or sent through a run-time dispatch table that fails loudly on a miss |

A return by the processor's convention (`jr $ra`, `rts`) is not an indirect
jump in this sense.

**Built, for moving:** layout refuses to put a function somewhere else if it
has a jump through a register, until there is an annotation to give the
targets. A *call* through a register is let through, as it comes back to
wherever it was made from. Its target is not followed.

A body that replaces code in place and jumps through a register has to keep
its targets where they were, or say them with a `jump_table` it owns. A
function wholly in a made image is let through: made bytes are no one's
code, so nothing of the game's could land in them, and the body's own
tables point where its own labels are.

**Report loudly.** Either way the report names the address and shows the
partial trace it managed, so the annotation can often be written from the
report alone. A silent gap in the graph is worse than a failure.

Things that defeat this kind of analysis on 8 and 16 bit machines, and so
need annotations rather than cleverness: self-modifying code; data placed
inside code (a call followed by argument bytes that the callee reads off the
return address); computed jumps that are not table lookups; and hand-written
code that ignores any usual calling convention. None of these is a reason to
doubt the approach. They are where the annotations earn their keep.
