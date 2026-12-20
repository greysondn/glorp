---
description: What Glorp source may say.
---

# The language

Glorp is written as Python is written, and means less. What would read differently from Python is refused.

Source has two levels:

- **Portable** statements say what is wanted and are tied to no processor.
- **Machine** statements are one processor's own: instructions, labels and data.

[The tree and the passes](../../internals/tree-and-passes.md) says how the two meet.

## A module

A file is a module.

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

```mermaid
railroad-ebnf
title "Module"

module = [ doc_comment ] ( import | constant | declaration | function | class )* ;
```

Nothing else may be at the top level. A [doc comment](doc-comments.md) goes first.

## Layout

Layout is by indentation, with spaces. A tab outside a comment or a string is an error. A comment runs from `#` to the end of its line. Inside brackets, line breaks and indentation mean nothing.

A `block` is the indented body of a statement or definition, after its colon.

```mermaid
railroad-ebnf
title "Block"

block = newline indent statement+ dedent ;
```

Here `indent` is a line that starts further right than the one before, and `dedent` is the return to an earlier margin. Blocks nest at most 64 deep, counting each `elif`.

## Names, numbers and text

```mermaid
railroad-ebnf
title "Name"

name = ( letter | "_" ) ( letter | digit | "_" )* ;
```

A name is a Python identifier in Unicode's NFKC normal form, and not a reserved word. The reserved words are Python's keywords (`and`, `if`, `None`, `True` and the rest) and `match`, `case`, `do`, `goto`, `label` and `struct`.

```mermaid
railroad-ebnf
title "Number"

number = decimal [ "." digit+ ]
       | "0x" hex_digit+
       | "0b" binary_digit+
       | "0o" octal_digit+ ;
decimal = "0" | nonzero_digit digit* ;
```

An underscore may separate digits. The prefix letter may be a capital. A number with a fraction is for [fixed-point types](types.md#fixed-point).

```mermaid
railroad-ebnf
title "Text"

text = '"' character* '"' ;
```

A `character` is anything but `"`, a backslash or a line break. There are no escapes and no string prefixes, and single quotes are not strings.

## The pages

| Page | Covers |
| --- | --- |
| [Types](types.md) | integers, `Bool`, `Char`, `Str`, fixed point, conversion |
| [Branches and loops](statements.md) | statements, conditions, `goto` |
| [Portable code](portable.md) | expressions, operators, calls, locals |
| [The written form](machine-level.md) | instructions, operands, data |
| [Constants, modules and structs](constants-modules.md) | constants, imports, `@inline`, `@env_if` |
| [Classes](classes.md) and [Everything is a class](everything-is-a-class.md) | classes |
| [Arrays, pointers and text](arrays.md) | arrays, pointers, charsets |
| [Variables and platforms](variables-platforms.md) | where variables live |
| [Doc comments](doc-comments.md) | doc comments |
