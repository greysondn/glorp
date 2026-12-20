---
description: Functions, parameters, results and decorators.
---

# Functions and decorators

```mermaid
railroad-ebnf
title "Function"

function = { decorator } "def" name "(" [ parameter { "," parameter } [ "," ] ] ")" [ "->" result ] ":" block ;
parameter = name [ ":" ( [ "&" ] type | annotated_type ) ] ;
result = type | annotated_type ;
```

The body is a [block](statements.md), and may start with a [doc comment](doc-comments.md). `type` and `annotated_type` are under [Types](everything-is-a-class.md#types).

```glorp
def clamp(value:UInt8, top:UInt8) -> UInt8:
    """
    Keep a value at or under a limit.
    """
    if (value > top):
        return top

    return value
```

A parameter is a copy unless its type starts with `&`, which makes it a [reference](arrays.md#values-and-references). Functions can be [overloaded](everything-is-a-class.md#overloading). There is no recursion.

A function inside a [class](classes.md#methods) is a method, or with `@static` a static function.

## Decorators

```mermaid
railroad-ebnf
title "Decorator"

decorator = "@" ( function_decorator | member_decorator | declaration_decorator ) ;
function_decorator = "inline" | "free_registers" | "env_if" "(" expression ")" | "annotate" "(" text { "," text } ")" ;
member_decorator = "static" | "reserved" | "pack_into" "(" name [ "," expression ] ")" ;
declaration_decorator = "constant" "(" ")" | "size" "(" expression ")" ;
```

Each decorator is on a line of its own, above what it decorates. The same one twice is an error.

| Decorator | Goes on | Does |
| --- | --- | --- |
| `@inline` | a function, a method | lays the body out where it is called. A function that gives a value is refused |
| `@free_registers` | a function | it does not keep A, X and Y for its caller: it takes arguments in them and leaves its result in them |
| `@env_if(condition)` | a function | keeps it only when the condition on the settings holds, as `env.debug` |
| `@annotate(...)` | a function, a method, a class | records [annotations](variables-platforms.md#annotations) |
| `@static` | a method, a constant in a class | [belongs to the class](classes.md#static-members) |
| `@pack_into`, `@reserved` | a field | [controls a pad](classes.md#inheritance) |
| `@size(bytes)` | a class | checks its size |
| `@constant()` | an assignment, alone | makes it a [constant](constants-modules.md) |
