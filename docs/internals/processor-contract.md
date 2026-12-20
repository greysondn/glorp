---
description: What an instruction set has to tell the rest of glorp.
---

# What a processor says

| Fact | Used by |
|---|---|
| encode, decode, length | layout, encode, decode |
| registers and flags read, written, clobbered | liveness, lowering, tracing |
| flow: next, branch, jump, call, return, unknown | the graph, reachability |
| memory read or written, and through what | hardware sites, repointing |
| change to decoding state | decode, layout |
| change to the stack | finding pushed-address jumps |
| cycles, as a range when they vary | timing contracts |
| hazards: delay slot, load delay, HI/LO, coprocessor (see [Hazards](mips.md#hazards)) | lowering, the verifier |

This is enough for analysis to be written once, without describing what an
instruction computes.

**Built (M7a, step 1):** `glorp.contract` is split. `Reader` is what reading
code needs: decode, flow, the decoding state, `assumed`, and `effects`. A
processor that is only translated from implements that alone.
`InstructionSet` is a `Reader` that is written to as well: lowering,
encoding, fill and parts of addresses, as layout needs all of reading.
`effects` gives the registers and flags read and written, whether memory is
read or written (the stack aside), and the bytes pushed or pulled, `None`
where the state does not say. The 65816's are data
(`glorp.isa.w65816.effects`). The SPC700's are worked out from its opcode
table, each operand saying what it touches and each mnemonic which operands
it reads and writes (`glorp.isa.spc700.effects`), and its cycles are the
manual's, by opcode, with two more for a branch taken
(`glorp.isa.spc700.cycles`). MIPS I says its are not built yet. `cycles` gives the processor's cycles as a range, the fewest and the
most (`None` for no bound, as a block move or `wai`), from the state: on
the 65816 the manual's extras for 16 bit registers, a direct page off a
page's start, an indexed read across a page, a branch taken and native mode
are taken where the state says and are the range where it does not
(`glorp.isa.w65816.cycles`). What a cycle costs in time by the memory it
touches is the platform's, and is not built.
