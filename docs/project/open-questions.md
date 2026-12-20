---
description: Decisions not yet made.
---

# Open questions

## Translation and timing

| Question | Leaning |
| --- | --- |
| Over what span is timing surplus eaten? | between points that synchronise, such as a frame, so fast functions pay for slow ones |
| How is padding emitted, and a checkpoint list verified? | none yet |
| When is a game feasible? | "can outrun the original" is false for measured double-speed Game Boy Color games, so measure load first |
| Shims: a registry by source and target, or one-offs? Per game, or parameterised quirks? | start with one game's, and generalize at the second |
| Where does the "no wider than 16 bits" line fall for 32 bit registers on a 16 bit bus? | none yet |

## The files and the checks

- What is the shortest range that may have a shared checksum? Glorp refuses a copy under `0x1000` bytes until this is settled.
- Exactly what should the descriptions in the variable map say? Archipelago needs them as much as glorp does.
- Fold an address-building pair of instructions, or only note it? Leaning: note.
- Where decoding state is ambiguous at a join: specialise, or ask for one stated truth? No preference yet; today it asks.
- Which parts of [the tree and the passes](../internals/tree-and-passes.md) marked proposed are agreed? The verifier was, as written (2026-12-16, delegated).

## Optimization

1. **Switches.** One flag per pass, one level (`-O1`, `-O2`), or both?
   The ruling is that "each pass has a switch"; a level is a convenience over
   the same switches.
2. **Where a pass is allowed to be wrong about timing.** Faster code
   changes lag frames in a translated game ([What glorp is for](../why/purpose.md)). Should a pass that
   shortens a function with a timing contract pad it back by default, or
   report and leave it?
3. **Calling convention changes (15).** Is a second, cheaper convention
   for glorp-to-glorp calls wanted at all, given that snesai's hook slots
   and the game's own code call into glorp code with the first?

## Spellings to review

These were made while building and are cheap to change: `Pointer[T]`, `to_pointer(T, a)` and stepping by element size; the charset class (`CHARS` and `CODES` statics, and `Text("A")` as the lookup); the branch condition spellings (`flags.zero`, `not flags.carry`, `reg.a >= imm8(5)`, unsigned only); and the machine level `while`, which tests at the top.
