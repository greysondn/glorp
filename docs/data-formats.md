# Data formats

What the data files hold and why. The reasons for the design are in
[design.md](design.md); this page is about the files. Nothing here reads
them yet: the format is agreed, the loader is not written.

There are three kinds of file content, and they are different layers of one
thing:

| Layer | Says | Example |
|---|---|---|
| Map | what exists, where, how to read it | a lives counter at an address |
| Bodies | what code does | a function written in the Pythonic subset |
| Plan | what to do | set this to that, when this holds |

The map describes. The plan prescribes, by naming things in the map. Bodies
are code and are never in either file.

## Header

A file begins with a `meta` block saying which game and machine it is for.

```yaml
meta:
    game: <name>
    platform: <machine>
    load_extra:
        - <processor>
        - <middleware or BIOS entries to load>
    workspaces:
        ram:
            mainram: true
        rom: false
    regions:
        mainram:
            labeled:
                - name: <what is there>
                  start: 0x00000
                  end: 0x10000
            free:
                - start: 0x10000
                  end: 0x20000
    defaults:
        byte_order: little
        format: hex
```

- `load_extra` names further sets of definitions to bring in: a processor's
  conventions, a middleware library's functions, a BIOS.
- `workspaces` are the places memory lives in (RAM, ROM). `regions` split
  one into stretches. **`labeled`** regions are known to hold something and
  **`free`** regions may be written over. An `end` is exclusive, one past
  the last address, and must come after its `start`.
- The map's own `domain` (for example `MainRAM`) and the header's workspace
  and region are one idea written two ways: a space, divided into regions.
  The two spellings should be made to agree.

### Addresses in a file

An `address` is written as a disassembler or an emulator shows it (see
design.md, "The one address type"). Nearly every entry needs nothing more.
An entry may add `space` (or the map's older `domain`) when it is not on the
main bus, and `bank` when it is in an overlay or a switched bank. Banks are
declared once, in `meta`. The key names are provisional:

```yaml
banks:
    -   name: title
        start: 0x80100000
        end: 0x80104000
        loaded_from:
            space: OVERLAY.BIN
            start: 0x20000
```

## Variables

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

Other fields in existing files (`readonly`, `default`, `aliases`, `versions`)
are ignored, apart from `versions` being how a game's different releases
get different addresses.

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

### Guards and conditions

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

## Functions

A new kind of entry, in the same file as the variables. The fields below
are agreed in meaning; `isa`, `convention`, `returns`, `fixed_entry`,
`equivalent_to`, `machine_specific` and `fingerprint` are provisional
*names*, to be settled when the loader is written.

| Field | Meaning |
|---|---|
| `name`, `namespace` | the name, and where it belongs |
| `docstring` | what it does |
| `address`, `length` | where it is and how long (a function the game owns) |
| `isa` | its processor, if not the machine's main one |
| `convention` | its calling convention, if not that processor's usual one |
| `args` | its arguments, in order |
| `returns` | what it gives back |
| `action` | what to do with it |
| `fixed_entry` | the entry may not be moved |
| `equivalent_to` | other names it may stand in for |
| `machine_specific` | it contains code tied to its processor |
| `fingerprint` | what the finder looks for (see design.md) |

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
- `fixed_entry` is intended to default to true.
- The function's **body is not here**. For `replace`, the action names it.

### Actions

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

### Variables and functions are different kinds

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
"The legal line" in [design.md](design.md#the-legal-line)). What says the
copy is the right one is a checksum of the image or file it sits in.

## Annotations that are not functions

**Provisional.** Alongside functions, a game's file needs a few more things a
person asserts about its bytes, because they cannot always be worked out. The
kinds and their meaning are in
[design.md](design.md#annotations-that-are-not-functions); the names below are
to be settled when the loader is written. Each says where and how long, and
none holds the game's bytes.

```yaml
annotations:
    -   address: 0x8000            # decoding facts on entry, to break an ambiguity
        kind: entry_state
        state: {m: 0, x: 1}
    -   address: 0x8123
        kind: jump_table
        count: 12
        entry_size: 2
    -   address: 0x8200
        kind: inline_data          # bytes after a call that are not instructions
        length: 4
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

## Plan

The patch format works and is kept for variables. It says: set this, to
that, under this condition.

```yaml
patches:
    -   name: unlock first world
        value: 2
        guard:
            type: always
```

Two complaints about it, to be fixed in time:

- Patches repeat byte values the map already knows. A patch should name the
  variable and one of its named values (`disable`) and let the bytes come
  from the map. The map's `values` are exactly that.
- A patch that puts no-ops over instructions should not be a patch of
  bytes at all. It is a function change: say what behaviour is wanted, and
  let a function replacement achieve it.

In the end a patch is: **what** (a name in the map), **to what** (a named
value, a number, or a function body), and **when** (a condition).

## Things to fix in the files this format came from

Found on reading the existing Spyro map (which is not in this repo), and
worth fixing as it is touched:

- `type:always` with no space (see above).
- `values` written number first in a few entries; make it name first.
- A region whose `end` is before its `start`.
- Two entries at one address with identical value tables.
