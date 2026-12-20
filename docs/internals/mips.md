---
description: How a MIPS I instruction is put together, and the hazards.
---

# MIPS I

`glorp.isa.mips_i` encodes, decodes, checks and lowers to MIPS I, the PlayStation's processor.

## What an instruction is

A definition is shared and never changes: a mnemonic, a description and a list of fields. An instruction is one occurrence of a definition, and holds it, so what it is comes from its `mnemonic` and not from its type. Instructions that differ only in data share a class.

The definition lists every field of the word in encoding order, fixed ones included. The call a person writes is the open fields of that same list: `add` takes three registers and never a zero. Assembly order is not encoding order (`add rd, rs, rt` writes `rd` first, and the word puts it third), so each definition also keeps the order it is typed in.

## Fields

Operands differ in behaviour in three ways. A register operand emits a register number. A constant operand emits a value, zero or sign extended. An address operand also needs its own address and the address of what it names.

The field names are `op`, `rs`, `rt`, `rd`, `shamt`, `funct`, `imm`, `target`, `code`, `co` and `cofun`. Each field is a `functools.partial` over an operand class with its role and width bound. An operand emits a value and a width, and the instruction packs them in order, so a field's position is never stored.

| Shape | Fields, from the top | Widths |
|---|---|---|
| R | `op rs rt rd shamt funct` | 6 5 5 5 5 6 |
| I | `op rs rt imm` | 6 5 5 16 |
| J | `op target` | 6 26 |
| trap (`syscall`, `break`) | `op code funct` | 6 20 6 |
| coprocessor command | `op co cofun` | 6 1 25 |

Coprocessor moves are R and coprocessor branches are I. An ignored field is zero unless said. One that is not zero becomes an extra operand named for the field (`rs(3)`), so decoding loses nothing.

`OpCode`, `SpecialCode` and `RegimmCode` are one two-level decode in three tables. `SpecialCode` fills `funct` when `op` is SPECIAL, and `RegimmCode` fills `rt` when `op` is REGIMM. The coprocessor group decodes apart:

1. with `co` set it is a command;
2. otherwise `rs` picks: 0, 2, 4 and 6 are the moves `mfc`, `cfc`, `mtc` and `ctc`, and 8 is a branch.

Registered so far are the moves of the system control coprocessor (`mfc0`, `mtc0`), the moves, loads and stores of the GTE (the PlayStation's geometry coprocessor, coprocessor 2), and its commands, written `asm.cop2(0x0180001)` with all 25 bits. Coprocessor branches and `rfe` are [not registered](../why/back-ends.md#why-is-an-instruction-added-only-when-it-is-needed).

## What is always written

So that nothing has to be remembered:

- `syscall` and `break` show their whole 20 bit code: `asm.syscall(0)`, `asm.break_(0x1C00)`. Some tools show that `break` as `break 7`, its top ten bits, which glorp never does.
- `jalr` shows both registers: `asm.jalr(reg.ra, reg.t9)`.
- A coprocessor register names its set: `reg.cop2_data9`, `reg.cop2_control31`.
- A sign-extended immediate is written signed, a zero-extended one unsigned.
- A word that is no instruction is an error that gives the `inline_data` annotation to cover it.

Glorp has no pseudo-instructions such as `li`, `move` and `la`.

## Registers

A register is an object reached through an index of names, and several names reach one register (`sp` and `29`). The operand and the register are separate things: an operand says what kind of thing is in a field, and a register is a value it holds.

## Hazards

MIPS I does not wait for some results. `glorp.isa.mips_i.hazards` checks, and `glorp.layout` runs the check.

- **Lowered code never breaks a rule.** Lowering puts in the no-op (`sll zero, zero, 0`) itself.
- **Code written by hand is checked and never changed.** A broken rule is an error that says where to put how many no-ops.
- **The game's own code is right as found.** A finding is an error only if the function in your copy does not already have it, counted over the same run of mnemonics and registers. So decoding and rebuilding never fails on a hazard, and an edit is checked for what it added. With no original to compare with, every rule holds.

A replaced function is also checked together with each of the game's own jumps and calls into it, delay slot included.

"Next" means the next instruction *run*.

| Rule | What may not happen | From |
|---|---|---|
| load delay | the instruction after a load, `mfcz` or `cfcz` reads its register. `lwl` and `lwr` may read it as the value they merge into, not as their base | manual |
| HI and LO read | either of the two instructions after `mfhi` writes HI (`mult`, `multu`, `div`, `divu`, `mthi`), and the same for `mflo` and LO | manual |
| half write | after a multiply or divide that was not read, `mthi` and then `mflo`, or `mtlo` and then `mfhi` | manual |
| delay slot | it holds a branch or jump, or a GTE command | manual, psx-spx |
| link register | `jalr` with one register twice, `bltzal` or `bgezal` testing `ra` | manual |
| GTE write | a GTE command, or a read of that register, in the two instructions after `mtc2`, `ctc2` or `lwc2`. Three before reading IR1 to IR3 after writing IRGB | psx-spx, cautiously |
| GTE switched on | a GTE instruction in the two after the write to the status register that enables it | psx-spx, cautiously |

- A branch has two nexts after its slot. A jump has one, and so does a branch that is always taken (`beq` of a register with itself).
- A delay slot that is also jumped to has the instruction below it as a next too.
- Where the next is out of sight (the slot of a return or of a call through a register, data, or unreadable memory), a load or a HI/LO read is taken to collide.
- The value written to the status register is not known, so any write to it counts as switching the GTE on.

Reading HI or LO early is not a hazard, as it only waits, and neither is a GTE read during a command.

The sources are the MIPS IV Instruction Set manual, revision 3.2, which marks what applies to MIPS I, and [psx-spx](https://psx-spx.consoledev.net/cpuspecifications/). "Cautiously" means psx-spx itself is unsure and the longer wait was taken. The rules are tested against a model processor and on traces, not on a console or an emulator.
