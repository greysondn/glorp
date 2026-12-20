---
description: Describe a game's classes in the project files, and use them.
---

# Classes

A class under `classes` describes a structure a game keeps in memory, and which of the game's functions are its methods. Variables can be typed with it, portable code can use it, and [its documentation can be written](../../how/annotations/docs.md).

```yaml
meta:
    namespace: myGame

classes:
    -   name: Enemy
        doc: |
            An enemy ingame.
        fields:
            -   {name: hp, type: UInt8, doc: current hit points}
            -   {name: x, type: UInt8, doc: Position across}
            -   {name: padding_1, type: Pad(13), doc: unknown}
        methods:
            -   name: take_damage
                address: 0x80FF00
                bank: rom
                length: 0x20
                convention: jsr
                args:
                    -   {name: self, type: 'Pointer[Enemy]', in: x}
                    -   {name: amount, type: UInt8, in: a}
                doc: |
                    Lower hit points, and remove the enemy at zero.

                    Args:
                        amount: how much to take

variables:
    -   {name: enemies, address: 0x7E1100, type: 'myGame.Enemy[8]', doc: all eight}
```

The names and addresses here are made up.

`meta`'s `namespace` is given to each class, variable and function in that file that does not say its own. A class has to have one.

## Classes

| Key | Meaning |
| --- | --- |
| `name` | a [class name](../language/classes.md). Required |
| `namespace` | where it belongs |
| `doc` | what it is, written like a [doc comment](../language/doc-comments.md) |
| `extends` | a list of parents, in the order a glorp `class` would list them |
| `fields` | what it holds, in the order it is in memory |
| `methods` | the game's functions that work on it |

## Fields

A field has a `name`, a `type` and maybe a `doc`. Fields follow one another with no gaps, so write the bytes you do not know as `Pad(n)`.

A child can put a field of its own into a parent's pad with `pack_into: padding_1`. A pad with `reserved: true` refuses that. These are [`@pack_into` and `@reserved`](../language/classes.md).

## Methods

A method is written as a [function](functions.md), with `name`, `address`, `length` and the rest. An argument named `self` takes the object; `Pointer[Enemy]` says it is given the object's address. A method with no `self` belongs to the class itself.

From portable code, `myGame.enemies[2].take_damage(1)` calls the game's function. That needs:

- an `address`, and a `type` on each argument. A method without them is documented and cannot be called.
- the register widths the function expects, as for any call into a game, in an [`entry_state`](annotations.md) annotation at its address.

An address said to be in one register is passed as its low 16 bits. The function decides which bank that is read from, so say `db` in its `entry_state` if it matters.

## Using them

`glorp decode` names the fields of a typed variable, such as `main.player.hp`, where the game reads them at a fixed address. Calls of methods have been built for the Super NES only, and run on neither console nor emulator.

A variable's `type` may be a class, or an array of one, written `myGame.Enemy[8]`. Its `length` then comes from the class. Portable code imports the namespace as it does a module:

```glorp
import myGame

def hurt():
    myGame.enemies[2].hp = 3
    myGame.enemies[2].take_damage(1)
```

A child can be given to a function that takes its first parent. It cannot be given to one that takes a later parent.

The classes of a namespace are a module of that name, so a file of bodies cannot have the same name.
