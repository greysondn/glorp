# Handoff

Written 2026-12-15 at `a483b67`, on `claude/glorp-setup-planning-d1be9e`,
for whoever works on glorp next. It says where things stand, what dangles
from M1 to M5, and what M6 and M7 are meant to be. Delete an item here when
it is settled, and write what settled it in [design.md](design.md).

**Updated 2026-12-16** with the author's rulings (header entries are known
entries; no emulator for the foreseeable future, and traces are enough; no
real game data; no asar) and the new milestone order in
[plan-review.md](plan-review.md), which takes in what `snesai` needs
([transplant-needs.md](transplant-needs.md)). Where this page and
plan-review.md disagree on order, plan-review.md holds.

How sure each statement is:

- **Reproduced:** run on 2026-12-15, at `a483b67`, on a made-up game.
- **Read:** seen in code or docs and not run.
- **Reported:** found earlier in the work and not run again for this note.
- **Decided:** by the author, or delegated by the author and written down.
- **Proposed:** the writer of this note's suggestion. Nobody has agreed.

## Start here

1. **Do not trust a patched game yet.** Seven safety bugs are open (S1 to
   S7). Six of them need no opt-in and give no warning. They were found by
   probing for this note, which was not a full audit: expect more.
2. **Next work: M5a.** One graph of known code and references, which fixes
   S1 to S5, with S6 stopped and S7 fixed alongside it, and the coverage
   gate `snesai` needs built in. Decided by the author on 2026-12-16, who
   left where each bug is fixed to the implementer. M6 is built on the
   same answer to "what refers into this code", and that answer is wrong
   today.
3. **The decisions that blocked M6 and M7 are made.** What is left for the
   author is under "For the author".

| | State |
|---|---|
| M0 front end | done |
| M1 machine-level text | done |
| M2 MIPS I | done, for rebuilding in place. S6 and S7 are open |
| M3 loader, patcher, command | done on the trace. The transport is a long-term goal |
| M4 portable level | done, on the trace |
| M5 65816 | done on a made-up LoROM and the trace. S1 to S5 are open |
| M5a graph and safety bugs | next |
| M5b `site` | decided in design.md, not started |
| M5c images | not started |
| M6 repoint | not started, and needs design first |
| M6b transplant | not started |
| M6c SPC700, `snesai`'s code in the intermediate form | not started |
| M7 translation and sound | not started |

Read, in this order: this page, [plan-review.md](plan-review.md),
[design.md](design.md), [intermediate-language.md](intermediate-language.md),
[data-formats.md](data-formats.md) and [command.md](command.md).

## Rules in force

- **No emulator, for the foreseeable future.** Tests use the traces in
  `tests/glorp/mips_trace.py` and `tests/glorp/w65816_trace.py`, and a test
  on a trace is good enough to call a milestone done. Testing on an
  emulator is a long-term goal (design.md, "Testing without an emulator").
- **No real game data.** Tests, checks and measurements use made-up games.
  The only outside code known to be fine is `snesai`'s loader stub and
  sound drivers (design.md, "The legal line").
- **No asar, nor any outside assembler.** Glorp is to assemble `snesai`'s
  code itself, once it is rewritten in the intermediate form (M6c).
- **Glorp never carries a game's code,** and what records original bytes
  stays on the user's machine. The one exception is
  `gbc.memory.OAM_DMA_STUB`. See "The legal line" in design.md. Docs and
  tests use invented addresses, names and bytes.
- **Game and console facts go in the `claude_game_notes` repo.** Read it
  before tracing. Check for ROM bytes before committing: `snesai` has
  `tools/rom_leak_check.py --rom ROM --paths FOLDER`. It is only sure to
  see runs of 63 bytes or more.
- **Follow the coding standard in `claude_standards`, and never run a
  linter or formatter.** In a worktree under `.claude/worktrees` the
  imports in `CLAUDE.md` do not resolve, so open the standard by hand.
- **Commit locally after each work unit.** Push, merge, history rewriting
  and edits to other repos each need the author's word.
