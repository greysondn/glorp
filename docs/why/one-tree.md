---
description: Why there is one tree with two levels.
---

# One language for every machine

**Decided.** The Pythonic subset in `glorp.lexparse` is the common language
for every machine. The tree it parses into is the intermediate form: there
is no second, lower language beneath it. The tree maps cleanly in and out of
the text.

**Decided.** The one tree has two levels. A **portable** node states an
intent and is tied to no processor. A **machine** node is exactly one
instruction, label or run of data for one processor. Their nodes and passes
are in [The tree and the passes](../internals/tree-and-passes.md).

The tree was chosen because it is pleasant to have, and it is not claimed to
be the best possible design. If a pass cannot be written well on it, that is
a reason to come back to this section, and not to add a second form quietly.

The tree has two faces:

- a *human* face, printed back out as Python, for the times a person has to
  read it. Most of the time nobody will, and when someone does it has to be
  friendly;
- a *machine* face: the same nodes, carrying what a back end needs.

Resolving a name is **annotation, not translation.** A call to `init` begins
as a bare name. Once looked up it also knows which function it means, where it
lives and how to call it, and it still prints as `init`. Nothing is rewritten
into a lower language. Lowering a portable node does not break this: it
builds a new tree, in the same language, at the machine level.

For this to work a reference to a function is a node of its own rather than a
string. Tree nodes are defined in one place; the front end builds them, the
resolver annotates them and the back ends read them.

**Built:** both levels' nodes, with a lexer, parser and printer that
take step 2 text to a tree and back. The text follows Python's layout rules,
and what would read differently from Python is refused (tabs outside
comments and strings, escapes, floats and names not in NFKC among them).
The portable level's first version is checked and lowered to MIPS I.
**Not built:** the resolver as a pass of its own.

## The gap

The design says that there is no second, lower language beneath the tree,
and that nothing is rewritten into one. It also needs all of these:

- `add(a, b)`, which means the same on every processor;
- `asm.lda(...)`, which means one exact instruction on one processor;
- lowering, where one node becomes several instructions;
- translation, where one processor's instructions become another's.

These fit in one language only if that language has levels, and if each pass
says which levels it takes and gives.

## One tree, two levels

**Decided.**

| Level | A node means | Tied to a processor | Comes from |
|---|---|---|---|
| Portable | an intent: call, assign, add, branch if | no | a person |
| Machine | exactly one instruction, label, goto or run of data | yes | decoding, lowering, translating, or a person |

Both levels use the same node base, the same printer and the same Pythonic
text. One function may mix them, and is then machine-specific.

There is no third level for placed code. Addresses are what layout returns,
kept beside the tree.

"Nothing is rewritten" is then exact for resolving, which only annotates.
Lowering and translating build a **new tree in the same language**. The
input tree is left as it was, and each new node records its origin.
