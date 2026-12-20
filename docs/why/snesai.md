---
description: What glorp was built to serve.
---

# The larger project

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

## What comes from snesai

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
