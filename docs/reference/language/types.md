---
description: Integers, fixed point, Bool, Char and Str.
---

# Types

Every type name starts with a capital.

| Type | Is |
| --- | --- |
| `UInt8`, `UInt16`, `UInt32` | unsigned integers of that many bits |
| `Int8`, `Int16`, `Int32` | signed integers |
| `Bool` | `True` or `False`, one byte |
| `Char` | one character |
| `Str` | text, for constants |
| `UFixed16F8`, `Fixed16F8` and the like | [fixed point](#fixed-point) |
| `T[n]`, `T[n][m]`, `T[]` | [arrays](arrays.md) |
| `Pointer[T]` | [a pointer](arrays.md) |
| a class's name | [a class](classes.md) |
| `Pad(n)` | bytes that hold nothing, [in a class](classes.md) |

The lower-case spellings (`u8`, `s16`, `bool`, `u16f8` and the rest) are refused, and the error gives the new one. [Why the capitals?](../../why/language-code.md#why-do-type-names-start-with-a-capital) There are no floating-point types.

A processor with no lowering for a width refuses it by name.

## Integers

Integers wrap. Nothing converts by itself: a narrower value is not widened, and signed and unsigned values are not mixed. A conversion is a call named for the type.

```glorp
def widen(low:UInt8) -> UInt32:
    total:UInt32 = UInt32(low) + 1000
    return total
```

A bare number takes the type of what it is used with. Two bare numbers compared with each other have no type, which is an error.

## Fixed point

A fixed-point type says its width (8, 16 or 32 bits) and how many of those bits are fraction. `UFixed16F8` is unsigned, 16 bits, 8 of them fraction. Without the `U` it is signed.

A literal must be exact in its type: nothing rounds. A number with a fraction may be written only in a constant, as a variable's start value, or where it meets a fixed-point local.

```glorp
@constant()
RATE:UFixed16F8 = 1.5
```

Used in code, `RATE` is its bits, `0x180`. Constants of fixed point have `+` and `-`.

## Bool, Char and fixed point in a function

A local, a parameter or a result may have one of these types. Each is held as the integer of its width.

```glorp
def step():
    speed:Fixed16F8 = -1.5
    speed = speed + 0.25
    letter:Char = "A"
    done:Bool = False

    if (letter == "A"):
        done = True
```

- `speed + 1` adds one, not the smallest step.
- A `Char` takes one ASCII character and no number. In a comparison, the text goes on the right.
- A `Bool` takes `True`, `False`, 0 or 1. It is not a condition by itself: write `(done == True)`.
- Two of these types are not mixed. Mixing one with a plain integer is not refused, since both are integers once held.
- Bitwise operators and shifts act on the bits, and a number there is bits.
- `*` takes at most one fixed-point value, and `/` divides one by a count only.
- A constant is already bits, so give it the local's type.
- A function in the map gives and takes integers, which agree with these types of the same width. A call by the name of a function that a body replaces converts as that body says, and is refused when the bodies that replace it say differently.
- An array element or a variable is given its integer.
- An `@inline` function cannot take or give these types, and there is no reference to one (`&Bool`).

## Str

A `Str` is text in a constant, and a `Char` is a `Str` of one character. Text written into data says its encoding, ASCII if it says none. A terminator is written, never added. [Charsets](arrays.md) cover other encodings.

## Load and store

`load` and `store` reach memory at a computed address. The type is their first argument.

```glorp
def copy_word(source:UInt32, target:UInt32):
    value:UInt16 = load(UInt16, source)
    store(UInt16, target, value)
```

An address has the processor's pointer type, `UInt32` in this MIPS example. A `store` at a computed address is not checked against a variable's guard, as where it lands is not known. [Why is the type an argument?](../../why/language-code.md#why-is-the-type-an-argument-to-load-and-store)
