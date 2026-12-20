---
description: Why glorp exists and why it is pointed the way it is.
---

# What glorp is for

Glorp reads, rewrites and relocates the code and data of classic games, from cartridge systems before the Switch and from the PlayStation. It is the toolchain for bringing older games onto the Super NES, with new content, and for hacking games already on it.

## Why does glorp turn code into Python-like text?

So that once a piece of code is identified, a person does not have to think hard about the machine it runs on. That settles smaller choices too:

- what you paste from a disassembler or emulator is accepted as it is, and glorp converts it;
- the text shows what is meant, a name or a whole address, and never a raw field to work out by hand;
- the machine's rules are glorp's to keep. It asks only when it would otherwise have to guess, and then says what it needs.

How: [The tree and the passes](../internals/tree-and-passes.md).

## Why can glorp call code it does not understand?

Because writing new code and pointing at existing code are two jobs. Naming a game's functions and variables, so that they can be called, copied, replaced or moved, is mostly a linker and a symbol table. Keeping it apart from the compiler keeps the code small.

## Why were MIPS I and the 65816 the first back ends?

PlayStation code needed editing, and MIPS I is the simpler of the two. It proves the basic toolchain: every length is four, there is no mode state and nothing has to grow. The 65816 then tests what MIPS leaves dark.

## Why recompile rather than interpret?

Translated code running natively on the 65816 can outrun the original, where an interpreter cannot. That holds when the source machine is no wider than 16 bits.

## Why is sound harder than graphics?

The Super NES sound system plays samples. Another machine's sound chip has to be imitated by code running on the SPC700, the sound processor.

## Why use snesai's sound drivers?

`snesai` is an earlier project with working translators. Its NES and Game Boy drivers are generated from first principles and hold no game's code or data.