- **The goal that breaks ties is "identify it once":** once code is
  identified, a person should not have to think hard about the machine.
  The author left the low-level design calls to the implementer on that
  basis.

## Where the repo stands

- The branch above was merged into local `main` on 2026-12-15, as a
  fast-forward from `f2f9d7a`, at the author's word. None of it is pushed,
  nor are the 12 commits that `main` already had over `origin/master`.
- GitHub's default is still `master`. The author has to rename it there,
  then run
  `git fetch origin --prune`, `git branch -u origin/main main` and
  `git remote set-head origin -a`.
- The main checkout's old uncommitted drafts (`README.md`,
  `docs/design.md`, `docs/data-formats.md`) were set aside for the merge in
  stash `ffec5c7`, on that machine only. `7c7e9f4` has the same text but
  for three real Spyro values, which is why the stash must not be committed
  or pushed (`git push --mirror` would push it). Do not drop it without
  asking.
- **Before a push:** `a153e09`, `a667cd6` and `de9e4b4` have real Spyro
  addresses and file names as doc examples, removed in `b5cf013`. They are
  not game code. Squashing them out was offered and not answered. They
  are in `main`'s history now, so squashing means rewriting local `main`.

### Running the tests

`pipenv install --dev` first. This project had no environment when this was
written, so that step has not been tried, and the tests were run with
borrowed ones (the same pytest arguments). Then, from the repo root:

```
pipenv run python -B -m pytest -o addopts= -p no:cacheprovider
```

`-o addopts=` is needed because `pyproject.toml` turns `--isort` on, which
the standard forbids. The config is the author's and was left alone. 1,848
tests passed at `a483b67` on Python 3.12, 3.13 and 3.14. 3.11 and 3.15 are
claimed in `pyproject.toml` and have never been tested.

Passing tests did not find any of S1 to S7.

## Safety bugs to fix first

All seven are **reproduced**. The recipes use the made-up games of
`tests/glorp/snes/project_test.py` (`main` at 0x808000 is replaced with
`quiet`, which leaves `stp` at 0x808004) and `tests/glorp/made_up.py`.
"Applies" means exit status 0.

| | Bug | Needs the opt-in | From |
|---|---|---|---|
| S1 | A known jump onto an operand is still dismissed | no | M5 |
| S2 | Setting a value can turn an operand into a jump | no | M5 |
| S3 | What the map says is code can still be only "possible" | yes | M5 |
| S4 | A later map's jump table is not checked | no | M3 |
| S5 | A game's own entry points are not entries | no | M3, M5 |
| S6 | An edited body leaves jump targets behind | no | M2, M3 |
| S7 | A caller's load delay reaches into a new body | no | M2, M3 |

S3 is the only one that `accept_possible_jumps` is needed for. S5 is seen
with or without it.

**Where each is fixed** (the implementer's call, delegated 2026-12-16):
S1 to S5 by the graph of M5a. S7 in M5a too, since "every known way in" is
what the graph gives. S6 is stopped in M5a by refusing, and fixed in M6,
whose old place to new place map lets the table be rewritten instead.

**S1. A known jump onto an operand is still dismissed.** `jumps.KnownCode`
follows each function by itself, so it does not learn what another enters.

- Recipe: put `48 af 4c 04 80 68 0a 60` at `doubled` (0x808200) and
  `4c 02 82` at `bumped` (0x808400). Bumped jumps to 0x808202, which is a
  jump to 0x808004. Replacing main applies, with no opt-in.
- Proposed: follow all known code as one worklist. Dismiss an operand only
  when that has ended and nothing known lands in it.

**S2. Setting a value can turn an operand into a jump.** Functions are
followed in the original bytes, and a value is only checked for jumps that
overlap it.

- Recipe: with the same bytes at `doubled`, set a one byte variable at
  0x808200 to 0xE2. The instructions after it shift, and 0x808202 is now a
  jump into main's middle. Both orders apply, with no opt-in.
- Proposed: follow the current bytes, and follow again and check all that
  is replaced after a write into code.

**S3. What the map says is code can still be only "possible".** An
`inner_entry` is used as a root only inside a mapped function, and a known
jump out of a function is not followed.

- Recipe: put `4c 04 80` at 0x808600 with an `inner_entry` there, or with a
  known `jmp` to it. `accept_possible_jumps: true` accepts it.
- Proposed: the worklist of S1, with every entry the map gives as a root,
  wherever it is.

**S4. A later map's jump table is not checked.**
`Patcher._check_known_entries` does not read tables.

- Recipe: replace main. Then add a one entry `jump_table` at 0x808500 that
  holds 0x808004 and apply another patch to the same output. It applies. If
  the table is in the first map, it is refused as it should be.
- The same happens on MIPS: replace `first`, then say a table at 0x80100050
  that holds 0x80100004, and apply another patch.
- Proposed: check the tables that outlive a function there too, and test it
  on both processors.

**S5. A game's own entry points are not entries.**

- Recipe: point the NMI or reset vector, or a PS-X EXE's initial PC (header
  offset 0x10), into the middle of what is replaced. Each applies.
