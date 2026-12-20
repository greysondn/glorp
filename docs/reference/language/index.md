---
description: What Glorp source may say.
---

# The language

Glorp is written as Python is, and means less: what would read differently from Python is refused. Layout is by indentation, with spaces. A tab outside a comment or a string is an error.

The one tree it reads into has a **portable** level, tied to no processor, and a **machine** level, one instruction at a time. This page is the short form. [The tree and the passes](../../internals/tree-and-passes.md) says how the two levels meet, and the pages beside this one have the full rules of each part.

## A module

A file is a module. At the top level go a doc comment (first), imports, variables, constants, functions and classes.

```glorp
"""
Keep score.
"""
from main import score

@constant()
LIMIT:UInt16 = 9999

bonus:UInt8 = 5

def add_points(points:UInt16):
    total:UInt16 = score + points

    if (total > LIMIT):
        total = LIMIT

    score = total
```

`import a.b`, `from a.b import c`, `as` and relative imports work as in Python. `import *` does not. A constant's name is in upper case.

## Types

| Type | Is |
| --- | --- |
| `UInt8`, `Int8`, `UInt16`, `Int16`, `UInt32`, `Int32` | integers, which wrap |
| `Bool` | `True` or `False`, one byte |
| `Char` | one character |
| `Str` | text, for constants |
| `UFixed16F8` and its like | fixed point: unsigned, 16 bits, 8 of them fraction. Without the `U`, signed |
| `T[n]`, `T[n][m]`, `T[]` | arrays. `[]` takes its length from the value |
| `Pointer[T]` | a pointer |
| `Pad(n)` | bytes that hold nothing, in a class |

There is no implicit widening and no mixing of signed and unsigned. Convert by calling the type: `UInt16(x)`.

## Operators and conditions

`+ - * / % & | ^ << >> ~` and `== != < <= > >=`, bound as Python binds them. `/` rounds toward zero, and `%` takes the dividend's sign.

`and`, `or` and `not` join conditions only. A condition is written in parentheses, each side of an `and` or `or` in its own.

There is no `+=` or its like, no `**` and no `//`.

## Statements

```glorp
def steer(a:UInt8) -> UInt8:
    n:UInt8 = 0

    for (i:UInt8 = 0; (i < 4); i = i + 1):
        n = n + a

    while (n > 10):
        n = n - 10

    do while (n < 3):
        n = n + 1

    match (n):
        case 3, 4:
            return 1
        case _:
            return n
```

Also `if`, `elif`, `else`, `pass`, and `label name` with `goto name`. There is no `break` or `continue`, by design. There is no recursion.

## Classes

```glorp
class Sprite:
    """
    Something on screen.
    """

    x:UInt8
    """
    Its column.
    """

    y:UInt8 = 0

    @static
    def limit() -> UInt8:
        return 240
```

Fields go in the order written. A child class starts after its parent, and `@pack_into(pad)` puts a field in one of the parent's pads instead.

## Doc comments

Three double quotes, in Google style. One goes first in a module, a class or a function, or right after a field. Nowhere else.

## Decorators

| Decorator | On | Means |
| --- | --- | --- |
| `@constant()` | a declaration | it is a constant |
| `@inline` | a function | laid out where it is called |
| `@env_if(condition)` | a function | kept only when the setting holds |
| `@free_registers` | a function | it need not keep its caller's registers |
| `@static` | in a class | belongs to the class |
| `@pack_into`, `@reserved` | a field | how a pad is used |
| `@size(bytes)` | a class | the size it must come to |
| `@annotate(...)` | several | records words about it |

## The machine level

An instruction is `asm.` and its mnemonic, with operands that say their addressing: `asm.lda(absolute(score))`, `asm.rtl()`. Registers are `reg.a` and flags are `flags.zero`, in conditions such as `if flags.zero:` with `goto done` indented under it. `data(format, length, values...)` is bytes.
