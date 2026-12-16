# Design intent

This page records what glorp is for and the decisions made about how it
will work, including the parts that are not built yet. It is the place to
look before adding a feature, so that the feature goes where the design
wants it.

Sections are marked **built**, **decided** (agreed, not written; "as
direction" when only the shape is agreed), **proposed** (written down, not
agreed) or **open** (still to be settled). The known holes and the order of
work are in [plan-review.md](plan-review.md).
Facts about particular games and consoles are not here: they live in the
`claude_game_notes` repo, and the machines
glorp already knows are on [machines.md](machines.md). The file layouts are
on [data-formats.md](data-formats.md).

## What glorp is for

Glorp reads, rewrites and relocates the code and data of classic games. It
was started for cartridge systems before the Switch.

### Identify it once

**Decided.** Once code is identified, a person should not have to think hard
about the machine it runs on. That is the point of going to and from the
Pythonic text, and it settles design choices that are otherwise even:

- what a person pastes from a disassembler or an emulator is accepted as it
  is, and glorp does the converting;
- the text shows what is meant (a name, a whole address), and never a raw
  field that has to be worked out by hand;
- the machine's rules are glorp's to keep. It asks only when it would
  otherwise have to guess, and then says what it needs.

### How the plan got here

Glorp began as a toolkit for bringing games from various platforms to the
SNES, so the first plan was SNES first. Then PlayStation code needed editing,
MIPS was rolled in, and the work moved to it. These notes were gathered over
five sessions across that change, so where an older passage reads as SNES
first, this is the order that holds:

**Decided.** **MIPS I is the first back end, and the 65816 is the second.**
Both are wanted and both will be used. MIPS goes first because it is simpler
and proves the basic toolchain. The 65816 then proves the parts MIPS leaves
dark. On the PlayStation the first output is a change to what is in RAM on a
running machine.

It does two jobs that share a core, and keeping them apart in the mind is
what keeps the code small:

- **Writing new code.** Your own functions, including "better" versions of
  a game's own.
- **Pointing at existing code.** Naming a game's functions and variables so
  they can be called, copied, replaced or moved. Most of this is a linker and
  a symbol table. It does not need to understand the code it points at.

The compiler that was started is the first job. The README's "repointing" is
the second. The shared part, the descriptors and the lookup that binds a name
to one, is the centre of gravity, and it is what is least built.

### The legal line

Glorp must never carry a game's original code. What is shared is a
*description* of where something is and how to call it, plus patches and
bodies the user wrote. The game comes from the user's own copy at run time.
So a function the game owns is always a location and a contract, never
embedded bytes. Anything that records original bytes stays on the user's
machine.

**Decided exception (2026-12-15): `gbc.memory.OAM_DMA_STUB`.** Those ten
bytes, the widely documented routine that runs the Game Boy's sprite DMA,
stay in the package. The exception is that constant and nothing else.

**Decided: original data is pulled from the user's copy.** Where glorp needs
a game's own bytes (a value to restore, a value to expect before writing, a
stretch to copy), what is shared says where they are, and checksums say that
the user's copy is the right one or find the place in it. The bytes are read
from that copy at run time. This is so that no copyrighted data is involved.

**A checksum of something short is a copy of it**, so it is shared no more
than the bytes are. The CRC-32 of a four byte instruction turns straight back
into the instruction, and a strong hash of three bytes is found by trying
every value in about a second. Both were tried. So:

- a short value never has a checksum of its own. It is a place (an address
  and length, or an offset into a longer stretch that has a checksum);
- a shared checksum covers a stretch far too long to search: the whole
  image, a loaded file, a whole function of some size;
- all the checksums shared over one stretch add up to far fewer bits than
  the stretch holds, as several small ones can be solved together.

**Open:** the least length that may have a checksum.

**Decided (2026-12-16, by the author): no real game data in the work.**
Glorp reads the user's copy when it runs, as above. Building and testing
glorp does not: tests, checks and measurements use made-up games and traces,
and real games' files are not read to try something out. The read-only runs
over real files listed in the handoff were made before this ruling and are
not repeated. The only outside code known to be fine to use is `snesai`'s
own: its loader stub and its sound drivers, which hold no game's code or
data (see "The larger project this serves").

### Testing without an emulator

**Decided (2026-12-16, by the author).** No emulator runs in this project
for the foreseeable future. The traces (`tests/glorp/mips_trace.py`,
`tests/glorp/w65816_trace.py`, and one for each processor added) stand in
for one, and **a test on a trace is good enough to call a milestone done.**
Where this document asks for a recorded run, the same comparison is made
between traces of the original and the changed code, on made-up games.

**Long-term goal:** testing on an emulator. Recorded runs of real play,
a transport to a running game (BizHawk first, SNI for the SNES), and
evidence of free space from play all wait on it. Nothing is designed
around their absence that would have to be undone to add them.

## One language for every machine

**Decided.** The Pythonic subset in `glorp.lexparse` is the common language
for every machine. The tree it parses into is the intermediate form: there
is no second, lower language beneath it. The tree maps cleanly in and out of
the text.

**Decided.** The one tree has two levels. A **portable** node states an
intent and is tied to no processor. A **machine** node is exactly one
instruction, label or run of data for one processor. Their nodes and passes
are in [intermediate-language.md](intermediate-language.md).

The tree was chosen because it is pleasant to have, and it is not claimed to
be the best possible design. If a pass cannot be written well on it, that is
a reason to come back to this section, and not to add a second form quietly.

The tree has two faces:

- a *human* face, printed back out as Python, for the times a person has to
  read it. Most of the time nobody will, and when someone does it has to be
  friendly;
- a *machine* face: the same nodes, carrying what a back end needs.

Resolving a name is **annotation, not translation.** A call to `init` begins
as a bare name. Once looked up it also knows which function it means, where it
lives and how to call it, and it still prints as `init`. Nothing is rewritten
into a lower language. Lowering a portable node does not break this: it
builds a new tree, in the same language, at the machine level.

For this to work a reference to a function is a node of its own rather than a
string. Tree nodes are defined in one place; the front end builds them, the
resolver annotates them and the back ends read them.

