---
description: Why data describes code and source files hold it.
---

# Maps and bodies

## Why is a function body not in the data file?

Data describes and locates. Code implements. A "value" in the data that is
instruction bytes is a function body, and belongs in code. See
[Variables and functions](../reference/files/functions.md#variables-and-functions-are-different-kinds).

## Why are processor and calling convention two facts?

They vary independently: one says which processor the code is for, the other
how it passes values. Two functions for the same processor can pass their
arguments differently.

## Why can an argument say where it goes?

A game's functions take things where their authors put them, which need not be
where the processor's usual convention would. `in` records that. Leave it out
and the convention decides.

## Why is an unknown key in a function entry an error?

A misspelt key would otherwise be a fact silently lost.

## Why is the game's own value written `original`?

So that what is shared never holds the game's bytes. The value is read from your
copy when it is needed. Lifted original code stays on your machine for the same
reason: see [The legal line](legal-line.md).
