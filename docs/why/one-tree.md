---
description: Why there is one tree with two levels, and no second language.
---

# One language for every machine

The nodes and passes are in [The tree and the passes](../internals/tree-and-passes.md).

## Why is there no lower language under the tree?

One tree that maps cleanly in and out of the text is pleasant to have. It is not claimed to be the best possible design. Binding a name only annotates it, so a call to `init` still prints as `init`. Lowering and translating build a new tree in the same language and leave the input as it was.

## Why does the tree have two levels?

One language has to hold `a + b`, which means the same on every processor, and `asm.lda(...)`, which means one exact instruction on one. It also has to hold lowering, where one node becomes several instructions. That fits only if the language has levels and each pass says which it takes and gives.

## Why is there no `add()`?

The operators are already the names. `+`, `-`, the bitwise operators and the shifts mean the same on every machine, and each is a method of its class. See [Everything is a class](../reference/language/everything-is-a-class.md).

## Why is an instruction node only data?

So that the middle of glorp can hold an `lda` without importing the 65816. If the middle ever imported a machine, that machine's assumptions would leak into everything.

## Why does translation not go through the portable level?

That would need a decompiler, and it would lose the flags and the timing that [behaviour](behaviour.md) depends on. See [Translating between processors](../internals/translation.md).

## Why is there no micro-operation language?

A shared set of tiny operations, as in Ghidra's P-code, would make N sources and M targets cost N+M sets of rules instead of N times M. It would also be the second, lower language. There is one translation target, so N times M is N, and flags, decimal adjust and cycle counts, which matter most here, are where such languages grow large.

## Why is a function raised whole or not at all?

A portable body takes no machine instructions when lowered to the 65816, so a half-raised function could not be built. See [Raising](../internals/raising.md).
