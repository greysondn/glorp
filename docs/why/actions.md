---
description: What a patch may do to a game and how it gets there.
---

# Actions and patches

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
[Data files](../reference/files/index.md), under "Sites". The new bytes are made from the opcode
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

## Putting code into a game

**Decided (2026-12-15: the checksum by the author, the rest delegated).
Built** (`glorp.project`, `glorp.patcher`, `glorp.output`, `glorp.cli` and
`glorp.psx.live`), and how to use it is in [Use the command](../how/apply.md).
**Not built:** a transport to a running game, so the command cannot write
to one, and conditions that look at memory. **Never run on an emulator or a
console:** the author ruled emulators out for the foreseeable future (see
"Testing without an emulator"), so running code is
tested on a trace of a MIPS in `tests/glorp/mips_trace.py`, which has an
instruction cache and no interrupts, DMA, timing or devices. These were the
holes in the way of M3. The spellings are in
[Data files](../reference/files/index.md).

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