- **Decided (2026-12-16):** header entries are known entries, by
  definition, and no opt-in covers them (design.md). `Platform` gives
  them. Fixed in M5a, as roots of the graph.

**S6. An edited body leaves jump targets behind.** A replaced function's
own table "goes with it", but a decoded and edited body still jumps through
it. The same is true of an indirect jump with no table.

- Recipe: a function of `jr v0; nop; addiu v0, zero, 1; jr ra; nop`, with a
  table it owns pointing at the `addiu`. Replace it with the same body and
  three instructions inserted before that `addiu`, returning 9. It applies,
  and a trace that enters through the table returns 9 where it returned 1.
- "Rebuilding at the same address is fine" in design.md holds only while no
  offset inside changes.
- Proposed: refuse a body with an indirect jump whose offsets changed,
  until M6 can map old places to new ones and fix the table.

**S7. A caller's load delay reaches into a new body.** The hazard check
looks at the code that was written and at what it falls into, and not at
who calls it.

- Recipe: a caller with `lw a0, 0(a1)` in `jal`'s slot, to a function that
  began with a `nop`. Replace it with one that reads a0 first. It applies,
  and the trace reads the old a0 (5) where the original read the new (7).
  A lowered `return a` does the same, so nobody has to write assembly to
  hit this.
- Proposed: check the last slot of every known way in against the new
  first instruction. For lowered bodies a leading no-op may be simpler.

### What the docs and history overstate until these are fixed

- design.md ("Built, for finding jumps into what is replaced"), command.md,
  data-formats.md and the commit messages of `ac4c1e4` and `0615558` say a
  known jump is always refused, that only true operands are left out, and
  that a later map is not bound by an opt-in. S1 to S4 contradict all
  three.
- The fuzz run behind those claims followed one function at a time and
  changed no values, so it could not see S1 or S2. A new one needs several
  functions that enter each other, and writes.
- A SNES folder built between `b17bdc0` and `ac4c1e4` may have had a real
  jump dismissed. Rebuild it from the originals.

## Dangling from M1 to M5

### M1: the machine level

| Item | Standing |
|---|---|
| Resolve as a pass of its own | read: not built. The check and layout bind names |
| The verifier | proposed in intermediate-language.md and not built as a pass. plan-review.md says which rules are kept elsewhere |
| Python that the text refuses (tabs, `;`, escapes, floats and others) | decided. Not a bug |
| Classes, for the object-oriented face the author wants | open. The first portable subset has none |

### M2: MIPS I, addresses, layout

