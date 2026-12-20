---
description: What a processor's package tells the rest of glorp.
---

# What a processor says

The middle of glorp knows a processor only through `glorp.contract`. A package satisfies the protocols there without inheriting from anything. [Why no base class?](../why/back-ends.md#why-is-there-no-shared-base-class-for-processors)

## Reading and writing

`Reader` is what reading code needs. A processor that is only translated from implements this and nothing more. `InstructionSet` is a `Reader` that is also written to: lowering, encoding, filling and taking parts of addresses.

| Processor | Package | Is |
|---|---|---|
| MIPS I | `glorp.isa.mips_i` | `InstructionSet` |
| 65816 | `glorp.isa.w65816` | `InstructionSet` |
| SPC700 | `glorp.isa.spc700` | `InstructionSet`, with no portable lowering |
| 6502 | `glorp.isa.mos6502` | `Reader` |
| SM83 (Game Boy) | `glorp.isa.sm83` | `Reader` |

What a processor is asked for:

| Fact | Used by |
|---|---|
| decode, length, encode | decoding, layout |
| flow: next, branch, jump, call, return, indirect | the graph of known code |
| the decoding state, how it starts, changes and joins | decoding, layout |
| registers and flags read and written, memory, stack | liveness, translation |
| cycles, as a range when they vary | translation reports |
| broken rules in a run of code, such as [hazards](mips.md#hazards) | layout |

It also states plain facts about itself: its name, byte order, alignment and longest instruction. Machine facts (address mirrors, header entry points, where files load) come from a `Platform`, and writing to a running machine goes through a `Transport` ([Writing to a running game](live-writes.md)).

### Effects and cycles

`effects` gives the registers and flags an instruction reads and writes, whether it reads or writes memory other than the stack, and the bytes it pushes or pulls (`None` where the state does not say). `cycles` gives the fewest and the most, with `None` for no bound, as for a block move or `wai`.

- The 65816's are data (`glorp.isa.w65816.effects`). The manual's extra cycles are counted where the state says they apply and widen the range where it does not (`glorp.isa.w65816.cycles`).
- The SPC700's are worked out from its opcode table, with two more cycles for a branch taken.
- MIPS I gives neither, and raises `NotImplementedError`.

Cycles are the processor's own. What a cycle costs in time depends on the memory it touches, which glorp does not model.

## One registry for each processor

Each processor's package owns its registry of instructions, and nothing outside the package looks inside it. A definition is data. The package adds it explicitly, and nothing registers itself by being defined or imported. Adding one twice is an error.

A definition serves both directions, encode and decode. Asking for one that is not registered is an error that names the mnemonic, or the opcode and the address it was found at. There is no "unknown" instruction and no placeholder. [Why?](../why/back-ends.md#why-is-an-unknown-instruction-a-hard-error)

So decoding a stretch of data as if it were code stops at the first pattern nothing matches, or decodes it to something plausible. The map's `inline_data` [annotation](../reference/files/annotations.md) says which bytes are data.

An instruction that differs from another only in data (`add` and `sub` differ in `funct`) shares its class. One that behaves differently is a subclass, registered the same way. A context object carries what an instruction needs to know about the processor and does not leave its package.

Three kinds of thing look alike and are kept apart: the functions a map names, the instruction definitions each processor adds, and the machines themselves.

## Shared and not shared

The layout fold, the flow engine that follows and joins state, liveness and the translator are written once. Field layouts, lengths, the register set, decoding state and what each instruction touches belong to the processor. MIPS I's decoding state is empty.
