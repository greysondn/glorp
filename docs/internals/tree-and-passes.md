---
description: The nodes, where each fact lives and what runs over them.
---

# The tree and the passes

Glorp has one tree (`glorp.lexparse.ast`). A parser makes it from Pythonic text, a printer writes it back, and everything else reads it or makes a new one. [Why one tree?](../why/one-tree.md)

A node is at one of two levels. A **portable** node states an intent and is tied to no processor. A **machine** node is exactly one instruction, label, jump or run of data for one processor.

## The passes

```mermaid
flowchart LR
    text["source text"] -->|parse| tree["tree"]
    bytes["game bytes"] -->|decode| machine["machine tree"]
    tree -->|print| text
    portable["portable tree"] -->|check, then lower| machine
    machine -->|translate| other["machine tree, processor B"]
    machine -->|layout| placed["addresses and lengths"]
    placed -->|encode| out["bytes"]
```

| Pass | Where | May change nodes | Fails when |
|---|---|---|---|
| parse | `glorp.lexparse` | makes them | the text is outside the subset |
| decode | `glorp.decoder` | makes them | an opcode or a needed fact is unknown |
| check | `glorp.portable` | annotations only | a name is unbound or a rule of the portable level is broken |
| lower | each processor's compiler | makes a new tree | no lowering exists |
| [translate](translation.md) | `glorp.translate` | makes a new tree | no rule takes a place |
| [layout](layout.md) | `glorp.layout` | expands `goto` and branches | it does not fit |
| encode | `glorp.layout` | no | a value does not fit its field |
| print | `glorp.lexparse` | no | never |

There is no separate pass that resolves names. The check and layout bind them as they go. A bound name still prints as the name.

The text follows Python's layout rules, and what would read differently from Python is refused: tabs outside comments and strings, escapes, and names that are not in NFKC form among them.

## The nodes

Machine level:

| Node | Holds |
|---|---|
| instruction | isa, mnemonic, operands |
| operand | a bare number, register or reference, or a kind (addressing mode or field role), a width if stated, and its values |
| label | a name local to its function |
| goto | an unconditional jump to a label |
| branch | a condition and a label: one instruction |
| compare and branch | a register, a comparison (`==` `!=` `<` `>=` `<=` `>`, unsigned), an operand and a label |
| register operation | a register set from an add, subtract, logic or shift |
| loop | a branch or compare and branch as its test, and a block done while it holds |
| data | format and length of a run, with written values or a source range |

Both levels:

| Node | Holds |
|---|---|
| function | namespace, name, arguments, result, isa if machine-specific, body |
| reference | the name as written, an addend, which part (all, low, high, carried high, bank), and a bank it is seen through |
| call | a reference and arguments |

Portable level:

| Node | Holds |
|---|---|
| parameter | a name, and a type if written |
| assignment | a target, a value, and a type where it declares a local |
| unary and binary operation | an operator and its values, comparisons included |
| `if` | a condition, a body and what is otherwise (an `elif` is an `if` in that) |
| `while`, `do while` | a condition and a body |
| `return` | a value, or none |

The tree also holds declarations: imports, constants, variables, classes and their fields. Those are described with [the language](../reference/language/index.md).

A constant is a number node and a variable is a reference. An instruction node is plain data. What the instruction *is* (its encoding and effects) belongs to the processor's [registry](processor-contract.md#one-registry-for-each-processor) and is looked up by isa, mnemonic and operand kinds.

A reference has a part and an addend because addresses get split: `lui` and `addiu` on MIPS, a bank and an offset on the 65816, `lda #<table` on the 6502. *Carried high* is not plain high. `addiu` and the MIPS loads sign-extend the low half, so when its top bit is set the high half has to be one more. `ori` takes the plain one.

These two functions print back exactly as written:

```python
def count_up():
    asm.lui(reg.t0, carried_high(game.counter))
    asm.lw(reg.t1, offset(low(game.counter), reg.t0))
    asm.sll(reg.zero, reg.zero, 0)
    asm.addiu(reg.t1, reg.t1, 1)
    asm.jr(reg.ra)
    asm.sw(reg.t1, offset(low(game.counter), reg.t0))
```

```python
def wait_for_pad():
    asm.sep(imm8(0x20))
    label wait
    asm.lda(absolute(hardware.hvbjoy))
    asm.and_(imm8(0x01))
    asm.bne(relative(wait))
    asm.rts()
```

## Where each fact lives

| Kind | Examples | Lives | Printed |
|---|---|---|---|
| Meaning | isa, mnemonic, mode, operand width | in the node | always, except what a map entry gives |
| Binding | which function a name is | annotation | no, the name prints |
| Origin | source address, node it was lowered from | annotation | as a comment |
| Spelling | the base a number was written in | annotation | while it still says the value |
| Analysis | known registers, live flags | annotation, disposable | no |
| Placement | address, branch form chosen | layout's result | no |

The test of the split: delete every annotation, print, parse and lay out again, and the same bytes come out at the same addresses, given the same map and layout inputs. A fact that breaks this is meaning and belongs in the node.

Nodes compare and hash by identity, so that a side table can have one entry for each occurrence. `meaning()` asks whether two trees say the same, and leaves every annotation out.

On the 65816 the width of an immediate is meaning, so it is in the node and in the text. The `m` and `x` state carried through layout checks the written width. A disagreement is an error.

## How it is tested

No emulator or console is involved. Traces in `tests/glorp` (`mips_trace.py`, `w65816_trace.py`) run code on made-up games, and the tests compare the trace of the changed code with that of the original or of an independent model. The other checks are:

1. parse, print and parse again gives an equal tree;
2. for every registered opcode of MIPS I and the 65816, decode, print, parse and encode gives identical bytes, ignored fields included;
3. a function decoded and rebuilt at its own address is byte-identical;
4. a lowered body does what the portable body means: its result, each access and call in order, and the registers it has to keep;
5. a translated instruction, run from many starting states, matches a model of the source processor.

What a test on a trace shows is that the code does what the trace says a processor does.