| Item | Standing |
|---|---|
| S6, S7 | reproduced |
| An address held as numbers (`lui` and `ori` or `addiu`, a pointer in data) | reproduced: one into a replaced middle applies silently. It does not follow a move either. M6 |
| Only 65 instructions are registered, on demand | decided. `rfe` and `bltzal` are two that are missing (reproduced) |
| Binding a bare number to an overlay or bank | read: designed and not built |
| Moving what jumps through a register | read: refused by layout until targets can be given |
| Folding an address-building pair, or noting it | open. Leaning: note |
| The GTE timing rule | reported: cautious, gave six findings in real code that is presumed right |
| The decoder reads straight on past returns | read: data there decodes as code. It rebuilds the same, but is not safe to edit or to take as proof of code |

### M3: maps, patching, the command, live writes

| Item | Standing |
|---|---|
| S4, S5, S6, S7 | reproduced |
| Transport to a running game (BizHawk first, SNI for the SNES) | not built. A long-term goal: no emulator for the foreseeable future. `psx.live` has only met a trace |
| The parking stub | read: cannot install itself, and its stack check sees neither other threads nor code addresses in variables |
| Conditions and guards that look at memory | read: refused when building files. They need the transport |
| `action: copy` | reproduced: accepted and does nothing. Lift and recompile rest on it |
| `equivalent_to` | reproduced: accepted unread, even naming nothing |
| `workspaces`, `machine_specific`, `register` and `timing` annotations | read: accepted and not used |
| `fixed_entry` | read: stored, and nothing moves entries to honour it |
| Expected set, start-up gap report, function finder | read: not built |
| Chaining, growing an image | read: not built |
| A real variable map | reported: the loader has only read made-up ones |
| Least length that may have a shared checksum | open, and was due at M3. Real functions may not be measured now, so decide by argument or on made-up code |
| What a variable's description must say, for Archipelago too | open |
| Putting files back on a disc | decided: the disc tool's job |

### M4: the portable level

| Item | Standing |
|---|---|
| A store at a computed address is not checked against guards | reproduced: it can write over code |
| A skipped patch can leave a caller giving the original the new body's arguments | reported. `args` in the map avoids it |
| Recursion is only seen through one project's portable calls | read |
| No wrapper: a body cannot call what it replaces | read. Needs `copy` and M6 |
| Mixed assembly only runs straight on | read |
| Other byte order, unaligned variables | read: refused by name |
| No liveness, so lowered code is long and slow | read. It matters to M7's timing bet |
| Multiply and divide are named functions | decided. Someone has to supply them |

### M5: the 65816 and the SNES

| Item | Standing |
|---|---|
| S1, S2, S3, S4, S5 | reproduced |
| HiROM, ExHiROM, LoROM past 4 MB | refused. HiROM is reproduced. HiROM is built in M5c, for the transplant's target and for M7 |
| A patched cartridge's checksum | reproduced: left wrong |
| Jump tables of 2 byte entries, as `jmp (table,x)` uses | reproduced: refused. Only 3 byte entries can be said |
| Lowering for code entered in emulation | reproduced: refused. M7's NES reference runs in it |
| Assembly mixed into portable bodies | reproduced: refused |
| More than three words of arguments | reproduced: refused |
| Interrupts | open. A handler must not assume the data bank, and can land between the halves of a 32 bit access |
| Calls are assumed to keep widths, data bank and direct page | read: wrong maps or callees that break this mislead decoding and the jump check |
| `snes.ram` | reproduced: a segment of 16 bytes is one byte object, and `SnesSystemRam()` raises IndexError. Its mirrors are wrong too (plan-review.md). Do not build on it |
| `snes.rom` | read: older code with TODOs, checksum among them. The platform does not use it |
| SPC700 | read: no instruction set. Built in M6c, since asar is not acceptable |
| Ambiguous state at a join: specialise, or ask | open. Today it asks |
| Never run in a SNES game | the trace and the compiler had one writer, so a shared misunderstanding would not show |

## M6: repoint

**Decided:** it is the next thing to design and the main intended feature of
the recompile step. It is decode, rebind references, layout, encode, on
logical addresses, and is not a level of the language. An unresolved
indirect jump is an error unless annotated. `replace` stays strictly in
place. An entry with no flag is fixed.

