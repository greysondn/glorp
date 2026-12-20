---
description: Code tied to no processor.
---

# Portable code

Portable code is tied to no processor. It builds for MIPS I and the 65816.

```glorp
def add_gems(amount:UInt8) -> UInt32:
    total:UInt32 = gems + UInt32(amount)

    if (total > 9999):
        total = 9999

    gems = total
    return total
```

Here `gems` is a variable of the map. The statements are on [Branches and loops](statements.md), and the types on [Types](types.md).

## Expressions

```mermaid
railroad-ebnf
title "Expression"

expression = unary ( binary_operator unary )* ;
unary = ( "-" | "~" | "not" )* primary | ( "&" | "*" ) primary ;
primary = number | "True" | "False" | call
        | dotted_name ( "[" expression "]" ( "." name )* )*
        | "(" expression ")" | value_list ;
```

```mermaid
railroad-ebnf
title "Call"

call = dotted_name "(" [ argument ( "," argument )* [ "," ] ] ")" ;
argument = expression | text | type ;
```

A `type` is an argument only of the calls that take one first, such as `load` and `store`. `&` and `*` are for [references and pointers](arrays.md). Text may be the whole of an argument or of a returned or assigned value, or the right side of a comparison.

Operators bind as in Python. From loosest to tightest:

| Operators | Note |
| --- | --- |
| `or` | conditions only |
| `and` | conditions only |
| `not` | conditions only |
| `==` `!=` `<` `<=` `>` `>=` | conditions only, no chains |
| `\|` | |
| `^` | |
| `&` | |
| `<<` `>>` | |
| `+` `-` | |
| `*` `/` `%` | |
| `-` `~` before a value | |

There is no `**` and no `//`. An expression may be 64 operations deep or in a row.

### Arithmetic

Both sides of an operator have one integer type, and so does the result. A sum or product keeps what fits the type.

- `/` rounds toward zero. `Int8` -128 divided by -1 wraps.
- `%` is what `/` leaves over, so it has the dividend's sign: `-7 % 2` is -1.
- A divisor written as 0 is refused. A divisor that turns out to be 0 is not checked, and the result is not to be relied on.
- On a class, `*` and `/` call its `mult` and `div`.

On the 65816, which has no multiply or divide instruction, `*`, `/` and `%` are a loop written where they stand, with a turn for each bit. It is long and slow. [Why not the SNES's multiplier?](../../why/language-code.md#why-not-use-the-snes-multiply-and-divide-registers)

### Shifts

A shift's count is unsigned. A written count is less than the width. A computed count of the width or more gives what shifting one bit at a time would: 0, or all sign bits.

## Locals

A local states its type where it is first given a value, as `count:UInt16 = 0`, and always starts with one. It is a local for the whole body, and hides a map variable of the same name. It has to have a value on every way to each use.

A local array written as a bare list takes its type from the first use that says it. A local may also be [a class](classes.md), a copy of its own:

```glorp
class Pair:
    low:UInt8
    high:UInt8

def made(low:UInt8) -> Pair:
    pair:Pair = Pair()
    pair.low = low
    return pair

def use():
    first:Pair = made(5)
    second:Pair = first
```

- A class local takes `Name()`, another of its class by name, or what a function gives back.
- A class parameter is a copy. A call that gives a class back stands only as a local's whole value. `self` is passed by reference.
- A class local is stack space in whole words. On MIPS I a field that is not aligned for its width cannot be reached.
- A class that holds an array of classes cannot be copied, and a class is not held by value in a field or a local array.
- The code for this is long on the 65816.

## Functions

- A parameter or result type is written in the text, in the map's entry for the function (`args`, `returns`), or both, which then agree. Where the entry says nothing and one body in the project replaces the function, the body speaks for it.
- A function whose arguments nobody states can be called with none. One whose result nobody states is no value.
- A function with a result cannot end without a `return`.
- There is no recursion. It is found through the portable calls of one project, not through assembly, other projects or interrupts. A body that calls the function it replaces counts, as the original is gone. [Why no recursion?](../../why/language-code.md#why-is-there-no-recursion)
- `pass` alone is a function that does nothing and returns.

## Memory

- Every read or write that is written is one access, left to right, never folded, dropped or reordered. [Why?](../../why/language-code.md#why-is-every-read-and-write-kept)
- `address_of(name)` gives an address, in the processor's pointer type (`UInt32` on MIPS I).
- `load` and `store` reach [a computed address](types.md#load-and-store).
- Writing a variable whose guard says never is an error. A guard that looks at memory is refused.

The words of the level (the types, `address_of`, `load`, `store` and the rest) cannot also be names in the map that a body sees. Give the map's name a `symbol`.

## Assembly among portable statements

On MIPS I, instructions may be mixed in if they run straight on: no labels, data, branches, jumps or `sp`, and a call has its delay slot written after it. A register they name never holds a local or a temporary. Between statements, the code glorp writes may use `at`, `v0` and the argument registers. An instruction cannot name a local.

On the 65816, mixing is refused. Put the instructions in a function that is all `asm`, and call it.

## Not supported

Floating point, a heap, closures, variables in the other byte order, variables not aligned for their width (on MIPS I), and calling conventions other than o32, `jsr` and `jsl`.
