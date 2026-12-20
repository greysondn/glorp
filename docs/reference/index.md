---
description: The command, the language, the files and the code.
---

# Reference

## Using glorp

- [The command](command.md)
- [Limits and known bugs](limits.md)
- [Building from Python](python.md)
- [Machines](machines/index.md), and [the NES runtime](machines/nes-on-snes.md)

## The language

- [Overview](language/index.md)
- [Types](language/types.md)
- [Branches and loops](language/statements.md)
- [Functions and decorators](language/functions.md)
- [Classes](language/classes.md), and [everything is a class](language/everything-is-a-class.md)
- [Arrays, pointers and text](language/arrays.md)
- [Constants and modules](language/constants-modules.md)
- [Variables and platforms](language/variables-platforms.md)
- [Portable code](language/portable.md)
- [The written form](language/machine-level.md)
- [Doc comments](language/doc-comments.md)

## The files

- [Header and overview](files/index.md)
- [Projects and images](files/projects.md)
- [Variables and guards](files/variables.md)
- [Functions and actions](files/functions.md)
- [Annotations](files/annotations.md)
- [Patches](files/patches.md)

## Inside glorp

- [The tree and the passes](../internals/tree-and-passes.md)
- [What a processor says](../internals/processor-contract.md)
- [Decoding and layout](../internals/layout.md)
- [Lowering](../internals/lowering.md), [raising](../internals/raising.md) and [translating](../internals/translation.md)
- [MIPS I](../internals/mips.md)
- [Writing to a running game](../internals/live-writes.md)
- [API](../api/glorp.md): every module, class and function, generated from the code.
