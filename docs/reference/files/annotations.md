---
description: Facts about code that are not functions.
---

# Annotations

An annotation asserts something about some bytes that cannot always be worked
out. Each says where and how long, and none holds the game's bytes.

```yaml
annotations:
    -   address: 0x8000
        kind: entry_state
        state: {m: 0, x: 1}
    -   address: 0x8123
        kind: jump_table
        count: 12
        owner: main::do_stuff
    -   address: 0x8180
        kind: no_return
    -   address: 0x8200
        kind: inline_data
        length: 4
```

| `kind` | Says | Its own keys |
|---|---|---|
| `entry_state` | what holds on entry to an address: `m`, `x`, `e`, `db`, `dp` on the 65816, `rom_bank` on the Game Boy | `state` |
| `jump_table` | a table of addresses that code jumps through | `count`; `entry_size`; `owner`, the function it goes with |
| `inline_data` | bytes inside code that are not instructions | `length` |
| `inner_entry` | a place inside code that is entered from outside | `name`, `namespace`, `symbol` |
| `no_return` | a routine that is never come back from | |
| `pointer` | a whole address held in data | `length` |
| `processor` | a program for another processor, carried in the image | `isa`, `length` |
| `watched` | every access to this range has to be accounted for | `length`, `label` |
| `accounted` | the access here is handled | `label` |
| `register` | a hardware register and the device behind it. Not read | `device` |
| `timing` | a function whose timing is part of its behaviour. Not read | `original_cycles`, `checkpoints` |

Every annotation also takes `address`, `kind`, `space`, `bank` and `versions`.
`address` is a logical address (bank and offset), not a file offset.

- A `jump_table` or `pointer` holds addresses of the machine's full width,
  three bytes on the Super NES and four on the PlayStation. Other widths are
  refused. `entry_size` and a pointer's `length` may be left out.
- When a function that owns a jump table is replaced, the table goes with it.
- A [move](patches.md#moves) of a function's entry writes each `pointer` that
  names it again, and is refused if one names the middle of what moves.
- A `processor` range is data to the main processor. It is never decoded, and a
  function may hold it as it holds `inline_data`.
- With a `watched` range in the map, a build first checks the game's code for
  accesses to it. An access with no `accounted` annotation or
  [site](patches.md#sites) is refused, and so is an `accounted` with no access.
  Accesses through pointers or unknown banks cannot be judged, and the message
  counts them.