**Built:** both levels' nodes, with a lexer, parser and printer that
take step 2 text to a tree and back. The text follows Python's layout rules,
and what would read differently from Python is refused (tabs outside
comments and strings, escapes, floats and names not in NFKC among them).
The portable level's first version is checked and lowered to MIPS I.
**Not built:** the resolver as a pass of its own.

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
[data-formats.md](data-formats.md#variables-and-functions-are-different-kinds).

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

## Actions

**Decided.** An entry says what to do with a function. There are three
actions on a function and the set is closed (a fourth, `site`, acts on one
instruction and is described after them):

- **use**: the function is here, it is this long and it has this signature;
  call it where it is. Nothing is copied or changed.
- **copy**: take the function's bytes out as a function of our own, bound to
  a name. Copying does nothing else. It does not move the function, fix
  anything inside it or repoint callers.
- **replace**: put our own body at the function's entry, and fill what is
  left of its extent. The room is the extent plus any bytes directly after it
  that are marked **free**. Bytes that merely look empty are not room. A body
  that exactly fits, fits. A longer one is an error, and the message says how
  many bytes short it was.
  - The fill is the processor's to say, and is something that stops loudly
    if it is run (on MIPS a `break`, as zero there is a no-op and would
    slide silently into whatever follows). Only the extent is filled. Free
    bytes that the body does not use are left alone.
  - A known entry into the middle of the extent is an error, because what
    entered there would land in the new body or in the fill.
  - If the body cannot be emitted, nothing at all is written.

**Decided (2026-12-15, by the author): `site`.** The fourth action, and the
same rule as `replace` at the size of one instruction, for a function glorp
does not own and does not want to replace whole. It names a place, says
which instruction is expected there, says the change, and says why:

- the expected instruction is **decoded under the state the site says**
  (`m`, `x`, `db`, as `entry_state` does) and never compared as bytes. It
  names the mnemonic and, for a jump, call or branch, **where it goes**; for
  a change over several instructions it names each one's mnemonic. On the
  65816 an instruction's length depends on that state, so a missing state is
  asked for and not guessed;
- the change is one of: `no_op`; `return` (`rts` or `rtl`, as the processor
  returns from there); `retarget` (a jump in its own bank goes elsewhere, or a call becomes a jump there);
  `always` (a conditional branch becomes an unconditional one, same offset);
  `load` (a load from an address becomes a load of a number, which may be a
  named setting the caller gives at build time; so does `adc`, `and`, `cmp`,
  `eor`, `ora` and `sbc`, and a load of a number takes a new one); `hook` (the instructions it
  names become a jump to a named place, which does what they did and comes
  back); `call` (a call goes to another named place); `operand` (the
  instruction stays and names another address, which has to be reachable in
  its addressing mode under the data bank said); `byte` (one data byte, with
  the byte expected there); and `track` (nothing changes, and what is there
  is checked). `no_op` is the processor's own, and is the padding of every
  change that is shorter than what it replaces;
- a hook's way back is named, not typed: the address after what it took and
  where a branch it took went to are names the site gives (`site.next` and
  `site.target`);
- it is strictly in place. A change that is longer than the instruction is an
  error that says how many bytes short, as a replacement is. Nothing moves;
- the receipt records the place and what was done, never the bytes;
- a place that is not what was expected, or that a known entry lands in the
  middle of, is an error and nothing at all is written.

**Built (M5b, 2026-12-16; the spelling delegated)** for the 65816, as
`glorp.sites` and the patcher's `_apply_site`; the spelling is in
data-formats.md, under "Sites". The new bytes are made from the opcode
registry, not laid out, so a site never moves. Settings a `load` names come
from the project's `settings`, which a build may override. A site counts as
an account for the coverage gate at its address, and is not made to have
an access there. A trampoline hook (what it takes moved, and the way back
its own) is proposed and not built.

`site` is the first level of injection and costs nothing in M6. It is named
for the place, because `patch` already means a thing of a different size:
what, to what and when (see "What a patch is"). A `site` is one kind of what.

A copy is the start of other things, which are *transforms on a copied
body* and not actions of their own:

- **lift** turns the copied bytes into the Pythonic form (decompiling);
- **repoint** moves it and fixes what refers to it;
- **recompile** builds it again.

So a function can be copied and kept while ours runs in its place, then put
back when a condition holds. Or it can be copied, parts of it kept, and a
new function built from those parts.

Nothing needed now depends on lifting. A function the game owns can stay a
bare reference to bytes that nothing looks inside; the work of the project is
the glue and the functions being replaced. Decompiling is a tool for later,
chiefly for filling in descriptors.

### Why replace stays strictly in place

**Decided, for now.** A replacement that does not fit is an error rather than
a cue to move things. Moving a function means finding and fixing everything
that refers to it, which is the expensive part of the whole project, and
the first level of injection does not need it. The constraint costs little
and the mechanism costs a lot. A copy is already the front half of a move,
so the way is left open.

### Three levels of injection

Each level may do more than the one before:

| Level | What it does | Needs |
|---|---|---|
| In place | Write and fill, or fail. Moves nothing. | The length of the space |
| Chaining | A long body is spread over free regions joined by jumps. The entry stays put. | A map of free space |
| Repoint | Entries move and everything that points at them is fixed. | Who calls what |

Only the last needs to know who calls a function. The first is what is wanted
now.

**Decided (2026-12-16, by the author):** repointing moves a function's body
first, leaving a jump at the old entry (the chaining level), and moves
entries themselves after that.

**Built (M6, 2026-12-16; the design delegated) for the 65816.** A move
keeps every instruction's opcode and length, so the old place to new place
map of a moved body is one distance, and each instruction's operand is
written again through it (`glorp.isa.w65816.relocate`): what it names in
the body is named where that went, and what it names outside is named
where it was. A branch, `brl` or `per` is aimed again and checked for range
and bank. A call or jump in the program bank has to reach from the new
bank. A long address is named again whole. A read through a data bank that
is known is named again in that bank, and one through a bank nobody said,
or a word immediate, that may name the body is a candidate. Jump tables
the body owns, inside it or not, point where its code went: this is how a
move meets S6. The body's own bytes all have to be known code or data the
map says, as a byte that is neither cannot be written again. Where its
entry moves too, the callers the graph knows, the tables, and the
`pointer`s are written again, and a body built in the same project that
still names the old entry is refused afterwards, as the bodies were bound
before the move was known.

What is at the old place is checked as what is replaced is: a later map
that enters its middle is refused, and so is a known jump into it. A copy
is the same writing again with nothing left behind. **Not built:** moves on
MIPS, moving an entry in a function's middle, tables of two byte entries
and two byte pointers, choosing where a copy goes, and lifting S6 for an
edited body that replaces in place (its instructions are the person's, and
match the original's by nothing glorp can see).

### Entries that may not move, and space that is free

**Decided.** Two facts about a place in memory, kept apart:

- **fixed entry**: this address must be the entry to this function, and
  nothing may move it. On the PlayStation, main RAM is shared with a loader
  glorp does not see, which streams code in and expects it at fixed
  addresses. Moving an entry there breaks the game later and far from the
  cause.
- **free**: these bytes may be written over.

They are not opposites. A function can have a fixed entry and a body that is
free to be laid out anywhere. **Decided (2026-12-15, the choice
delegated):** an entry with no flag is treated as fixed, because a wrongly
fixed entry fails loudly at once ("does not fit") and a wrongly moved one
fails quietly later.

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
made from its table. **Not built:** the other processors' registries.

Keep the three populations apart: functions known to the registry (data),
instruction definitions (added by each processor's package) and the machines
themselves (brought in by `load_extra` in the file's `meta`). They look alike
and are not the same thing.

## How a MIPS I instruction is put together

**Decided and built** (`glorp.isa.mips_i`).

- **Operands differ by behaviour in three ways, and by nothing else.** A
  register operand emits a register number. A constant operand emits a
  value under an extension rule (zero or sign). An address
  operand needs the context to emit, because it needs its own address and
  the address of what it names. Which register or which value is data held
  by the operand, not another class.
- **The field vocabulary is closed**, at eleven: `op`, `rs`, `rt`, `rd`,
  `shamt`, `funct`, `imm`, `target`, `code`, `co` and `cofun`. Every word
  is one of five shapes, and each shape covers all 32 bits:

  | Shape | Fields, from the top | Widths |
  |---|---|---|
  | R | `op rs rt rd shamt funct` | 6 5 5 5 5 6 |
  | I | `op rs rt imm` | 6 5 5 16 |
  | J | `op target` | 6 26 |
  | trap (`syscall`, `break`) | `op code funct` | 6 20 6 |
  | coprocessor command | `op co cofun` | 6 1 25 |

  Coprocessor moves are R and coprocessor branches are I.
  Pseudo-instructions are not fields. They are lowerings (see "First
  target: MIPS").
- **A field is a `functools.partial` over an operand class**, with role,
  doc and width bound and the payload left open. The partial is only a
  factory. What goes in the tree is the operand it builds, an ordinary
  object whose attributes can be read. A separate dataclass per operand
  class would copy that class's arguments into a second place that has to
  be kept in step by hand; a partial works for any class and follows its
  signature.
- **Width is the operand's, and position is never stored.** An operand
  emits `Bits`, a value and a width. The instruction asks each field to emit,
  in order, and packs them, so a field's position is the sum of the widths
  before it. This is the same fold that turns sizes into addresses (see
  "Segments, layout and the assembler"), one level down. Byte order and
  assembling the word belong to the encoder, never to an operand. `emit`
  takes the context for every operand, so those that need it and those that
  do not look the same to the instruction.
- **A fixed field is a constant operand whose payload is already bound.**
  The opcode and `funct` are that, and the code in `rs` or `rt` that picks
  from a group. A field is an argument the caller may supply exactly when
  its payload is still open. An unused field (the `shamt` of an instruction
  that does not shift) is never absent: a fixed-width word has no absent
  bits. A field the processor ignores is zero unless
  said: one that is not zero becomes an operand on the end, named for the
  field (`asm.lui(reg.t0, 0x8001, rs(3))`), so decoding loses nothing.
- **The definition holds the whole word; the call is a projection of it.**
  The caller of `add` passes three registers and never a zero. The
  definition lists every field in encoding order, fixed ones included, so
  that packing needs to know nothing about R-type. The call signature is the
  open-payload fields of that same list, not a second list that could drift.

**Decided and built:** assembly order is not encoding order (`add rd, rs,
rt` writes `rd` first, the word puts it third), so each definition keeps the
order the author types in, as roles out of its one field list. An open field
that order leaves out is an ignored one, and a definition is refused if that
would ignore a register.

### What an instruction is

**Decided.** An instruction has a definition, which is shared and never
changes, and an instance, which is one occurrence in one place.

- The definition is data: mnemonic, doc, and the field list above. Every
  instance holds its definition, so *what is this?* is answered by asking
  the instance (`mnemonic`) and never by checking its type. A partial does
  not make a type of its own, and nothing needs it to.
- There is one base instruction class that every instruction inherits.
  Code that handles instructions is annotated with it. A caller reaches for
  a subclass only when it has a real reason to.
- Instructions that differ only in data (`add`, `sub` and `and` differ in
  `funct` alone) share one class and are made by binding the fixed fields.
  An instruction that really behaves differently is its own subclass. Most
  are the first kind, a few are the second, and neither gets in the other's
  way.
- The instance also holds the facts a trace found for its place (see "What
  is known about memory"), so it encodes without analysing anything again.

For MIPS, then, most mnemonics are a definition and not a class of their
own. Both kinds are added to the MIPS registry explicitly (see "Instruction
classes").

### Operation codes

`OpCode`, `SpecialCode` and `RegimmCode` are one two-level decode written as
three tables. `OpCode` fills the `op` field. `SpecialCode` fills `funct`
when `op` is SPECIAL and `RegimmCode` fills `rt` when `op` is REGIMM.

**Decided (2026-12-15, the choice delegated) and built:** the coprocessor
group is a decode of its own, and the `MFCn` aliases leave `OpCode`. An
alias does not appear when the enum is iterated and `OpCode(0x10)` answers
`COP0`, so nothing can find a move by its value. The decode is:

1. `co` set: a command. An exact `cofun` with a name of its own wins
   (`rfe`), and any other is `asm.cop2(0x0180001)`, with all 25 bits.
2. otherwise by `rs`: 0, 2, 4 and 6 are the moves `mfc`, `cfc`, `mtc` and
   `ctc`, and 8 is a branch, which `rt` makes `f` (0) or `t` (1).

### What is always written

**Decided (2026-12-15, the choice delegated) and built.** So that nothing
has to be remembered to read or write an instruction:

- `syscall` and `break` always show their whole 20 bit code:
  `asm.break_(0x1C00)`, `asm.syscall(0)`. Some tools show that `break` as
  `break 7`, which is the top ten bits. Glorp never uses that form.
- `jalr` always shows both registers: `asm.jalr(reg.ra, reg.t9)`.
- A coprocessor's registers are named with which set they are in:
  `reg.cop2_data9`, `reg.cop2_control31`. Friendlier names (the GTE's) can
  be added to the register index as other names for the same registers.
- An immediate the processor sign extends is written signed (`-24`), and
  one it zero extends is written unsigned.
- A word that is no instruction is still an error, and the error gives the
  `inline_data` annotation that would cover it.

These were checked with a throwaway codec: every shape at its extremes, and
random words, through this text and back with no bit changed. A retail
executable's code section rebuilt identical, apart from two words that are no
instruction: those were refused and copied through as they were. That
executable has over a hundred `break`s with a code that is not zero.

### Registers

**Decided.** A register is an object and not an enum member, and is reached
through an index of names. The MIPS registers are atomic, which is why an
enum would seem to do, but the 65816 accumulator is sometimes one 16 bit
register and sometimes two 8 bit halves by mode. A thing that can be made of
smaller things cannot be a plain constant, and the design must not lean on
MIPS being simple.

Several names reach one register (`$sp`, `$29`): the index maps each name to
the object, and the object keeps its canonical name and the set of the rest.
The operand and the register stay separate: an operand says what kind of
thing is in a field, and a register is a value that operand holds.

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
  and encoded (intermediate-language.md, "Lowering to MIPS I").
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

### Hazards

**Decided (2026-12-15, the choice delegated). The check is built**
(`glorp.isa.mips_i.hazards`, run by `glorp.layout`), **and so is lowering's
padding** for load delays, the only one lowered code meets. **Not built:**
looking at a splice's callers, which needs to know who they are. MIPS I
does not wait for some results. Nobody using glorp has to remember which.

Who keeps the rules:

- **Lowered and translated code never breaks one.** Lowering puts in the
  no-op (`sll zero, zero, 0`) itself.
- **Code written at the machine level is checked and never changed**, as
  nothing reorders for the author. A broken rule is an error that says
  where to put how many no-ops.
- **The game's own code is right as found.** A finding is an error only if
  the function in the user's copy does not already have it: the same rule
  over the same run of mnemonics and registers, counted. So decoding and
  rebuilding never fails on a hazard, nor does moving, and an edit is
  checked for just what it added. This needs no annotation, so it survives
  print and parse. With no original to compare, every rule holds.

The rules, where "next" is the next instruction *run*:

| Rule | What may not happen | From |
|---|---|---|
| load delay | the instruction after a load, `mfcz` or `cfcz` reads its register. `lwl` and `lwr` may read it as the value they merge into, not as their base | manual |
| HI and LO read | either of the two instructions after `mfhi` writes HI (`mult`, `multu`, `div`, `divu`, `mthi`), and the same for `mflo` and LO | manual |
| half write | after a multiply or divide that was not read, `mthi` and then `mflo`, or `mtlo` and then `mfhi` | manual |
| delay slot | it holds a branch or jump, or a GTE command | manual, psx-spx |
| link register | `jalr` with one register twice, `bltzal` or `bgezal` testing `ra` | manual |
| GTE write | a GTE command, or a read of that register, in the two instructions after `mtc2`, `ctc2` or `lwc2`. Three before reading IR1 to IR3 after writing IRGB | psx-spx, cautiously |
| GTE switched on | a GTE instruction in the two after the write to the status register that enables it | psx-spx, cautiously |

What "next" means:

- A branch has two nexts after its slot, and a jump one, as has a branch
  that is always taken (`beq` of a register with itself).
- **A delay slot that is also jumped to has the instruction below it as a
  next as well.** It is easy to miss, and testing found it.
- Where the next is out of sight (the slot of a return or of a call through
  a register, data, or memory that cannot be read) a load or a HI/LO read is
  taken to collide, so lowering does not put one there.
- The value written to the status register is not known, so any write to it
  counts as the one that switches the GTE on.
- A splice is checked on both sides, against the instructions the game has
  there and the delay slots of its known callers.

Not hazards: reading HI or LO early only waits, and so does a GTE read
during a command.

The sources are the MIPS IV Instruction Set manual, revision 3.2, which
marks what applies to MIPS I, and
[psx-spx](https://psx-spx.consoledev.net/cpuspecifications/). "Cautiously"
means psx-spx itself is unsure and the longer wait was taken.

How far they were tested, beyond the unit tests:

- Every row was run over one retail executable's code. The last had a single
  place to look. The only findings were a few GTE writes one instruction
  short of the cautious count, which is what "right as found" is for.
- The first three rows were also run on a model processor over random
  programs, with an interrupt at every point. The model was built from the
  manual, so it shows that the rules follow from the manual and no more.
- Lowered code was checked over random programs, on a trace with the load
  delay. Splices were not tested, and nothing was run on a console or an
  emulator.

### Checking an encoder without hardware

**Proposed.** Two checks that need no console:

1. **Round trip.** Encode an operation, decode the bytes, and expect the same
   operation back. The registry holding both directions makes this one test
   per entry.
2. **Compare with an independent assembler** (Keystone is the candidate) on
   hand-written snippets, byte for byte. It is a development check only: the
   package never imports it, it is not a runtime dependency, and the test
   snippets are written by hand, never taken from a game (see "The legal
   line").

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

## Memory, and talking to a live machine

**Decided.**

- One reason to want a connection to a running machine is to change its memory
  as it runs, and for that glorp needs a way to take memory in, and to give
  out either what changed or all of it.
- Live memory is *sparse*: addresses and the bytes read there, with the
  ability to compare two snapshots and apply a difference. The byte-by-byte
  model of the whole SNES address space in `snes.ram` is for reasoning about
  code while compiling (what aliases what, what is known). It is the wrong
  tool for a socket and should not be what live patching is built on. Mirrors
  there should be stated as "this range repeats that one" and resolved when
  asked.
- A **transport** is anything that can read and write bytes at an address.
  A cartridge image on disk and a running console are the same thing to the
  code that writes to them, which is what lets the same output path serve
  both.
- Timing and conditions ("only after the player has the item", "only in this
  game state") belong *above* the transport, where patches are applied.

The first two connections:

- **BizHawk**, for the PlayStation, over a socket with a remote-call
  interface. Archipelago's BizHawk connector already does this and is the
  first thing to try. Reusing it avoids writing the protocol again.
- **SNI**, for the SNES, over its own interface.

Each gets a small command-line client so that memory can be read and written
from a terminal.

**The two do not behave alike, and the code must say so.** BizHawk's
connector can write only if some bytes still hold the expected value, in one
step. SNI cannot, so the same "guarded write" there is a read, a compare and
then a write, and something may change in between. A transport says which of
the two it is, and callers that care ask.

The PlayStation is a special case in another way. It runs code out of RAM, so
writing code is possible, and the first need is to alter what is already in
RAM. So the first MIPS back end writes into RAM through a transport, and
rebuilding a disc image is not part of proving the toolchain.

## Putting code into a game

**Decided (2026-12-15: the checksum by the author, the rest delegated).
Built** (`glorp.project`, `glorp.patcher`, `glorp.output`, `glorp.cli` and
`glorp.psx.live`), and how to use it is in [command.md](command.md).
**Not built:** a transport to a running game, so the command cannot write
to one, and conditions that look at memory. **Never run on an emulator or a
console:** the author ruled emulators out for the foreseeable future (see
"Testing without an emulator"), so running code is
tested on a trace of a MIPS in `tests/glorp/mips_trace.py`, which has an
instruction cache and no interrupts, DMA, timing or devices. These were the
holes in the way of M3. The spellings are in
[data-formats.md](data-formats.md).

### Which game this is

- **A file is known by the SHA-1 of all of it** (the author's choice; it is
  what game databases publish). Its name does not matter.
- A game's data lists its releases, and each release its files. The files
  that a person gives choose the release. A file that matches none is
  refused, and the error shows the SHA-1 it has. There is no way past this,
  as every address rests on it.
- With more than one release, every entry that has an address says which
  releases it is for, under `versions`. An address never carries from one
  release to another silently.
- A file that glorp patched is known by its receipt (below), so patching
  it again still knows which game it was.

### What comes out

- **What is shared is the project**: maps, bodies and patches. It holds
  none of the game. There is no binary patch format, as a difference of
  bytes can carry the game's own code (`original` values and `source`
  ranges put it there).
- **What is built is patched copies of the user's files**, in a folder of
  their own, and a receipt beside them. An original is never written to.
  These stay on the user's machine.
- The files stay the size they were. Growing an image and handing out banks
  come with chaining and repointing. A checksum inside a format is for that
  machine's package to fix, and a PS-X EXE has none. Putting a file back on
  a disc is not glorp's job.
- An address that is in no file (`.bss`, RAM filled as the game runs) is
  refused when building files, and says so.

### How it is run

`glorp` is a command: `identify`, `list`, `apply`, `status` and `decode`.

- A **project** is a data file that may include others and name files of
  bodies. One patch in a file by itself is a project too, if it includes
  the map it talks about.
- **Applying is one fold over patches.** One command with three patches
  makes the same bytes as three commands with one each, in the same order.
  Several projects are the same fold, in the order given.
- The receipt records the originals' checksums, what came out, and what
  each patch wrote (where, never the bytes). Applying again carries on from
  it, after checking that nothing changed the files in between.
- **All or nothing per command.** One bad patch and nothing is written.
- Applying what is already applied changes nothing. A variable may be set
  again and the later wins. Anything else landing on a replaced function is
  an error that names both patches. To take a patch out, build again from
  the originals without it.
- After each patch the functions patched so far are checked again against
  memory as it now is, as a new neighbour can break a hazard rule.

### How sure free space is

Four grades, weakest first:

| Grade | Means |
|---|---|
| `doubtful` | a candidate near code that runs rarely, or with nothing said |
| `unobserved` | never seen touched in recorded play |
| `unreached` | shown that nothing can reach it |
| `certain` | the machine never uses it, or we moved out what was there |

Code asks for `unreached`. A patch may accept less, by saying so itself,
and the receipt keeps the grade it was given. An entry with no grade is
`doubtful`, so leaving it out can never make space safer. Free space that
overlaps something the map knows is an error.

### What a person has to assert for a replacement

- **inner entry**: a place inside code that is entered from outside.
- **jump table**: where entries are that point into code. They are read
  from the user's copy. A table belonging to a function (`owner`) goes
  when that function is replaced.
- **no return**: a routine whose callers are never come back to, as with
  inline-table jump engines. What follows such a call is not code unless
  something else says so.

Glorp finds the direct jumps and branches into a replaced extent itself,
and they are errors. Where the "jump" is really data, `inline_data` there
says so. What it cannot see (a computed address, code it was not given) is
why the annotations exist.

### Names

A map's name stays what a person wrote. Its name in source is worked out
by one rule: each run of what cannot be in a name becomes one `_`, none is
left at the ends, a leading digit gets `_` before it and a reserved word
gets `_` after it. `game state` is `game_state`. Two that come out the same
are an error that asks for a `symbol` on one of them. `glorp list` shows
both names.

### What a patch is

**What** (a name in the map), **to what** (a named value, a number, bytes,
`original`, or a body) and **when** (a condition). A variable's guards and
a patch's condition both have to hold. They are one grammar and two facts.
A function entry whose action is `replace` is a patch by itself.

A file is built before the game runs, so there `always` applies, `never` is
skipped, and a condition that has to look at memory is an error: it needs
a running game.

### Writing to a running PlayStation

The rule is the author's: anything may be rewritten except the code and
data that are in use. SNESAI's bootstrap shows the way: **hold execution
in a known place while the writing is done.** A console adds three facts
(psx-spx, "i-Cache" and "FlushCache"):

- a store does not change the instruction cache, so old code goes on
  running until the cache is flushed;
- the kernel's FlushCache can hang if an interrupt comes while it runs;
- DMA goes on with interrupts off, so an overlay can change underneath.

So there is a **parking stub**, a small routine of ours that the game calls
once a frame from its main loop, never from an interrupt:

1. the host writes a ticket in the mailbox and waits;
2. the stub turns interrupts off, saves every register on the stack, says
   where the stack is, echoes the ticket and waits;
3. the host checks that each place holds what it expects (which is also
   the check that the right overlay is loaded) and that nothing on the
   stack points inside code it will replace;
4. the host writes, reads it back, and clears the ticket last;
5. the stub flushes the cache, turns interrupts on and goes on.

If the host gives up before writing, it clears the ticket and nothing has
changed. If a write fails, it puts back what was there before it lets go.
If it cannot, it leaves the game parked and says so, as stopped is better
than half written.

The stack check cannot see a second thread or an address kept in a
variable. Those are for the person who chooses the hook. The stub gets in
through a patched file or a save state. It cannot safely install itself
into a game that is already running.

### A build run from Python

**Built (M5c, 2026-12-16; the design delegated, for `snesai`).**
`glorp.analysis.Analysis` is the supported way in for another program. It
reads a project once, from files or from their text held in memory, against
the game's files given as bytes, and its `build` may be called many times,
each with values that are laid over the project's `settings`. A build starts
from the originals each time and gives back what it wrote into each file as
runs of `(offset, bytes)`, by the image's name or the file's key, and never
a folder. The runs are every byte written, the same as before or not, so
that they can be laid over another build of the same file.

What is learned of the originals is kept between builds: the graph of known
code and the coverage gate's verdict, which depend only on the originals
and the map. A write keeps the graph when it touches no known instruction
and changes no known entry (a jump table, a header vector), because the
walk is decided by the bytes it decoded and where it started. So a build
follows again only what its own writes change. A patch that copies a range
into free space changes no code and follows nothing again.

A build may also be given bytes by name, which a `write` patch puts into
free space (built M6b, for `snesai`'s stages): the bytes belong to the
caller, not the project, so one analysis builds one stage after another.
Writing over what an earlier patch wrote, as sites in a copied bank do,
is refused unless that patch says `overwrite: true`. The owner chose a
flag on the patch over a rule for copies alone, so that a project can
always say it means to write aggressively.

The command line writes a made image into its folder, named for the image
with the machine's ending (built M7a, 2026-12-16). The receipt says its
size and fill and not its bytes, which are the build's.

### Warnings

**Decided (2026-12-16, by the author). Built, but for `pedantic`.** A
warning is said and the build goes on. Which are said, and whether they stop the build, is set
by levels, after GCC's `-W` (the command line's `-W all` and so on, and the
same for `Analysis`):

| Level | Does |
|---|---|
| (none) | the warnings glorp always gives, such as a constant where a place is wanted |
| `all` | adds warnings that catch bad practice |
| `extra` | `all`, and every other warning glorp has |
| `error` | turns every warning given into an error, so the build is refused until it is fixed |
| `pedantic` | adds warnings on following the coding standard in source. A stretch goal: it is taken, and says it has no warnings yet |

The warnings there are so far, in `glorp/diagnostic.py`'s terms:

| Warning | From | An error from |
|---|---|---|
| a key the map does not know, code read as values | always | `error` |
| a constant where a place is wanted | always | `all` (the author's ruling: an error in any "wall" mode) |
| a constant nothing uses, an import nothing uses, an inline function nothing calls | `all` | `error` |
| a function dropped by its `env_if` | `extra` | `error` |

`apply`, `list` and `decode` take `-W`, once for each level; `Analysis`
takes `warning_levels`. A project with an error at the levels chosen is
refused when it is read.

## What is known about memory

**Decided as direction, not built.** "Memory, and talking to a live machine"
is about connecting to a running machine. This section is about what glorp
*knows* of a machine's memory. They are different: what is known is a
reverse-engineering record, and live memory is a sparse snapshot.

### The map and the trace

There is one map over RAM, ROM, VRAM, registers and the rest, each in its
address space (see "The one address type"), as regions with their own
properties (writable, reachable at run time, where it is mapped). Bits
become bytes, bytes become types, types become structures, and a location is
tagged with what it is for, whether it is occupied and what it holds, each as
known or unknown. This is the **map**.

Two kinds of fact need keeping apart, because they do not take the same
arguments. A fact about a location (this is the player's health, it is
sixteen bits) is true at every point and belongs in the map. A fact about a
location at a point in execution (here the accumulator is 8 bit, this pointer
resolves there) is different at different points.

- **The trace is a question, not a store.** Given a start with a known state
  and something to find out, it follows the code forward in one pass until it
  can answer, returns the answer, and throws its working state away. What
  survives is the answer.
- **The answer is recorded on the instruction that asked.** An instruction is
  a point in execution, so a fact it needs to be encoded or to choose its form
  holds *there*, and the instruction keeps it. Encoding reads the facts it
  holds and never runs an analysis. This is what "carry each fact forward as
  known or unknown" (see "Reading code") produces and where it is kept.
- **A trace may say it does not know**, and that is a normal answer, never an
  error. At a join, two paths that agree keep the fact and two that disagree
  lose it. A call sets what its convention says it clobbers to unknown.
  Whatever cannot be shown cheaply (a loop it does not iterate, an address it
  cannot resolve, anything through hardware) becomes unknown. **Unknown is
  always safe, and a fact wrongly believed is the only bug.** The trace is not
  an emulator: it does not model stack depth, DMA or interrupts.
- **The trace's scratch state is one named bundle** on the context, which is
  reset whole when a trace ends. It is never a set of loose attributes reset
  one by one, because a forgotten one would carry a fact from one path into
  the next.
- **A trace cannot say a fact is always true.** It follows one path from an
  assumed start. Facts reach the map by being written there by the author,
  from what the traces keep finding. A trace writes only onto instructions. The
  one thing a single observation does establish is existence: seeing an
  address written once proves it is touched (below).

### Occupancy: touched, free, unknown

This is the safety-critical part, for glorp writes into another program's
memory.

- **Touched**: at some point in the life of the program this location is
  read, written or run. One observation proves it, so it can grow
  automatically and never shrinks.
- **Free**: nothing ever touches it. No number of observations proves that.
  Free has to be *established*: by the machine's own layout (regions it never
  uses), by something we did (we moved what was there out), or by proving it
  is unreached. It is a claim we stand behind and never the absence of a
  record.
- **Unknown**: neither. This is most of memory, and it is the safety margin.

Keep touched and free as two explicit sets and never compute free as "not
touched", because that quietly turns everything unexplored into free. **The
injector allocates only from free, never from unknown.**

What a location holds is a separate axis: known or unknown. The two move
independently. A slot can be reserved and its value unknown, or free with its
old value still known.

The "free" in "Entries that may not move, and space that is free" is this
claim. That section says what free permits. This one is how it is earned.

### Evidence from play

On the PlayStation the first source of free space is recorded input: complete
playthroughs of the game replayed in BizHawk with every RAM address watched
for reads, writes and execution. Whatever was never touched is a free
*candidate*. This waits on the long-term goal of testing on an emulator;
until then free space is what the layout and the map say.

That is *not observed touched under this coverage*, which is a confidence
and not a proof. A complete playthrough covers what the game's designers made,
and it will miss code a clean run does not provoke: error and defensive
paths, rare random branches, boundary states, and addresses that depend on
exactly when an interrupt landed. A game whose state combines freely (a
party, a build, an inventory) has writes that only one combination causes, and
finishing the content does not run them all.

So candidates carry a *grade* and not just a yes. The grade is lower near code
of those kinds, whatever the sweep saw. Each injection asks for the grade it
needs: scratch overwritten every frame can take less than a word that must
never change.

Cost is spent in order, cheapest first, each step shrinking the work for the
next:

1. the machine's own layout, which is certain and costs nothing;
2. static reachability: follow what the code can reach. It proves *never* for
   regions nothing refers to, and gives up at indirect jumps and computed
   addresses;
3. the sweep, only over what is left;
4. a check of the few addresses chosen for an injection against the existing
   recordings, which costs almost nothing.

The grades are kept in the map, so confidence once bought is never bought
again.

### Failing loudly

Completeness cannot be reached for a real game, and a large part of the work
is to make what is missed visible, not to remove it. Injected data that can
be verified at run time (a signature, a known value) is guarded, so that a
missed touch stops cleanly and does not corrupt something hours later. The
grade an injection was made at is recorded, so a failure says whether the
risk was priced in or a mistake. This is the same stance as "Building a back
end: on demand, and loudly".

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

### Writing `add(a, b)`

The reverse is a wish: write `add(a, b)` and have glorp choose the
instruction. That is a different engine, the compiler back end choosing
instructions for code someone wrote, and it comes with the MIPS back end.
It is easier than the other direction because what is meant is given and not
guessed, and it does not need decompiling.

## The larger project this serves

**Decided, as intent.** Glorp is the toolchain for one large personal
project: bringing a chosen set of older games onto the SNES (NES, Game Boy
and Game Boy Color first, other machines later), with custom stages and other
new content, plus hacks of games that are already on the SNES. The list of
games and how hard each one is are planning notes, not design, and are not
kept here. Facts about a game go in `claude_game_notes`.

There are two kinds of work and they cost very different amounts:

- **SNES to SNES.** No change of processor, picture hardware or sound
  hardware. How hard it is depends almost entirely on how well the game's
  data is understood. Of the two kinds this is done first, once the 65816
  back end exists.
- **Another machine to SNES.** Translating the code gets the game's *logic*
  and nothing else. Pictures and sound are rewritten whatever the processor,
  because every machine has its own tile format, palette depth, sprite limits
  and sound chip.

**Why recompile rather than interpret.** Translated code that runs natively
on the 65816 can outrun the original, where an interpreter cannot. That
only holds when the source machine is no wider than 16 bits. **Open:** where
that line falls for processors with 32-bit registers on a 16-bit bus (the
68000, and probably the TLCS-900H of the Neo Geo Pocket). The question is
whether the translator is limited by register width or by bus width, and a
small trial on a real routine will answer it better than argument.

**Sound is the main limit,** more than graphics. The SNES sound system is
a sequencer-style sample player, so another machine's sound chip has to be
imitated by code running on the SPC700.

**Decided:** use `snesai`'s drivers, as a cross-platform porting tool for
NES and Game Boy / Game Boy Color games. They are generated from first
principles and hold no game's code or data. As they stand:

- there are two SPC700 programs, one per source console, over one design.
  The transport, upload, sample encoder, table writer and main loop shape
  are shared. Register decoding, the sequencer and the Game Boy's wave
  channel are each console's own;
- each has been proved on one game (Excitebike, Frogger);
- NES sample playback (DMC) is not built, channel status cannot be read
  back on either, and the mixers are approximations;
- they are assembled with asar, and the builders import `snesai`'s NES image
  builder, which has to be cut away when they are ported.

**Decided (2026-12-16, by the author): asar is not acceptable.** Glorp
does not call an outside assembler. It is to mature until, with some
rewriting, it assembles `snesai`'s own code (the loader stub, the sound
drivers and what goes with them) from the intermediate form. The long-term
plan is to translate that code of `snesai`'s into the intermediate form so
that this can be done. It needs an SPC700 back end for the drivers.
asar may be run on the author's machine only to make a reference build to
test glorp's output against. Glorp itself never calls it.

### What comes from snesai

**Decided.** `snesai` has working translators and the tools around them. A
piece is brought into glorp **when it generalizes**. Otherwise it stays
where it is and is used as a reference. Nothing is ported ahead of need.

| Piece | Standing |
|---|---|
| Sound drivers, their transport and comparison tools | keep, rewritten in the intermediate form and assembled by glorp |
| Loader stub | keep, rewritten in the intermediate form and assembled by glorp |
| 65816 cycle-counting interpreter | likely keep, as a test oracle |
| 65816 assembler's branch relaxation | reference: it is one bank, with fixed widths |
| SM83 flag liveness, register mapping, differential tests | likely keep, behind the translation rules |
| NES patch-the-sites method | reference, as translation's identity rule |
| Per-game site tables and shims | reference |

Everything but the first row is a first reading, to be checked against "does
it generalize" when the piece is needed.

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

**Proposed, not yet decided.** Decoding is the same problem as flow analysis,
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

## Ranges end one past the end

**Decided and built.** Every range, in code and in files, has an exclusive
end: one past the last address. Its length is `end - start`, two that meet
share a number, and one that reaches the top of a 16 bit space ends at
0x10000. Prose and notes may still say "0x2000 to 0x3FFF", as the hardware
manuals do. A field or parameter named `end` never means that.

## Addresses are logical, not file offsets

**Decided as direction, not built.** A cartridge is banked, so the number in
an instruction is a bus address and not a position in the file. A function's
identity is therefore its **logical address** (space, bank and offset, see
"The one address type"), never its
offset in one particular file. The offset is an accident of where the bytes
landed in this image.

- A small, separate **address space** object converts both ways: logical
  address to file offset (nothing when the address is RAM or a register), and
  file offset to logical address. One exists per cartridge layout (LoROM and
  HiROM first). It knows nothing about opcodes.
- The 65816 has long forms of jump and call that carry the bank, and short
  forms that use the current *program bank*. So the program bank is one of
  the facts carried by the decoding state above, and the data bank is the same
  for absolute data accesses. With them a direct jump or call is resolved by
  plain arithmetic.
- **Repointing is a rewrite of logical addresses.** Choose a new logical
  address for a function; the address space says where its bytes physically go;
  every direct reference to the old address is found and rewritten through
  encode. The same pair of conversions serves extracting a function, copying
  it and moving it, which is why they are one object and not three.
- RAM is another space of the same kind (work RAM and its mirrors).
  Knowing which RAM address a store hits is arithmetic. Knowing *what value*
  ends up there is not needed for repointing and is not attempted.
- On the Game Boy the current ROM bank is runtime state, set by a store to a
  register and not by an opcode. When that machine is done, finding those
  stores is the same job as the "store into ROM space" note in
  [machines.md](machines.md#what-the-three-have-in-common).

**Repointing is the next thing to design.** Moving functions is under "Left
out on purpose" only because it was expensive and nothing needed it; it is
now the main intended feature of the recompile step, and the in-place rule for
`replace` stays as the first level only. Nothing about it is built: no
repoint architecture exists yet, and the earlier work spent its effort on the
instruction set. Design it from the logical-address model above.

### The one address type

**Decided (2026-12-15, the choice delegated). The type and its range are
built** (`glorp.address`), and on the PlayStation so are same place,
pasted numbers and file conversion (`glorp.psx.platform`, `glorp.image`).
**Not built:** which bank a bare number in code means. An address is three
facts and nothing else:

| Fact | Is | Examples |
|---|---|---|
| space | whose numbering the number is in | `psx`, `psx.vram`, `snes`, `GAME.EXE` |
| bank | what is switched or loaded in there, if the number does not say | an overlay's name, a Game Boy ROM bank. Usually none |
| offset | the number as that space writes it | `0x80012340`, `0x808000` |

- **The number is the one a person sees** in a disassembler. A bank that is
  already in the number (the SNES's) is not taken out of it. A machine's
  main bus is named for the machine, and a file is a space of its own, so a
  position in a file is an address too.
- **An overlay is a bank.** PS1 games load different code at one address,
  which is the same problem as a switched ROM bank and gets the same answer.
- **An image is a bank. Built (M5c, 2026-12-16; the design delegated, for
  `snesai`).** Two cartridges in one project (a source and a target) have
  the same bus addresses and different bytes, so each image a project names
  in `meta.images` is a bank, and its name is in every address in it. The
  layout is the image's: the machine is told it when the image is loaded,
  and its place rule asks for the bank, so `0x008000` is `0x808000` in a
  LoROM image and `0xC08000` in a HiROM one. A jump's target keeps the bank
  of the instruction, so code in an image stays in it. An address where an
  image loads has to name it, as an overlay's does. What code in an image
  reaches is in the image where the image loads it, and in no bank
  elsewhere (RAM). **Not built:** code that runs from a HiROM bank's mirror
  below 0xC0 is taken to run in the bank's 0xC0 spelling, so a `jsr` from
  there to the bank's lower half is read as ROM, where the processor would
  reach the system area. A made image is bytes of one fill, with no header,
  so it says its layout. **Built (M5c): HiROM**, in `loaded` and the place
  rule. ExHiROM and anything past 4 MB are still refused.
- **Equal and same place are two questions.** Addresses are equal when all
  three facts are. Whether two reach the same place is asked of the
  machine's address space object, which knows the mirrors: `0x80012340`,
  `0xA0012340` and `0x00012340` are one place on the PS1. Map lookup,
  overlap and "is this free" ask about the place. Encoding and printing keep
  the number as written, because the segment means something (cached or
  not, and whether a jump reaches).
- **A bare number in a file is accepted as pasted.** It is on the main bus
  unless its entry says otherwise. On the PS1 one below 2 MB is taken to be
  an emulator's RAM offset and becomes its usual `0x80...` address. This is
  for numbers in files only. A number in code is never changed.
- **Files and memory convert through what is loaded.** The executable's
  header gives its mapping and an overlay's declaration gives that
  overlay's. An address with no place in any file (`.bss`) says so.
- **A bare number in code is bound from where it is used.** Inside an
  overlay's own range it is that overlay. Outside every declared overlay it
  is what is always loaded. Anything else is left unbound and reported,
  even if only one overlay is known there, as others may not be known yet.
  It still encodes to the same number. Only moving it needs the answer.
- **Operands hold whole addresses.** A branch or jump is written with its
  target (a label, a name, or the full number), never with the offset or
  the 26 bits in the word.
- **A range** has one space and one bank, a start and an exclusive end, and
  does not cross a segment.

The middle passes addresses along without looking inside them. Each
processor's and machine's package supplies the questions above.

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

## Annotations that are not functions

**Proposed.** Function entries are not the only thing a person must
sometimes assert about a game's bytes. The kinds (see
[data-formats.md](data-formats.md#annotations-that-are-not-functions)):

| Kind | Says |
|---|---|
| entry state | the decoding facts that hold on entry to an address, to break an ambiguity |
| jump table | where it is, how many entries, how wide each is |
| inline data | bytes inside code that are not instructions, and how many |
| inner entry | a place inside code that is entered from outside |
| no return | a routine that is never come back from |
| register | a hardware register and the device behind it |
| timing | a function whose timing is part of its behaviour (see below) |

Annotations describe where and how long. They never hold the game's bytes
(see "The legal line").

**An extracted function must not carry the game's code.** It is tempting to
say a lifted function is a portable artefact that can be dropped into another
ROM. That is true of what the user's own run produces on their machine, but
what is *shared* is only the description, the fingerprint and the user's own
bodies. Lifted original code stays local, as everything else that records
original bytes does.

## Behaviour must stay the same

**Decided, as the governing rule.** The *consistency principle*: the same
game must behave the same way, quirks included. Players expect and use the
glitches, priorities, lockouts and frame tricks of a game they know, and on a
SNES-to-SNES hack they will notice a change. A reimplemented function may be
cleaner, but it may not change what a player can do.

The test that follows from it: a recorded run of inputs (a tool-assisted
recording) played against the original and the patched ROM should keep the
game's observable state in step, frame by frame. The comparison is of memory
the project already knows the meaning of, not pixels. It is a *diagnostic*,
not a promise for every function: demanding exact parity on everything is
more than the project needs, and the expensive cases are where players
genuinely depend on timing. Until an emulator may run, the comparison is
made between traces of the original and the changed code, on made-up games
(see "Testing without an emulator").

Two things break that parity even for a perfectly faithful translation, and
both come from being *faster*:

- **Random numbers driven by timing.** Many games advance their generator
  once per idle-loop pass, or read a frame counter at input time. A routine
  with the same result but a different number of passes changes every later
  random draw.
- **Lag frames.** When the original does more than fits in one frame, the
  game visibly stalls a frame. Players and recordings rely on exactly where
  that happens. Faster code removes the lag and desynchronises everything
  after it.

**Decided: timing is an aim and not a guarantee.** No promise of timing
parity can be kept in practice, so none is made. The reasoning is:

- translation loses cycles, and replacing hot functions with optimized ones
  wins more back than it loses, which has held in practice;
- where that leaves time over, *eat cycles* to stay with the original. That
  is preferred to not optimising, and to re-creating each glitch by hand.

A function's **timing contract** is the cycle count that the rest of the
machine can observe: a target to aim at, taken from the original's budget.
Missing it is reported and is not an error. It can be missed with everything
done right, as a slower routine has nothing to eat and a routine's cycles
depend on its path.

**Open:** over what span the surplus is eaten. If every function waits out
its own difference, the gains of the fast ones can never pay for the slow
ones, which is the bet above. The leaning is to pad over a span between two
points that synchronise (a frame, up to the wait for vertical blank), and by
the function only where it is annotated. Padding also changes lengths, and
so which branch forms are chosen, so it must be settled with layout.

The simple contract is one total. A function that touches the picture or sound
hardware at a particular point *inside* its body (a split of the screen on one
scanline, a write timed to the horizontal blank) has also to hit those same
points, so its contract carries a list of **checkpoints**: cycle offsets at
which an externally visible write must land. That is a real limit on how freely
such a function can be restructured, and which functions have it is mechanical
to find: a write to a picture or sound register anywhere but the end.

**Open:** exactly how the padding is emitted (a wait loop, no-ops, a timer
read), and how a checkpoint list is verified. The recorded-run comparison is
the natural check that a list is complete: a divergence that survives an honoured
contract means a checkpoint was missed.

## Hardware the translated code talks to

**Decided in principle, not built.** Do not model a device's *behaviour* by
hand. Game quirks (a game that ignores left and right together, one that
prefers a direction, one that has a bug) are in the game's own code, which
reads some bits and branches. Carry that code across through the normal
pipeline and the quirk comes along unchanged. What has to be right is only
that the code reads *the same bits it read on the original*. So the work is
at the register boundary, and the register annotation kind above exists for it.

- NES to SNES joypad access is nearly literal: the SNES port descends from
  the NES one, and uses the same latch-then-clock protocol.
- Game Boy to SNES needs a small shim. The Game Boy selects a group (pad or
  buttons) by a write and reads four bits back, where the SNES shifts bits out
  serially. The shim presents the Game Boy's register to the translated code,
  backed by the SNES pad. The game's own logic above it is not touched.
- Code that drives the pins by hand, with its own timing, is not covered by a
  shim. Mark it with the timing annotation and deal with it one game at a time.

**Wanted: an object-oriented face on the new code.** Object orientation is
the preferred way to *write* glorp's own code, and it fits. The line is where
it sits. A clean `Joypad` that the new code (a stage loader, say) calls is
fine, so long as it holds no game-specific logic and *wraps* the translated
routines. It must not *replace* them by re-deriving a quirk in a class. The
translated routine underneath stays opaque and is never tidied, because
tidying it silently decides that an original quirk was a mistake.

**Open:** whether register shims are kept as a registry keyed by
(source, target) pair, like the operations, or are one-off code. And
whether one shim exists per game, or a small set of parameterised quirks. The
first is faithful by construction. The second is neater but needs each game
proved to fit. No decision; this is still being explored.

## Other things on the list

- **Testing on an emulator**, a long-term goal (see "Testing without an
  emulator").
- **Assets**: graphics, then audio, after code. `glorp.machine.tiles` and
  `color` are the first part.
- **More machines**: see "Adding a machine" in machines.md.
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

## Left out on purpose

For now, and each can be added when something needs it:

- building the moving of functions and the finding of who calls them, until
  it is designed (the next thing to design: see "Addresses are logical, not
  file offsets");
- decompiling past step 2 of the ladder (recovering blocks, `if` and loops).
  Step 2, assembly wrapped in Python, is wanted first;
- more than one calling convention per processor beyond naming the field;
- a mirror model that holds every byte as an object;
- generating code for any processor other than MIPS I and the 65816 (and
  the SPC700 code of the sound driver).

## Still open

- The questions and holes in [plan-review.md](plan-review.md).
- The least length of data that may have a shared checksum.
- The parts of [intermediate-language.md](intermediate-language.md) marked
  proposed. The verifier was agreed as written (2026-12-16, delegated).
- Folding an address-building pair, or noting it. (Leaning: note.)
- Exactly what the descriptions in the variable map should say; Archipelago
  needs them as much as glorp does.
- Specialise or demand one stated truth when decoding state is ambiguous at a
  join. (No preference yet.)
- Where the "no wider than 16 bits" line falls for 32-bit registers on a
  16-bit bus.
- Over what span timing surplus is eaten, how the padding is emitted, and
  how a checkpoint list is verified.
- Register shims: a registry keyed by source and target, or one-off; one per
  game, or parameterised quirks.
