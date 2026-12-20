---
description: Capitalised types and the hints of the data formats.
---

# Types

**Decided (the author, 2026-12-18). Built 2026-12-18, except the
longer names (below).** Every type
name starts with a capital, including the ones that are hints to the
compiler, so that a type used raw reads as a type (a typed initializer) and
not as a magic function. A breaking change, taken at once: the lowercase
spelling stops being a type and says what it is now.

**Proposed spellings** (the author to rule on each):

| Now | Proposed |
|---|---|
| `u8` `s8` `u16` `s16` `u32` `s32` | `UInt8` `Int8` `UInt16` `Int16` `UInt32` `Int32` |
| `u16f8` (fixed point) | `UFixed16F8` |
| `bool` `str` `char` | `Bool` `Str` `Char` |
| `f32` `f64` | `Float32` `Float64` |
| struct names, `pad(n)` (see [Classes](classes.md)) | `Channel`, `Pad(n)` |

**Decided (the author, 2026-12-18).**

- Types and constants colliding in spelling (`UInt8` against `TICK`) is a known
  flaw of the scheme with no elegant fix. Let them collide for now. Longer
  type names (`Uint8`, `Int16`) are wanted eventually: a deferred todo, to be
  done when the types are settled. (Done 2026-12-19, as `UInt8`, [Everything is a class](everything-is-a-class.md).)
- Syntax is only convention; hard checks are opt-in. So a `@constant()`
  decorator is added (like `@inline`): the compiler then checks the
  constant behaviour at compile time (all upper case, a value known at
  compile time, never assigned). Without it nothing is checked.
- A call with a type in its name makes two ways to do one task, so it goes.
  The type becomes an argument, passed raw: `load(UInt16, address)`,
  `store(UInt16, address, value)`, `load(UInt32, address)`.
- Data format hints (`"uint"`, `"ascii"`, YAML `format:`) stay as they are
  for now. When the types are settled they are brought up to match: deferred.

**Built:** the capitalised types, `load(T, ...)` and `store(T, ...)`, and
`Pad(n)`. A lower case spelling is refused with "now written ...". `load` and
`store` keep their type on the call (`ASTFunctionCall.type`), apart from the
arguments. `Float32` and `Float64` are not types in the code (nothing used them).

**`@constant()` built (2026-12-18).** The author's ruling: an upper case name
is only a convention, and `@constant()` is the explicit marker that opts in to
compile time checking that the thing really is a constant. It goes alone on the
line above a top level assignment, is kept on the node (`ASTConstant.marked`)
and printed back, and is not part of `meaning()`. A marked constant is refused
if its name is not all upper case, if its value cannot be worked out, or if it
is assigned to. Since variables are declared in source (2026-12-19), an
unmarked top level declaration is a variable and only a marked one is a
constant. A static in a class is still a constant with no mark.