**Done when** (plan-review.md, 2026-12-16): a function moved in a made-up
game runs the same on the trace as the original, on memory the map knows;
moving it back gives the original bytes; every kind of reference has a test
that planting a miss fails.

Step 1 below is now M5a, and is done before M5b and M5c. M6 also takes a
range copy into another image, data moved with its pointers, and a region
named as another processor's (transplant-needs.md, 9 to 11).

Read first in design.md: "Three levels of injection", "Addresses are
logical, not file offsets", "The one address type", "Jumps whose target is
not in the instruction" and "Occupancy: touched, free, unknown".

### To settle before code (all proposed)

| Question | Suggestion |
|---|---|
| What is moved first? | The body, with a jump left at the old entry (the chaining level). It works with fixed entries, and an unseen reference to the entry still arrives. Move entries themselves after that |
| What is at the old place? | That jump, then the stopping fill. Once an entry itself moves, only the fill, so that a miss is loud |
| Where may it go? | Only free space of the grade the patch takes. Growing images and handing out banks are a separate, later piece |
| How are pointers in data known? | By the map, with a new `pointer` annotation giving width and bank. A scan may report candidates and never rewrites one |
| What of a candidate nobody confirmed? | Refuse, with a per-patch acceptance like `accept_possible_jumps`, counted in the receipt |
| What does a person write? | A patch naming the function, and at most the space. Glorp finds the references. That is "identify it once" |
| Interrupts? | Open in plan-review.md, due at M6: who may clobber what, and re-entry |
| The verifier? | Agree on its eight rules, due at M6. Rules 5 and 7 carry most of the weight here |

### The work, in order (proposed)

1. **One graph of known code and references** (now M5a). It replaces the
   separate walks in `decoder` and `jumps`, starts from every entry of the
   map and the header, works on current bytes, and is what fixes S1 to S5.
   Each reference records its source, target, form, and whether it is
   known. It also answers "every access into this range", for the gate.
2. **Old place to new place, for every instruction of a function.** It
   fixes S6, and is the source-to-target map that M7 needs as well.
3. **`copy`,** as bytes bound to a name on the user's machine, with its
   source ranges. Nothing of it may reach a file that is shared.
4. **Move a body, entry left as a jump.** Rebind what is inside: labels,
   names, jump tables (2 and 3 byte), split halves with their carry, and
   what is relative to a bank. Refuse what cannot be bound, and print the
   address and the partial trace.
5. **Move an entry,** where `fixed_entry: false`. Rewrite every known
   reference by decode and encode. Check that each still reaches: branch
   range, the 256 MB jump region on MIPS, the program bank on the 65816,
   and callers' hazards (S7).
6. **Keep the patcher's promises:** one fold, batch the same as serial, all
   or nothing, places and never bytes in the receipt, and a later map
   checked against earlier moves.
7. **The comparison of traces,** original against moved, on memory whose
   meaning the map knows. Timing drift is reported and explained, and is
   not by itself a failure. A recorded run of real play is the long-term
   goal, once an emulator may run.

### Testing it

- On the traces, with made-up games: a moved function differs only in
  references; moving it back gives the original bytes; made-up games run
  the same on both traces; every kind of reference has a test that planting
  a miss fails. **This is enough to call M6 done** (2026-12-16).
- Not on real files. M2 once moved 547 functions cut at call targets in
  Spyro (467 moved as far as bytes show, 77 refused for register jumps, 3
  for branch range). That was before the ruling on real game data and is
  not repeated. Made-up games need the same mix of register jumps and
  branches near their range.

### Not in M6

Decompiling, symbolic execution, timing padding, translation, and finding
where an unknown function ends.

## M7: translation and sound

**Decided:** 6502 first and then SM83, both to the 65816, machine level to
machine level and never up through portable. A translator is rules for one
pair of processors. Use `snesai`'s sound drivers. Port what generalizes
from `snesai`, when it is needed, and reference the rest. Behaviour stays
the same, quirks included. Carry the game's own logic across and make only
the register boundary new. Timing is an aim and not a guarantee.

