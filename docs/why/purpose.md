---
description: The aim, the plan that led to it and what is left out on purpose.
---

# What glorp is for

This page records what glorp is for and the decisions made about how it
will work, including the parts that are not built yet. It is the place to
look before adding a feature, so that the feature goes where the design
wants it.

Sections are marked **built**, **decided** (agreed, not written; "as
direction" when only the shape is agreed), **proposed** (written down, not
agreed) or **open** (still to be settled). The known holes and the order of
work are in [Status](../project/status.md).
Facts about particular games and consoles are not here: they live in the
`claude_game_notes` repo, and the machines
glorp already knows are on [Machines](../reference/machines/index.md). The file layouts are
on [Data files](../reference/files/index.md).

Glorp reads, rewrites and relocates the code and data of classic games. It
was started for cartridge systems before the Switch.

## Identify it once

**Decided.** Once code is identified, a person should not have to think hard
about the machine it runs on. That is the point of going to and from the
Pythonic text, and it settles design choices that are otherwise even:

- what a person pastes from a disassembler or an emulator is accepted as it
  is, and glorp does the converting;
- the text shows what is meant (a name, a whole address), and never a raw
  field that has to be worked out by hand;
- the machine's rules are glorp's to keep. It asks only when it would
  otherwise have to guess, and then says what it needs.

## How the plan got here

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
