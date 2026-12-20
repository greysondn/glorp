---
description: What a function entry holds and what may be done to it.
---

# Functions and actions

A function entry says where a function is, how to call it and what to do with
it. It never holds the function's body.
[Why is the body somewhere else?](../../why/maps-and-bodies.md#why-is-a-function-body-not-in-the-data-file)

```yaml
functions:
    -   name: do_stuff
        namespace: main
        docstring: does stuff
        address: 0x80010000
        length: 0x20
        args:
            -   name: potatoes
                docstring: how many potatoes to do stuff with
                length: 1
                format: uint
            -   name: more_potatoes
                length: 1
                format: uint
        returns:
            length: 1
            format: uint
        action:
            type: use
```

| Key | Meaning |
|---|---|
| `name`, `namespace` | the name, and where it belongs |
| `symbol` | its name in source, if [the one worked out](variables.md#names-in-source) will not do |
| `address`, `length` | where it is and how long |
| `space`, `bank`, `versions` | as on any [entry with an address](projects.md#addresses-in-a-file) |
| `description`, `docstring` | what it is for and what it does |
| `args` | its arguments, in order |
| `returns` | what it gives back, shaped like one argument |
| `doc` | what it does, written like a [doc comment](../language/doc-comments.md) |
| `convention` | its calling convention, if not the processor's usual one. The 65816 has no usual one: `jsr` (ends in `rts`) or `jsl` (ends in `rtl`) |
| `isa` | its processor. Only the processor of its machine or image is accepted |
| `action` | what to do with it |
| `fixed_entry` | the entry may not be moved. Defaults to true |
| `equivalent_to`, `machine_specific`, `fingerprint` | accepted and not read |

A key that is not here is an error.

Arguments carry no location, only how to read them. Where each one goes comes
from the processor, the convention and its position in the list.
[Why not say which register?](../../why/maps-and-bodies.md#why-do-arguments-not-say-where-they-go)
An argument is a `name` and a `type`, such as `{name: amount, type: UInt8}`, or a `length` and `format` as a variable has. `in` names the register it is in: `{name: amount, type: UInt8, in: a}`. On the 65816 that is `a`, `x` or `y`, one word each, and either every argument says or none does. `returns` takes `in` too. On MIPS I only the usual registers, `a0` to `a3` in order, are accepted.

`args`, `returns` and `convention` are read when a
[portable body](../language/portable.md) calls the function or replaces it.

## Actions

| `action` | Does | Needs an address |
|---|---|---|
| `{type: use}` | nothing to the game. The function is there to be called. This is the default | no |
| `{type: replace, body: main::do_stuff_better}` | puts a body at the function's entry | yes |
| `{type: copy, to: 0x818000}` | writes a copy of it at `to`, [moved](patches.md#moves) to suit. Super NES only | yes |

With `copy`, the name in source is the copy, and the original is left as it
was. Without `to`, nothing is copied and the function has no name in source.

A `replace` has the function's extent to fit in, plus any free space directly
after it. A longer body is an error that says how many bytes short it is, and
nothing is written. What is left of the extent is filled with something that
stops if it is run. A known way into the middle of the extent is an error.
[Why does replace not move things?](../../why/actions.md#why-does-replace-stay-in-place)

To change a single instruction in a function you do not want to replace, use a
[site](patches.md#sites).

## Variables and functions are different kinds

A variable whose values are instruction bytes is a function. An entry that
holds the four bytes of one instruction, with names for the other sequences it
may be, is behaviour written as data.

It works, and suits a small choice at one fixed place, such as a flag that is
one instruction or a no-op. Glorp warns when a variable with values lies inside
a function. Once it grows, make it a function.

Such an entry never holds the game's own bytes. A value that is the game's
original is written `original`, and is read from your copy at the entry's
address and length when needed.

```yaml
variables:
    -   name: some check
        address: 0x80012400
        length: 4
        format: bytes
        values:
            default: original
            disable: [0x00, 0x00, 0x00, 0x00]
```

[Why `original`?](../../why/maps-and-bodies.md#why-is-the-games-own-value-written-original)
