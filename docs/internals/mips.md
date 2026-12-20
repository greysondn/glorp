---
description: How an instruction is put together, the hazards and the checks.
---

# MIPS I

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

## What an instruction is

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

## Operation codes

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

## What is always written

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

## Registers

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

## Hazards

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

## Checking an encoder without hardware

**Proposed.** Two checks that need no console:

1. **Round trip.** Encode an operation, decode the bytes, and expect the same
   operation back. The registry holding both directions makes this one test
   per entry.
2. **Compare with an independent assembler** (Keystone is the candidate) on
   hand-written snippets, byte for byte. It is a development check only: the
   package never imports it, it is not a runtime dependency, and the test
   snippets are written by hand, never taken from a game (see "The legal
   line").
