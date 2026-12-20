---
description: What a function entry holds and what may be done to it.
---

# Functions and actions

A new kind of entry, in the same file as the variables. The fields below
are agreed in meaning. A key that is not here is an error, as a misspelt
one would be a fact silently lost. `fingerprint` and `equivalent_to` are
kept for later and read by nothing.

| Field | Meaning |
|---|---|
| `name`, `namespace` | the name, and where it belongs |
| `symbol` | its name in source, if the one worked out will not do |
| `space`, `bank`, `versions` | as on any entry with an address |
| `description` | as on a variable |
| `docstring` | what it does |
| `address`, `length` | where it is and how long (a function the game owns) |
| `isa` | its processor, if not the machine's main one |
| `convention` | its calling convention, if not that processor's usual one. The 65816 has no usual one: `jsr` (ends in `rts`) or `jsl` (ends in `rtl`) |
| `args` | its arguments, in order |
| `returns` | what it gives back |
| `action` | what to do with it |
| `fixed_entry` | the entry may not be moved |
| `equivalent_to` | other names it may stand in for |
| `machine_specific` | it contains code tied to its processor |
| `fingerprint` | what the finder looks for (see [What glorp is for](../../why/purpose.md)) |

```yaml
functions:
    -   name: do_stuff
        namespace: main
        docstring: does stuff
        address: 0x01000
        length: 0x20
        args:
            -   name: potatoes
                docstring: how many potatoes to do stuff with
                length: 1
                format: uint
            -   name: more_potatoes
                length: 1
                byte_order: big
                format: uint
        returns:
            length: 1
            format: uint
        action:
            type: use
```

- Arguments carry **no location**, only how to read them. Position in the
  list is the order. Where an argument goes comes from `isa`,
  `convention` and that order.
- `returns` is at the same level as `args` and shaped like one argument.
- `isa` and `convention` are left out for the common case. The old
  `caller_type: mips_standard` is replaced by these two.
- `fixed_entry` defaults to true.
- The function's **body is not here**. For `replace`, the action names it.

## Actions

```yaml
action:
    type: use                 # call it where it is
```

```yaml
action:
    type: copy                # take its bytes as a function of our own
```

```yaml
action:
    type: replace             # put our own function in its place
    body: main::do_stuff_better
```

`use_and_copy`, as written in an early sketch, is two actions and is not an
action: copy first, then use. A mix is a plan of several steps.

## Variables and functions are different kinds

An entry is one kind or the other, and a loader should say when one is on
the wrong side. The test is simple: **a "variable" whose values are
instruction bytes is a function.** For example, an entry that holds the four
bytes of an instruction and names `default`, `enable` and `disable` for
three byte sequences is behaviour written as data.

Such entries work today and can stay while they are *small named choices at
one fixed place* (a flag that is one instruction or a no-op). They become
functions when what is wanted no longer fits where it sits: when it adds
behaviour, or grows.

The loader's check should warn, and refuse only if asked to.

**Such an entry never holds the game's own bytes.** A named value that is the
game's original is written `original`, and is read from the user's copy at
this entry's address and length when it is needed. The same goes for a value
to expect before writing. Values the user wrote are written out. (The word
`original` is provisional, like the other names.)

```yaml
-   name: some check
    address: 0x12400
    length: 4
    format: bytes
    values:
        "default": original
        "disable": [0x00, 0x00, 0x00, 0x00]
```

It has no checksum of its own, as four bytes are too few to have one (see
"The legal line" in [The legal line](../../why/legal-line.md)). What says the
copy is the right one is a checksum of the image or file it sits in.
