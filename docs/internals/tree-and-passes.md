---
description: The nodes, where each fact lives and what runs over them.
---

# The tree and the passes

**Decided:** one tree, with a portable and a machine level, that maps cleanly
in and out of the Pythonic text; the machine level's nodes and spelling; and
the first portable subset. **Proposed:** everything else on this page.
**Built:** both levels' nodes, the parser and the printer
(`glorp.lexparse`), the portable level's check (`glorp.portable`), and for
MIPS I and the 65816 decode, lower, layout and encode (`glorp.decoder`,
`glorp.lowering`, `glorp.layout`, `glorp.isa.mips_i`, `glorp.isa.w65816`).
Resolve as a pass of its own and
translate are not built: names are bound by the check and by layout.

## The passes

```
source text  --parse----->  portable and/or machine tree
game bytes   --decode---->  machine tree (source processor)

any tree     --resolve--->  the same tree, names bound
portable     --lower----->  machine tree (target processor)
machine (A)  --translate->  machine tree (processor B)
machine      --layout---->  addresses and lengths, beside the tree
machine      --encode---->  bytes

any tree     --print----->  source text
```

| Pass | May change nodes | Needs to know the machine | Fails when |
|---|---|---|---|
| parse | makes them | no | the text is not in the subset |
| decode | makes them | yes | an opcode or a needed fact is unknown |
| resolve | annotations only | no | never: it marks what is unbound |
| lower | makes a new tree | yes | a name is unbound, a rule of the level is broken, or no lowering exists |
| translate | makes a new tree | both machines | no rule exists for a node |
| layout | no | through the contract | it does not fit |
| encode | no | yes | a value does not fit its field |
| print | no | no | never |

Repointing is not a level. It is decode, rebind references, layout, encode.

## The nodes

Machine level:

| Node | Holds |
|---|---|
| instruction | isa, mnemonic, operands |
| operand | a bare number, register or reference; or a kind (addressing mode or field role), a width if stated, and the values it is made of |
| label | a name local to its function |
| goto | a label of its function: an unconditional jump to it |
| branch | a condition (a flag, or two registers) and a label: a jump to it when the condition holds, one instruction |
| compare and branch | a register, how it compares (`==` `!=` `<` `>=` `>` `<=`, unsigned), an operand and a label: the processor's compare, then the branch on what it set |
| loop | a branch or compare and branch as its test, and a block of machine statements done while it holds |
| data | format and length of the whole run, plus user-written values or a source range |

Both levels:

| Node | Holds |
|---|---|
| module | functions |
| function | namespace, name, arguments, result, isa if machine-specific, body |
| reference | the name as written, an addend, which part (all, low, high, carried high, bank), and a bank it is seen through, if not its own |
| call | a reference and arguments |

Portable level:

| Node | Holds |
|---|---|
| parameter | a name, and a type if written |
| assignment | a target, a value, and a type where it declares a local |
| unary and binary operation | an operator and its values, comparisons among them |
| if | a condition, a body, and what is otherwise (an `elif` is an if in that) |
| while | a condition and a body |
| do while | a while that tests at the bottom: the condition for going round, and a body |
| return | a value, or none |

A constant is a number node and a variable is a reference.

An instruction node is plain data and is defined with the other nodes. What
the instruction *is* (encoding, effects) belongs to the processor's registry
and is looked up by isa, mnemonic and operand kinds. So the middle can hold
an `lda` without importing the 65816. This answers the design's open
question: an operation's *occurrence* is the step 2 node, and its
*definition* is not in the tree.

A reference has a part and an addend because addresses get split: `lui` and
`addiu` on MIPS, a bank and an offset on the 65816, `lda #<table` on the
6502. Without them the split halves cannot follow a move. *Carried high* is
not plain high: `addiu` and the loads sign-extend the low half, so when its
top bit is set the high half must be one more. `ori` takes the plain one.

## Where each fact lives

| Kind | Examples | Lives | Printed |
|---|---|---|---|
| Meaning | isa, mnemonic, mode, operand width | in the node | always, except what the entry gives |
| Binding | which function a name is | annotation | no, the name prints |
| Origin | source address, node it was lowered from | annotation | as a comment |
| Spelling | the base a number was written in | annotation | while it still says the value |
| Analysis | known registers, live flags | annotation, can be thrown away | no |
| Placement | address, branch form chosen | layout's result | no |

The test: **delete every annotation, print, parse, resolve, and the same
bytes come out at the same addresses**, given the same entries and layout
inputs. A fact that breaks this was meaning and belongs in the node.

Nodes compare and hash by identity, so that side tables can have one entry
for each occurrence. Whether two trees say the same is asked with
`meaning()`, which leaves every annotation out.

That settles immediate width on the 65816. The width is meaning, so it is in
the node and in the text. The `m` and `x` state carried through layout
*checks* the written width, and a disagreement is an error. It never
silently picks one.

## How to know it works

In the order they can be reached:

1. Parse, print and parse again gives an equal tree. (Built, and tested in
   `tests/glorp/lexparse`.)
2. For every registered opcode, decode, print, parse and encode gives
   identical bytes, including fields the processor ignores. (Built, for
   MIPS I and the 65816, and tested in `tests/glorp/isa`.)
3. A function decoded and rebuilt at its own address is byte-identical.
   (Built, and tested for MIPS I in `tests/glorp/layout_test.py` and for
   the 65816 in `tests/glorp/snes`.)
4. The same function at another address differs only in its references.
   (Tested for what layout moves: labels and names. Repointing is M6.)
5. A lowered body does what the portable body means: its result, each
   access and call in order, and the registers it has to keep. (Built, for
   MIPS I and the 65816, against a reference that uses none of glorp, on
   traces and not on a console or an emulator: `tests/glorp/portable`.)
6. A translated instruction, run from many starting states, matches a model
   of the source processor (the method `snesai`'s tests already use).
7. A recorded run is compared on known memory, as a diagnostic. Timing is
   an aim, so drift is reported and explained, and is not by itself a
   failure.
