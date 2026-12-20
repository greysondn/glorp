---
description: Named memory, and the conditions that protect it.
---

# Variables and guards

The map keeps the format already in use. The parts glorp reads are:

| Field | Meaning |
|---|---|
| `name` | what the variable is called |
| `address` | where it is |
| `length` | how many bytes |
| `format` | how to read it: `uint`, `int`, `bytes`, a colour format, ... |
| `byte_order` | `little` or `big` |
| `description` | what it is for (to be filled in; Archipelago needs it too) |
| `values` | optional names for particular values |
| `guards` | when it may be read or written |
| `type` | the struct it is an instance of, as `module::Struct`. The length must be the struct's size, and `my_variable.field` in source is its address plus the field's offset. Or an array, `UInt8[7]`, `UInt16[3][2]` or `UInt16[]` (an integer, `Bool`, `Char` or fixed-point element, then its lengths; the first may be left out and is worked out from `length`): the lengths must make `length`, and `my_variable[3]` in source is its address plus 3 elements, an index past the end failing the build. An array of structs is `type: module::Struct[4]`: its length must be the lengths times the struct's size, and `my_variable[2].field` is the element's address plus the field's offset (an array field of it is indexed in turn, `my_variable[2].table[1]`) A range for the variables source declares is an array written `Annotated(UInt8[256], "zero_page")`. |

`symbol` gives the name in source where the one worked out will not do
(see [Names](../../why/actions.md#names)). `versions` is how releases differ: what is under
the release's name is laid over the entry. It works the same on functions,
annotations, banks and free space, and is required on them all when a game
has more than one release. `readonly: true` is the guard `never`. Other
fields in existing files (`default`, `aliases`) are ignored.

- **`values`** are written name first, then the number. Some existing entries
  have the number first; they should be turned round, and a loader may build
  the other direction when it needs to read a value back as a name.
- **`aliases`** is for the case where two entries name one address. If two
  variables share an address and a table of values, one of them is an alias
  of the other.

```yaml
-   name: game state
    description: which screen or mode the game is in
    versions:
        usa:
            address: 0x12340
            format: int
            length: 1
            byte_order: little
            values:
                "gameplay": 0x10
                "paused": 0x20
```

(Invented addresses and names; real ones are game facts and belong with the
game's notes.)

## Guards and conditions

A guard on a variable says when it may be touched at all. A condition on a
patch says when that patch applies. They are written in the same shape, and
they are **not the same thing**:

- a *guard* is a standing rule of the memory itself: this is read-only; this
  is safe to write in some game states and not in others;
- a *condition* is a part of one action: only apply this after the player
  has an item.

A write must satisfy both. The shapes available:

```yaml
- type: always
- type: never
- type: memory_equals
  params: {name: <variable>, value: <named value>}
- type: and          # or: or
  params:
      next: [<shape>, <shape>, ...]
```

A shape the loader does not know is an **error**, not "always". Do not
write the type and its value without a space, as in `type:always`: that is a
plain string in YAML, not a key and a value, and an unchecked loader would
let it through.

Some patches can only be written at certain times even when the address is
otherwise writable, and some only once the player holds an item. That comes
from how Archipelago works, which is why conditions are in the patch and not
only in the map. Several patches may also touch one region of memory; for
variables that stays as it is.
