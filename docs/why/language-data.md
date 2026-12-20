---
description: The reasons behind classes, types, arrays and variables.
---

# Why classes, types and data work as they do

## Why is everything a class?

So that there is one model for a type, integers and functions included: to be a type, it has to be a class. See [Everything is a class](../reference/language/everything-is-a-class.md).

## Why is each width its own class?

Because the code is common and the size is not. `UInt` holds what every unsigned integer does, and `UInt8` carries the size for the compiler to read.

## Why are type names capitalised?

So that a type written raw reads as a type, and not as a magic function. See [Types](../reference/language/types.md).

## Why does nothing convert by itself?

So that overloads need no ranking: one candidate fits, or it is an error. See [Overloading](../reference/language/everything-is-a-class.md#overloading).

## Why does a class write only two comparisons?

So that it writes two methods and not six. `is_eq` and `less` are enough to make the rest.

## Why are there no virtual calls?

Glorp is written like Python and does not run like it: run time dynamic behaviour costs too much on these machines. A class that cannot be told is a build error, never a silent jump table. A choice made while running would have to be a separate, visible feature that costs what it costs. See [Which method runs](../reference/language/classes.md#which-method-runs).

## Why are there no generics or templates?

Run time dynamic behaviour, as Python's lists and dictionaries have, costs too much here. What templates and macros are for is already the normal thing: the compiler does as much at build time as it can. Arrays and pointers take a type, and your classes do not.

## Why do a parent's fields come first?

So that a child can stand wherever its parent is wanted. A child cannot delete a parent's field, and the parent's offsets hold in the child. See [Inheritance](../reference/language/classes.md#inheritance).

## Why are fields never moved?

So that structured data can be both built and read. See [Fields and layout](../reference/language/classes.md#fields-and-layout).

## Why does a static member need a mark?

So that there is exactly one way to say what belongs to the class itself. Upper case alone is a convention, and does not say it. See [Static members](../reference/language/classes.md#static-members).

## Why is there no static storage?

Storage belongs in one place, with the other variables.

## Why can a static constant not name a field offset?

`VOLUME_AT = Channel.volume` reads like the field's value, and sugaring a pointer is a trap.

## Why is the first index the outer one?

`UInt8[3][4]` is three of `UInt8[4]`, as in C, which is the order these platforms most likely show. See [Arrays](../reference/language/arrays.md).

## Why is an index not checked while running?

A check costs time and space, and there is no guard you did not write. What can be proven is checked when building, for free.

## Why does a call say ampersand?

A function is compiled once, so its signature has to say which parameters are addresses. A plain parameter stays a value, which keeps the calling convention of what the map describes. The call has to say `&` to match. See [Values and references](../reference/language/arrays.md#values-and-references).

## Why is a charset a class?

A character's code depends on which charset it is in, so the charset belongs to a type, and the type gives the text its meaning. It goes on a type that owns it, not in the map. See [Charsets and text](../reference/language/arrays.md#charsets-and-text).

## Why does a constant need a mark?

Names are convention, and hard checks are opt in. `@constant()` asks for the check. It also settles ROM against RAM: a declaration without it is a variable.

## Why do my variables have no address?

The map is where the original game's facts are kept. A variable you invented is not a fact about the original, so glorp places it. Registers are facts about the machine, so the platform names them once for everyone. The map is surer than the platform, and wins. See [Variables and platforms](../reference/language/variables-platforms.md).

## Why are there two ways to annotate?

A decorator sits above a whole function or class, and cannot name one parameter. `Annotated(type, ...)` marks a part, and `@annotate` marks the whole. The annotations are text because they are only read when building.

## Why is a misspelled vector an error?

In `Main`, a name that is no vector would otherwise be a helper that nothing ever enters. See [Main](../reference/language/variables-platforms.md#main).

## Why must a block pull what it pushes?

The processor's stack also holds where to return to. Whatever is left on it would be taken for the caller's address. See [The stack](../reference/language/variables-platforms.md#the-stack).

## Why are doc comments laid out like Python's?

So that one habit serves both.
