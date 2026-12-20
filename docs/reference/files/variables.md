---
description: Named memory, and the conditions that protect it.
---

# Variables and guards

A variable names a stretch of memory and says how to read it.

```yaml
variables:
    -   name: game state
        description: which screen or mode the game is in
        address: 0x80012340
        length: 1
        format: uint
        values:
            gameplay: 0x10
            paused: 0x20
```

| Key | Meaning |
|---|---|
| `name` | what the variable is called. Required |
| `address` | where it is. Required |
| `length` | how many bytes. Required unless `type` says it |
| `format` | how to read it: `uint` (the default), `int`, `hex`, `bytes`, a color format and so on |
| `byte_order` | `little` or `big`. Left out, the machine's |
| `doc` | what it is, for [documentation](../../how/annotations/docs.md). `description` is read the same way |
| `values` | names for particular values, written name first |
| `guards` | when it may be read or written |
| `readonly` | `true` is the guard `never` |
| `type` | its type: a number such as `UInt8`, an array, or a [class](classes.md) |
| `namespace`, `symbol` | where it belongs, and its name in source |
| `space`, `bank`, `versions` | [where the address is](projects.md#addresses-in-a-file), and in which releases |

`default` and `aliases` are accepted and not read. Any other key draws a
warning.

A patch can write a number to a variable whose format is `uint`, `int` or
`hex`. For any other format it writes a list of bytes.

## Names in source

`name` is a person's words. Source needs one identifier, so glorp makes one:
each run of characters that cannot be in a name becomes one `_`, none is left
at either end, and a leading digit or a reserved word gets a `_` as needed.
`game state` is `game_state` in source. `symbol` gives the name outright. Two
entries with the same name in source are an error. `glorp list` shows both.

## Structs and arrays

`type` makes a variable more than a number.

| Written | Is | In source | `length` has to be |
|---|---|---|---|
| `module::Struct` | an instance of a struct | `player.hp` | the struct's size |
| `UInt8[7]`, `UInt16[3][2]` | an array of an integer, `Bool`, `Char` or fixed-point type | `table[3]` | what the lengths make |
| `UInt16[]` | the same, with the first length worked out from `length` | `table[3]` | a whole number of elements |
| `module::Struct[4]` | an array of structs | `actors[2].field` | the lengths times the struct's size |
| `Annotated(UInt8[256], "zero_page")` | a range that variables declared in source may be put in | | what the lengths make |

An index past the end fails the build. See [Arrays](../language/arrays.md) and
[Variables and platforms](../language/variables-platforms.md).

## Guards and conditions

A **guard** on a variable is a standing rule of the memory: this is read-only,
or this is safe to write only in some game states. A **condition** is the
`when` of one [patch](patches.md). A write has to satisfy both. See
[Why are guards and conditions separate?](../../why/actions.md#why-are-guards-and-conditions-separate)

They are written in one shape:

```yaml
- type: always
- type: never
- type: memory_equals
  params: {name: game state, value: paused}
- type: and          # or: or
  params:
      next:
          -   {type: always}
          -   {type: never}
```

- `guards` takes one shape or a list, and all of them have to hold.
- A shape that is not one of these is an error. So is `type:always` without
  the space, which YAML reads as plain text.
- A build of files cannot look at memory. A guard or condition that needs to
  is an error there, and `never` refuses the write.
