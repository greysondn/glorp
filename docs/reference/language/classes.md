---
description: Fields, methods, inheritance and layout.
---

# Classes

A class is a list of fields, each placed after the one before, with methods if you want them. It is the one kind of type you can define. The word `struct` is refused.

```mermaid
railroad-ebnf
title "Class"

class = { decorator } "class" name [ "(" name { "," name } ")" ] ":" class_body ;
class_body = [ doc_comment ] { field | static_constant | function } ;
field = { decorator } name ":" ( type | "Pad" "(" expression ")" ) [ "=" expression ] [ doc_comment ] ;
static_constant = "@static" name [ ":" type ] "=" expression ;
```

The class body is indented, and holds at least a doc comment or one member. `pass` is not a member. See [type](everything-is-a-class.md#types), [function](functions.md), [decorator](functions.md#decorators) and [doc_comment](doc-comments.md).

A class name starts with a capital, has at least one lower case letter and has no underscore. A field name is lower case.

```glorp
class Channel:
    """
    One sound channel.
    """

    duty:UInt8 = 0
    """
    Pulse width.
    """

    volume:UInt8 = 15
    period:UInt16

lead:Channel

def quiet():
    lead.volume = 0
```

## Fields and layout

Fields go in the order written, packed. There is no padding you did not write, and there are no bit fields. [Why?](../../why/language-data.md#why-are-fields-never-moved)

A field may be an integer, `Bool`, `Char`, fixed point, another class, or an [array](arrays.md) of any of these. A class may not hold itself, directly or through others. A default is a number worked out when building, and has to fit the type. A field of a class takes no value of its own, because its fields have theirs.

`Pad(n)` is `n` bytes that hold nothing. A length may use constants.

Each class gives two kinds of number, put in where they are used:

| Written | Is |
| --- | --- |
| `Channel.duty` | how far the field is from the start of an instance |
| `Channel.SIZE` | how many bytes an instance is |

In a machine operand, `game.lead.duty` is a variable's address plus the field's offset.

`@size(n)` checks that the class comes to `n` bytes. It does not set the size.

A variable of the [variable map](../files/variables.md) is an instance when its `type` is `module::Class`, or `module::Class[n]` for an array of them. The class may be written in glorp source or [in the project files](../files/classes.md).

## Inheritance

```glorp
class Voice:
    level:UInt8
    spare:Pad(3)

@size(4)
class NoiseVoice(Voice):
    @pack_into(spare)
    mode:UInt8

    @pack_into(spare, 2)
    period:UInt8
```

A child has its parents' fields and methods, and writes only what it changes. It can be used where a parent is wanted. [Why does the parent come first?](../../why/language-data.md#why-do-a-parents-fields-come-first)

Several parents are allowed, as `class Child(A, B)`. Methods are looked up in Python's order (the C3 linearization): `Child`, then `A`, then `B`. An order that cannot be made consistent is an error.

Layout with several parents:

- The first parent's fields stay at their own offsets.
- A later parent is placed after it.
- A field name already taken is written `B.name`.
- A shared ancestor appears once for each path to it, so a diamond holds two copies of its fields.

A child's new fields start after its parents' whole size. Two decorators change where they go:

| Written | Does |
| --- | --- |
| `@pack_into(pad)` | puts the field in the first free stretch of a parent's pad that fits it |
| `@pack_into(pad, offset)` | puts it `offset` bytes into the pad |
| `@reserved` on a pad | refuses `@pack_into` on that pad |

Packing never changes the class's size. What is not used stays a pad of the same name. A class packs into its parents' pads only, never its own.

## Methods

```glorp
class Voice:
    level:UInt8

    def bump(self, step:UInt8):
        self.level = self.level + step

class Loud(Voice):
    boost:UInt8

    def bump(self, step:UInt8):
        Super.bump(self, step)
        self.boost = step

lead:Loud

def raise_it():
    lead.bump(2)
```

`x.bump(2)` is `bump(&x, 2)`. The first parameter is the instance, passed by reference, and is called `self` by convention. `self` on its own is not a value. Pass it on as `&self`.

`Super.bump(self, step)` runs the next `bump` in the order of the instance's actual class, which with several parents may not be the class's own parent. `self` is written out. If nothing later in the order has the method, the build fails.

A child's method with the same parameter types overrides the parent's, and has to give back the same type. One with other types is another [overload](everything-is-a-class.md#overloading).

A method may be `@inline`, and then the call's instance takes the place of `self` in the copy. An inline method that gives a value is refused.

### Which method runs

The instance's actual class decides, and the build works it out. There are no virtual calls. [Why not?](../../why/language-data.md#why-are-there-no-virtual-calls)

One function is made for each class a method runs for, and placed in free space. A function that takes `&Voice` and is given a `Loud` is made again for `Loud`, so it calls `Loud`'s methods:

```glorp
class Voice:
    level:UInt8

    def bump(self):
        self.level = self.level + 1

class Loud(Voice):
    def bump(self):
        self.level = self.level + 2

lead:Loud

def nudge(voice:&Voice):
    voice.bump()

def raise_it():
    nudge(&lead)
```

Where the class cannot be told, the build fails and says so. This includes a function bound to an address that takes a class and calls a method on it.

A method can be called on a local, a parameter, `self`, a variable, or an element of an array of the variable map. It cannot yet be called on a class held in a field, or on an element of an array declared in source.

## Static members

`@static` marks what belongs to the class itself. A member without it belongs to each instance. [Why the mark?](../../why/language-data.md#why-does-a-static-member-need-a-mark)

```glorp
class Channel:
    volume:UInt8

    @static
    TOP = 15

    @static
    def limit() -> UInt8:
        return Channel.TOP

    def fill(self):
        self.volume = Channel.TOP

lead:Channel

def loud() -> UInt8:
    lead.fill()

    return lead.limit()
```

A static constant is `NAME = value` or `NAME:type = value`, worked out from numbers and other constants. A field's offset is refused there. Reach it through the class, as `Channel.TOP`. A static function has no `self`, is called on the class or an instance, and cannot be overloaded.

There is no static storage. Variables go at the top of a module or in the variable map.

## Classes as values

A class can be a local, a parameter or a result.

```glorp
class Pair:
    low:UInt8
    high:UInt8 = 9

def made(low:UInt8) -> Pair:
    ret:Pair = Pair()
    ret.low = low

    return ret

def sum_of(pair:Pair) -> UInt8:
    return pair.low + pair.high

def total() -> UInt8:
    first:Pair = made(1)
    second:Pair = first

    return sum_of(second)
```

- `Pair()` is all zero, except where a field has a default.
- Giving or assigning a class copies it. A parameter written `&Pair` is a [reference](arrays.md#values-and-references) instead.
- A result has to go to a local by name.
- A local array of classes is refused, and so is copying a class that holds an array of classes.
- On the Super NES, a call's arguments have to fit in A, X and Y. A class given or given back takes two of those three, so a function cannot do both.

## Entering a program

A program for the Super NES says how it is entered with a class named `Main`. See [Variables and platforms](variables-platforms.md#main).
