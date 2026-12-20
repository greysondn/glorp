---
description: Facts about code that are not functions.
---

# Annotations

Alongside functions, a game's file needs a few more things a
person asserts about its bytes, because they cannot always be worked out. The
kinds and their meaning are in
[Annotations](#annotations-that-are-not-functions). Each says where
and how long, and none holds the game's bytes.

```yaml
annotations:
    -   address: 0x8000            # decoding facts on entry, to break an ambiguity
        kind: entry_state
        state: {m: 0, x: 1}
    -   address: 0x8123
        kind: jump_table
        count: 12
        entry_size: 4              # may be left out; only an address's size is built
        owner: main::do_stuff      # goes when that function is replaced
    -   address: 0x8150
        kind: inner_entry          # entered from outside, inside a function
    -   address: 0x8180
        kind: no_return            # a call to this does not come back
    -   address: 0x8200
        kind: inline_data          # bytes after a call that are not instructions
        length: 4
    -   address: 0x700000
        kind: watched              # every access here is accounted for
        length: 0xE0000
        label: battery ram
    -   address: 0x808123
        kind: accounted            # the access here is handled
    -   address: 0x80F800
        kind: pointer              # a whole address held in data
    -   address: 0x828000
        kind: processor            # bytes another processor runs
        isa: spc700
        length: 0x1000
    -   address: 0x4016
        kind: register
        device: joypad_port_1
    -   address: 0x8340
        kind: timing
        original_cycles: 1364
        checkpoints: [212, 704, 1100]   # visible writes must land here
```

- `address` is a *logical* address (bank and offset), not a file offset.
- `checkpoints` is only for a function that touches the picture or sound
  hardware part-way through. The common case is one total and no list.
- A `pointer` holds an address of the machine's full width (three bytes on
  the SNES). A move of an entry writes one that names it again, and a move
  is refused when one names the middle of what moves. Narrower pointers,
  which need a bank, are not built.
- A `processor` range is a program for another processor, such as the
  sound processor's, carried in the image. It is data to this one: never
  decoded, and a function may hold it as it holds `inline_data`. `isa`
  names the processor it is for.

## Annotations that are not functions

**Proposed.** Function entries are not the only thing a person must
sometimes assert about a game's bytes. The kinds (see
[Annotations](annotations.md)):

| Kind | Says |
|---|---|
| entry state | the decoding facts that hold on entry to an address, to break an ambiguity |
| jump table | where it is, how many entries, how wide each is |
| inline data | bytes inside code that are not instructions, and how many |
| inner entry | a place inside code that is entered from outside |
| no return | a routine that is never come back from |
| register | a hardware register and the device behind it |
| timing | a function whose timing is part of its behaviour (see below) |

Annotations describe where and how long. They never hold the game's bytes
(see "The legal line").

**An extracted function must not carry the game's code.** It is tempting to
say a lifted function is a portable artefact that can be dropped into another
ROM. That is true of what the user's own run produces on their machine, but
what is *shared* is only the description, the fingerprint and the user's own
bodies. Lifted original code stays local, as everything else that records
original bytes does.
