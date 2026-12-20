---
description: Declarations, literals and what an array means.
---

# Arrays, pointers and text

An array is a type: a number of elements of one type, packed with no padding. It can be written on a variable, a local, a class field, a constant, a parameter or a variable map entry's `type:`.

| Written | Is |
| --- | --- |
| `UInt8[4]` | four `UInt8` |
| `UInt8[]` | as many as the value has |
| `UInt8[3][4]` | three of `UInt8[4]`, so the first index is below 3. [Why that order?](../../why/language-data.md#why-is-the-first-index-the-outer-one) |

The length is known when building. An array with no length and no value is an error.

## Values

```mermaid
railroad-ebnf
title "Array value"

array_value = array_literal | expression ;
array_literal = "[" array_value { "," array_value } [ "," ] "]" ;
subscript = name "[" expression "]" { "[" expression "]" } ;
```

A list names every element, in order. A single value fills every element, and needs the length known. A list of another length than the one stated is an error: nothing is padded and nothing is filled with zero.

```glorp
table:UInt8[4] = [1, 2, 3, 4]
filled:UInt8[3] = 2
sized:UInt8[] = [1, 2]
grid:UInt8[2][3] = [[1, 2, 3], [4, 5, 6]]

def reset():
    start_variables()
    table[0] = grid[1][2]
```

A local list with no type, as `c = [3, 4]`, takes one from its use. If the build cannot tell, it asks you to declare it.

A subscript counts from 0. An index out of range fails the build where it can be proven, as with a constant. It is not checked when the program runs. [Why not?](../../why/language-data.md#why-is-an-index-not-checked-while-running) A run time index on elements whose size is not a power of two has to be a plain variable.

In a machine operand, `game.table[3]` is the variable's address plus three elements.

A local array holds integers, `Bool`, `Char` or fixed point. An array of classes can be a variable or a field, not a local.

## Values and references

A parameter is a copy. A parameter written `&Type` is a reference to the caller's own variable, and the call has to say `&` too.

```glorp
def bump(values:&UInt8[4]):
    values[0] = values[0] + 1

def first(row:UInt8[3]) -> UInt8:
    return row[0]

def use() -> UInt8:
    values:UInt8[4] = 0
    bump(&values)

    grid:UInt8[2][3] = 0

    return first(grid[1]) + values[0]
```

A missing `&`, or an extra one, is an error. So is `&` of a literal. A reference exists only as a parameter: a local, field or element cannot be one. `&` on a reference passes it on.

The compiler skips a copy only where nothing could tell. [Why does the call say `&`?](../../why/language-data.md#why-does-a-call-say-ampersand)

A function cannot return an array. Pass a reference in.

## Pointers

A pointer, `Pointer[T]`, holds an address and knows what is there. `T` is an integer, `Bool`, `Char`, a class or another pointer. It costs what the address does.

```glorp
class Voice:
    level:UInt8

lead:Voice

def poke() -> UInt8:
    value:UInt8 = 0
    here:Pointer[UInt8] = *value
    *here = 3

    address:UInt32 = UInt32(here)
    again:Pointer[UInt8] = Pointer(UInt8, address)

    voice:Pointer[Voice] = *lead
    voice.level = *again

    return value
```

| Written | Does |
| --- | --- |
| `*value` | makes a pointer to a variable |
| `*pointer` | the place pointed at, which can be assigned to |
| `pointer + n`, `pointer - n` | steps by the size of the integer pointed at |
| `==`, `!=` | compare two pointers |
| `voice.level` | a field through a pointer to a class |
| `&*voice` | passes what is pointed at by reference |
| `Pointer(T, address)` | makes a pointer of an address |
| `UInt32(pointer)` | makes an address of a pointer |

A number is not a pointer and a pointer is not a number. A bare `Pointer` points at something unsaid, and any typed pointer may be given where it is wanted. Two stars together, `**`, are refused: take them one at a time.

A pointer cannot be a field or a variable of a module, cannot be in an array, and cannot point at an array. `p[i]`, `p - q` and stepping a pointer to a class are not supported.

For a bare address there are `load` and `store` ([Types](types.md)).

## Charsets and text

A charset is a class that says which byte each character is. [Why a class?](../../why/language-data.md#why-is-a-charset-a-class)

```glorp
class Text:
    @static
    CHARS = "AB"

    @static
    CODES:UInt8[2] = [0x80, 0x81]

@constant()
MENU:Text[] = ["BA", 0]

def pick() -> UInt8:
    name:Text[2] = "AB"
    letter:Text = "B"

    return MENU[0] + name[1] + letter
```

`CHARS` is the characters, in one text. `CODES` is one byte for each, in the same order. Without `CODES`, a character's byte is its place in `CHARS`. A charset has no fields.

| Written | Is |
| --- | --- |
| `name:Text[] = "CREDITS"` | the bytes of the text, the length taken from it |
| `name:Text[7] = "CREDITS"` | the same, the length checked |
| `rows:Text[2][4] = ["ABCD", "EFGH"]` | rows of text |
| `Text("B")` | one character's byte, in an operand, a constant or portable code |
| `data("Text", 5, "CAB", 0)` | text as [data](machine-level.md), numbers as written |

The work is done when building, so text costs nothing when running. A character the charset lacks is an error. No terminator is added.

A quoted string is always the characters written, never a fill. To fill a constant or a local, use one character as a number, `Text(" ")`. A variable of a module is refused that fill.

In a constant, one list may mix text and numbers, which run together. That is how a terminator is written. A charset found in more than one module is taken from the caller's own, or is an error.

## Tables in the image

A `@constant()` array is bytes in the built image, in the machine's byte order. Its elements cannot be assigned to or passed by reference.

```glorp
@constant()
LIMITS:Annotated(UInt8[2], "bank(0xC0)") = [1, 2]

def limit(index:UInt8) -> UInt8:
    return LIMITS[index]
```

| Where it is written | Where it goes | Read by |
| --- | --- | --- |
| top of a module | free space, only if something built names it | portable code, and machine code by name |
| in a function's body | exactly where it is written, so code must jump past it | machine code, by its name as a label |

Portable code cannot index a table written in a function's body.

An element of a top level table may be part of an address, as `[low(reset), low(nmi), 0]`. It is filled in when the image is laid out, so it cannot be read while building, and no arithmetic can be done on it.

`Annotated(..., "bank(0x82)")` holds a top level table to a bank. A number is the high byte of an address. A name is a bank of the map. A bank with no room is an error.
