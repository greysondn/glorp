---
description: Machine code of one processor made into another's.
---

# Translating between processors

Translation goes from machine level to machine level. It does **not** go up
through portable: that needs decompiling, which is left out, and it loses the
flags and timing that the consistency principle protects.

A translator is a set of rules for one (source, target) pair. A rule gets a
node, or a run of nodes with no label inside, plus the analysis facts, and
gives target nodes.

**Built (M7a, step 3), as `glorp.translate`.** A `Translator` is a source
`Reader`, a target `InstructionSet` and rules tried in order. At each place
a rule is given the instructions from there to the next label or data, and
the facts about each: the source state reaching it, its effects, what may
be read after it before it is written (liveness, from effects; a return or
a jump out keeps everything, a call reads everything), and its cycles. It
answers how many it takes and what they become, or leaves the place to the
next rule; a place no rule takes is an error that says where it is.
Labels and data are copied. The decoder notes each statement's address
(`source_address`), each node a rule makes keeps the address of the run it
came from, and `address_map` reads the source-to-target map off layout.
Each run reports the cycles of what it took and of what it made, in the
target's own state. `identity` is the rule that keeps an instruction as it
is. The tests translate made-up 65816 code to the 65816 and SPC700 code to
the SPC700, with a rule that joins a load of zero and its store where
nothing reads what the load set (`tests/glorp/translate_test.py`).

**Built (M7b, step 5).** `identity` may name a target processor that runs
the source's instructions as they are: the 6502's become the 65816's, as
emulation mode runs them. `site` makes a rule from a machine's hardware
places: an instruction that names one outright becomes a call, given as
the target writes it, to the shim a function chooses by the instruction
and the place. A translator told to keep lengths refuses a run that is
not as long as what it was made from, so that nothing moves, and each run
says both lengths. The test translates a made-up NES program to where a
HiROM image shows it in bank 0x01, each site `jsr shim`, every other byte
the program's own (`tests/glorp/nes/translate_test.py`). An access to
hardware through a pointer or a register is not seen by a site rule.

`snesai` has built this by hand for the Game Boy, and it shows what the
language has to carry:

| What that translator needed | What it asks of this language |
|---|---|
| compute only the flags something reads | effects on every instruction, liveness |
| carry is inverted on the 65816, fused into the next branch | rules over runs, labels as barriers |
| registers mapped to A and direct page | one stated register mapping per pair |
| each memory access classed exact, region or dynamic | access facts, hardware sites as annotations |
| computed jumps through a source-to-target table | layout gives out a source-to-target address map |
| a push of a code address later taken by a return | references to code as values, stack effects |
| block copy and fill replaced whole | a reference can bind to a native body |
| data left at its source addresses | every address says which space it is in |

Its NES translator is the other extreme: 6502 code is copied as it is and
only hardware sites are patched. Here that is the identity rule plus a few
site rules, so it needs no separate mechanism.

## The alternative not taken

A semantic micro-operation language (as in Ghidra's P-code) would make N
sources and M targets cost N+M instead of N times M. It is not proposed:

- it is the second, lower language the design rules out;
- there is one planned translation target (the 65816), so N times M is N;
- flags, decimal adjust and cycle counts are where such languages grow
  large, and are what matters most here.

Look again if a second translation target becomes real.