**Done when** (plan-review.md, 2026-12-16): made-up 6502 and SM83
programs, translated, run the same on a trace of their own processor and on
the 65816 trace, and each translation rule matches a model of the source
processor from many starting states. Matching snesai's Excitebike and
Frogger needs the real games and an emulator, so it is part of the
long-term goal and no longer the test. The sound steps wait on M6c (no
asar); the translation of logic does not. Two images, a made target and
HiROM come from M5c.

Read first: "Translating between processors" in intermediate-language.md,
and in design.md "The larger project this serves", "Behaviour must stay the
same" and "Hardware the translated code talks to".

### What snesai's versions are

These are in the `snesai` repo, read and not run for this note. They are
now references for how the translation is done, and comparing with them
is the long-term goal.

| | Excitebike (NES) | Frogger (Game Boy Color) |
|---|---|---|
| Method | code copied to its own addresses, hardware sites patched to shims | every instruction translated, with lazy flags |
| Runs as | LoROM, in emulation mode | HiROM, native, 8 bit A |
| Code | `nes_snes`, `nes_sites`, `nes_excitebike`, `asm/nes/` | `gb_snes`, `gb_snes_lib`, `gb_sites`, `gb_snes_ppu`, `gb_snes_sound`, `asm/gb/` |
| Judge | `tools/nes_snes_difftest.py`: each frame's RAM, picture, OAM, counter and speed over a 1,500 frame script | `tools/gb_snes_difftest.py`: aligned by main loop pass, memory, picture and sound writes |
| Allowed difference | random numbers are fed in the test build only. The shipped one differs | three listed exceptions, in section 17.3 of its notes |
| Never covered | other tracks, design mode, game over, hardware | level 3 on, two players, name entry, hardware |
| Notes | `docs/excitebike-patcher.md`, `docs/excitebike-notes.md`, `docs/nes-sound-notes.md` | `docs/frogger-gbc-notes.md`, `docs/gb-sound-notes.md` |

Game facts are in `claude_game_notes`, under `NES/Excitebike` and
`GBx/Frogger`. `snesai` says its Game Boy work is parked, and its slow
translator tests are off unless `SNESAI_SLOW_TESTS=1`.

### What glorp lacks for it

- **Two machines in one project.** A project has one platform and one main
  processor. Translation reads one machine's file and builds another's.
- **Building an image.** Output today is the same files at the same size.
  This needs a new cartridge, with header, vectors, banks and checksum.
- **Back ends to read with.** The 6502 and SM83 have opcode tables and no
  decode, flow or platform. `glorp.contract` mixes what a source needs with
  what a target needs, and a source should not have to lower.
- **Effects of instructions.** The contract has no flags or registers read
  and written and no cycles, so there is no liveness and no timing.
- **Banks as state.** On both machines a store into ROM space switches
  banks, and has to be found or said.
- **HiROM,** for Frogger, and **emulation-mode shims,** for Excitebike.
- **An SPC700 back end.** snesai uses asar, an outside program, which is
  not acceptable. M6c builds it.
- **A judge.** `tests/glorp/w65816_trace.py` is a small test trace.
  snesai's interpreter counts cycles but has native mode only, 8 bit A and
  no decimal mode, so it cannot judge the NES translation.

### To settle before code (all proposed)

Settled 2026-12-16: "matches" is now the trace test above; asar is not
used (M6c); snesai's interpreter may be a test oracle on made-up code,
like the traces, and does not run a real game's recorded baselines.

| Question | Suggestion |
|---|---|
| Where is timing surplus eaten? | open. Leaning: between points that synchronise, such as a frame |
| How is padding emitted, and a checkpoint list verified? | open |
| When is a game feasible? | open. "Can outrun the original" is false for measured double-speed Game Boy Color games, so measure load before translating one |
| Shims: a registry by pair or one-off; per game or parameterised? | open. Start with one game's, and generalize at the second |
| How far does this reach? | open: the line for 32 bit registers on a 16 bit bus. Not needed for these two |

### The work, in order (proposed)

**Shared**

