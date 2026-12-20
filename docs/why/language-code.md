---
description: Reasons behind the language's rules.
---

# Why the language reads as it does

The rules themselves are in [the language reference](../reference/language/index.md).

## Why refuse what reads differently from Python?

The text is how a person reads the tree, and the tree has to go into the text and back out unchanged. See [One language for every machine](one-tree.md).

## Why do type names start with a capital?

So that a type used raw reads as a type, as in a typed initializer, and not as a function with unusual powers.

## Why is the type an argument to load and store?

A call with the type in its name would be a second way to do the same task.

## Why mark a constant?

An upper-case name is a convention, and conventions are not checked. `@constant()` asks for the check.

## Why can a constant not be a place?

A place has an address space and a bank. A number has neither, so a place is a name in the map.

## Why is there no recursion?

With no recursion and no re-entry from an interrupt, locals can have fixed slots on a processor whose stack is poor.

## Why is every read and write kept?

Any one of them may be hardware.

## Why are `*` and `/` operators and not named calls?

So that they are real operators, and can be overloaded as the others are.

## Why not use the SNES multiply and divide registers?

They belong to the machine and not the processor, and an interrupt may be using them.

## Why is a compare joined only to the branch right after it?

With nothing between them, nothing can have changed the flag. A signed branch is left alone, as a compare by itself does not decide it.

## Why do `>` and `<=` on a register take two branches?

A compare has the register on its left only, so the two sides cannot be swapped. Loading the other side into a register first would clobber one. A constant can be made one bigger instead.

## Why must a label be at the top of a portable body?

What is surely assigned on a jump into a block is not worked out.

## Why is the addressing mode always written?

Direct page and absolute can name the same byte and differ in length and timing, so neither is guessed from a value.

## Why are ignored instruction fields printed?

Otherwise decoding would lose bits.

## Why is lifting a jump separate from decoding?

Translation wants the instructions as they are.

## Why can a build not override a setting used by env_if?

The condition was worked out when the project was read. An override would leave what was built out of step with what was chosen.
