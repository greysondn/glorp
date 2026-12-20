---
description: The model behind types, operators and overloading.
---

# Everything is a class

Every type is a class, the integers included. A primitive class is one whose size and methods the compiler supplies. An operator is a call of a method, chosen when building.

## Types

```mermaid
railroad-ebnf
title "Type"

type = named_type { "[" [ number ] "]" } ;
named_type = "Pointer" "[" named_type "]" | name { "." name } ;
annotated_type = "Annotated" "(" type "," text { "," text } ")" ;
```

`type` is a name, then any [array](arrays.md) lengths. A name from another module has the module in front. A class field's length may be an expression of constants; elsewhere it is a number. A parameter's type may also start with `&`. For `Annotated`, see [Annotations](variables-platforms.md#annotations). The spellings are listed in [Types](types.md).

## Primitive classes

| Class | Children | Is |
| --- | --- | --- |
| `UInt` | `UInt8`, `UInt16`, `UInt32` | unsigned integers |
| `Int` | `Int8`, `Int16`, `Int32` | signed integers |
| `Bool` | | true or false |
| `Char` | | one character |
| `Float` | `Float32`, `Float64` | floating point |
| `UFixed`, `Fixed` | `UFixed16F8` and its like | fixed point, children of `UInt` and `Int` |

`Str`, `Pointer`, `Array` and `Function` are primitives too. `Float32` and `Float64` are not yet types a variable can have.

`UInt` and `Int` have no size of their own. [Why is a width a child class?](../../why/language-data.md#why-is-each-width-its-own-class)

`Bool`, `Char` and fixed point are held as integers of their width. A build does not refuse arithmetic on a `Bool` or a `Char`, though neither class has the methods for it.

## Operator methods

A class of your own defines an operator by defining its method.

| Written | Method |
| --- | --- |
| `a + b` | `add(self, other)` |
| `a - b` | `sub(self, other)` |
| `a * b` | `mult(self, other)` |
| `a / b` | `div(self, other)` |
| `a % b` | `mod(self, other)` |
| `-a` | `neg(self)` |
| `~a` | `invert(self)` |
| `a & b` | `bit_and(self, other)` |
| `a \| b` | `bit_or(self, other)` |
| `a ^ b` | `bit_xor(self, other)` |
| `a << b` | `bit_lshift(self, other)` |
| `a >> b` | `bit_rshift(self, other)` |
| `a == b` | `is_eq(self, other)` |
| `a < b` | `less(self, other)` |

`is_eq` and `less` give a `Bool`, and the other comparisons are made of them. [Why only two?](../../why/language-data.md#why-does-a-class-write-only-two-comparisons)

| Written | Is |
| --- | --- |
| `a != b` | not `is_eq` |
| `a >= b` | not `less` |
| `a > b` | neither `less` nor `is_eq` |
| `a <= b` | `less` or `is_eq` |

`>` and `<=` write `b` twice, so give them a `b` with no effect of its own. A comparison is a condition and not a value, so a method that compares returns `True` or `False` from an `if`.

```glorp
class Money:
    amount:UInt8

    def add(self, other:UInt8) -> UInt8:
        return self.amount + other

    def less(self, other:UInt8) -> Bool:
        if (self.amount < other):
            return True

        return False

bank:Money

def spend() -> UInt8:
    total:UInt8 = bank + 3

    if (bank < 10):
        total = 0

    return total
```

The left operand's class is the one asked. It has to be a name or an array element that is known to be an instance. A field or an expression as the left operand is not looked at.

## Overloading

A function or a method may be written more than once with different parameter types, or a different number of them. The compiler picks one when building. [Why does nothing convert?](../../why/language-data.md#why-does-nothing-convert-by-itself)

```glorp
def show(value:UInt8) -> UInt8:
    return value

def show(value:UInt16) -> UInt8:
    return 2

def both() -> UInt8:
    return show(3) + show(300)
```

- Nothing converts by itself. One candidate fits, or it is an error.
- A written number is the narrowest type that holds it: 3 is `UInt8`, 300 is `UInt16`, -3 is `Int8`. An overload taking that type wins. Failing that, one other integer type it fits is taken, if only one does.
- Where the type of an argument is not known, such as a variable of the map or a call, the build asks for a conversion, as `UInt16(x)`.
- The result's type never picks.
- A name with only one definition is chosen without any of this, and then type checked as usual.
- A child's method with new parameter types adds an overload, and does not hide the parent's.
- Static functions cannot be overloaded.
- An overloaded function cannot be bound or patched: the map names a body by name alone, and the name no longer says which.

Only what is used is compiled. A class with a hundred methods of which eight are called puts eight in the build.