1. Split the contract into reading and writing, and add effects and cycles.
2. Give a project a source and a target machine, and build a new image from
   the user's file at run time.
3. Make translation a pass: rules over a node or a label-free run, each new
   node recording its origin, and a source-to-target map out of layout.

**6502, then Excitebike**

4. Decode and follow 6502 from the vectors and map. Table jumps,
   pushed-address jumps and inline data are known or are errors.
5. The identity rule and site rules, each site going to a shim of its
   length so that nothing moves.
6. Port the picture, pad and boot shims, cut free of the game. The game's
   site table stays data for that game.
7. Bring in the NES driver and transport as M6c rewrote them, cut free of
   snesai's image builder. Read "What went wrong on the way" in its sound
   notes before changing the transport. DMC sample playback is not built
   there.
8. Test on made-up NES programs, on the traces. Comparing with snesai's
   Excitebike is the long-term goal.

**SM83, then Frogger**

9. HiROM, banked addresses, and decode that carries the bank.
10. Liveness, the one register mapping, and rules over runs for the
    inverted carry. Test each rule from many starting states against an
    independent model, as `tests/test_gb_snes.py` does in snesai.
11. Accesses classed exact, region or dynamic, computed jumps through a
    dispatch that stops loudly on a miss, and native block routines bound
    by name.
12. Port the picture layer and pad, and bring in the Game Boy driver as
    M6c rewrote it.
13. Test on made-up Game Boy programs, on the traces, and measure speed
    there with everything on. Comparing by pass with snesai's Frogger is
    the long-term goal.

Code that no recording reached must trap loudly. Neither driver reads
channel status back, both mixers are approximations, and each has been
proved on one game.

### Not in M7

Other machines, general asset conversion, recovering `if` and loops, and
tidying translated routines (which would lose their quirks).

## For the author

| Decision | Recommendation | Blocks |
|---|---|---|
| M6 moves bodies before entries? | yes | M6's design |
| Rename on GitHub, squash, push | rename, decide on the squash, then push | anyone else seeing this work |
| `--isort` in the pytest config | take it out | running the tests plainly |

### Dangling outside this repo

Neither is glorp's to fix without asking.

- `claude_game_notes`, `PSX/0 - Console/bios-and-psyq.md`: its count of
  COP2 instructions looks several times too high by a recount made in M2.
- Saved Spyro `memory.yaml` copies still have the free range from before
  the correction in that repo (`aa62f2b`,
  `PSX/Spyro the Dragon/free-space.md`). Building from one can put code in
  kernel memory.

## Older lines in the docs that mislead

Besides the overstatements under the safety bugs:

- machines.md says the PlayStation has no machine package. It has
  `glorp.psx`.
- data-formats.md says `no_return` is only taken as an entry. The jump
  check also stops following after one.
- intermediate-language.md heads the portable level "built for MIPS I". It
  is built for the 65816 too.
- design.md marks "Addresses are logical" as not built and decoding as flow
  as only proposed. Both are partly built (`glorp.address`, the platforms,
  `glorp.flow`).

## What has been checked on real games

All read only, or in temporary copies, and none in an emulator. The scripts
were scratch and are not in the repo. **These were made before the
2026-12-16 ruling on real game data, and are not to be done again.** They
are kept as what was learned.

| Check | Last result | How to do it again |
|---|---|---|
| Spyro's executable, replace in place | 524 identical, 23 refused | cut functions at `jal` targets, decode each, apply it back, compare |
| The same, portable `pass` | identical to an assembly return in all 524 | apply both, compare |
| All-Stars + World, false entries with no map | 41%, 70% and 83% of spans of 16, 64 and 256 bytes | scan with `direct_targets`, test random spans |
| The same, repeated `jsl` targets at 128 bytes | 530 of 589 have a possible entry | scan, count entries from outside each |
| The same, applying | 10 clear: all applied. 10 obstructed: refused, and applied with the opt-in | apply a small portable body, run only that body on the trace |

The last row does not show that any accepted byte was data.
