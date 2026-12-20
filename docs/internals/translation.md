---
description: Machine code of one processor made into another's.
---

# Translating between processors

`glorp.translate` makes machine-level code of one processor into machine-level code of another, or of the same one. It does not go through the portable level. [Why not?](../why/one-tree.md#why-does-translation-not-go-through-the-portable-level)

## A translator

A `Translator` is a source `Reader`, a target `InstructionSet` and a list of rules tried in order. At each place a rule is offered the instructions from there to the next label or data, with facts about each:

- the source processor's state there;
- its effects, and what may be read after it before being written (a return or a jump out keeps everything, and a call reads everything);
- its cycles.

The rule answers how many instructions it takes and what target nodes they become, or passes. A place no rule takes is an error that says where it is. Labels and data are copied. Because a rule sees a run and not one instruction, it can fuse an inverted carry into the branch that reads it, and a label stops the run.

Each node a rule makes keeps the source address of the run it came from, so `address_map` can read a source-to-target map off layout. Each run reports the cycles of what it took and of what it made.

## Stock rules

- `identity` keeps an instruction as it is. It may name a target processor that runs the source's instructions unchanged, as the 65816 runs the 6502's in emulation mode.
- `site` turns an instruction that names a hardware place outright into a call to a shim, written as the target writes calls. An access through a pointer or a register is not seen.

A translator can be told to keep lengths. It then refuses a run that is not as long as its source, so nothing moves.

## What uses it

The NES path runs the program's own 6502 code on the 65816 and replaces the hardware sites (`glorp.nes.shims`). The Game Boy path translates every SM83 instruction (`glorp.gbc.to_snes`), with a register mapping, computed jumps sent through a dispatch table that stops on a miss, and memory accesses classed by address. The details of both are with [the other machine's images](../reference/files/projects.md#images), and the NES runtime has [its own page](../reference/machines/nes-on-snes.md).
