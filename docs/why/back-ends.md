---
description: Why each processor has its own package, grown as needed.
---

# Back ends

The interface a processor's package fills is in [What a processor says](../internals/processor-contract.md).

## Why is an instruction added only when it is needed?

So that what to implement next is never a mystery. Most patch work touches a small part of an instruction set, each entry is one more thing that can be subtly wrong, and a small set that has been read and checked is worth more than a large one nobody has looked at.

## Why is an unknown instruction a hard error?

A quiet stand-in is a wrong answer that looks like a right one. The error names what was missing, which makes it the to-do list.

## Why does each processor keep its own registry?

So that no processor shares a table with another by accident, and a new one is a copy of an existing package's layout with its own entries. Each registry serves encode and decode from one table, so the two cannot drift apart.

## Why is there no shared base class for processors?

A base written from one example has the wrong shape. What is shared is machinery (the layout fold, flow analysis), and what differs is every answer the machinery asks for. The question for any difference is whether a processor needs different behaviour or only different data. Data is a parameter, not a subclass.
