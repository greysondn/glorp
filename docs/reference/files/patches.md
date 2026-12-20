---
description: Sites, copies, writes, vectors and moves.
---

# Patches

A patch is **what** (a name in the map), **to** what, and **when**.

```yaml
patches:
    -   name: unlock first world
        what: first world
        to: unlocked
        when:
            type: always
    -   name: better stuff
        what: main::do_stuff
        to: main::do_stuff_better
        accept: unobserved
```

| Key | Meaning |
|---|---|
| `name` | the patch's name, which `glorp apply -p` takes. Required, and unique |
| `description` | what it is for |
| `what` | a variable or function, by its map name or its name in source |
| `to` | for a variable: a named value, `original`, a number or a list of bytes. For a function: a body, which may be left out when the function's action names one |
| `when` | a [condition](variables.md#guards-and-conditions). Left out, `always` |
| `accept` | the weakest [free space](index.md#regions-and-free-space) that will do, for a patch that places code or data. Left out, `unreached` |
| `overwrite` | `true` lets it write over what an earlier patch in the same build wrote. Left out, that is refused |
| `accept_possible_jumps` | `true` accepts bytes that only may be jumps into what is replaced. 65816 only, and for this patch only |

A patch has either `what` and `to`, or one of `site`, `copy`, `write`, `vector`
and `move`, each described below.

- A function whose action is `replace` is a patch named by its full name,
  unless a patch here is about that function. Those come first, then the
  patches listed, in order.
- A known jump into what is replaced is refused, whatever a patch accepts.
- `overwrite` answers only the clash between patches. The checks on known code
  and jumps still apply.
- `value` and `guard` are not patch keys, and the error says what to write
  instead.

## Sites

A patch with `site` changes one instruction, or a few, in code that glorp does
not own. Super NES only.

```yaml
patches:
    -   name: skip the check
        site:
            address: 0x808123
            state: {m: 1, x: 0}
            expect: [lda, beq]
            goes_to: 0x808140
            change: no_op
    -   name: start where the build says
        site:
            address: 0x808200
            state: {m: 1}
            expect: lda
            change: load
            value: start_level
    -   name: hook the reader
        site:
            address: 0x808300
            state: {m: 1}
            expect: [lda, sta]
            change: hook
            to: shims::reader
            label: main::reader_hook
settings:
    start_level: 3
```

| Key | Meaning |
|---|---|
| `address`, `bank` | where the first instruction is |
| `state` | what the instructions are decoded in: `m`, `x` and so on |
| `expect` | each instruction's mnemonic, in order |
| `goes_to` | where each jump, call or branch among them goes, in order. Needed when there is one, and an error when there is none |
| `change` | what to do |
| `to` | where a `hook`, `call`, `retarget` or `operand` points: a name or an address |
| `value` | a `load`'s number or the name of a setting, or a `byte`'s new value |
| `byte` | the byte a `byte` change expects |
| `returns` | `rts` or `rtl` for a `return`, where no function's `convention` says |
| `label` | names the address after the site (`label.next`) and where a branch in it went (`label.target`), for a body to use |

| `change` | Does |
|---|---|
| `no_op` | nothing but `nop` |
| `return` | puts a return |
| `retarget` | sends a `jmp` in its own bank to `to`, or makes a `jsr` a `jmp` there |
| `always` | makes a conditional branch a `bra` |
| `load` | makes a read (`lda`, `ldx`, `ldy`, `adc`, `and`, `cmp`, `eor`, `ora`, `sbc`) use the number `value`. A read of a number gets the new number |
| `hook` | puts a `jml` to `to` |
| `call` | points an existing `jsr` or `jsl` at `to` |
| `operand` | names `to` in place of an absolute or long address. The data bank in `state` must reach it |
| `byte` | changes one data byte. There is no `expect` |
| `track` | checks what is there and changes nothing |

- The instructions are decoded under `state` and compared by mnemonic, never
  as bytes. [Why?](../../why/actions.md#why-does-a-site-name-instructions-and-not-bytes)
- A site is strictly in place. What a shorter change leaves is `nop`, and a
  longer one is an error that says how many bytes short.
- A site accounts, for a [watched range](annotations.md), for the access at its
  address.
- A site in a [copy](#copies) is checked against the bytes copied there. It
  says `overwrite: true`, as it changes what the copy wrote.
- `accept` is not a key of a site patch.

## Copies

A patch may copy a range of one image into another, or into itself.

```yaml
patches:
    -   name: the engine's bank
        copy:
            from: {address: 0x818000, bank: source}
            length: 0x8000
            to: {address: 0xC18000, bank: target}
            checksum: "0123456789abcdef0123456789abcdef01234567"
        accept: unreached
```

The range has to be all loaded and have the checksum, if one is given. Where it
goes has to be free space of the grade accepted. A `checksum` of fewer than
0x1000 bytes is refused. [Why?](../../why/legal-line.md)

To copy a function and have it run at its new place, use a
[copy action](functions.md#actions).

## Writes

A patch may write bytes that are in no image. They are given by name to a
[build run from Python](../python.md). The command line gives none.

```yaml
patches:
    -   name: the stage
        write:
            to: {address: 0xC60000, bank: target}
            value: stage           # the name the build is given it by
            length: 0x10000        # left out: as long as what is given
            fill: 0xFF             # follows it up to the length; 0 if not said
        accept: unreached
```

A build that is not given the name, or is given more bytes than `length`, is
refused.

## Vectors

A patch may point an interrupt vector of the Super NES at a body of source.

```yaml
patches:
    -   name: own the frame interrupt
        vector: native_nmi
        bank: rom                  # the image; left out if there is one
        to: engine::on_frame
```

The names are `native_cop`, `native_brk`, `native_abort`, `native_nmi`,
`native_irq`, `emulation_cop`, `emulation_abort`, `emulation_nmi`,
`emulation_reset` and `emulation_irq`.

- The body goes into free space, with what it calls, and its address is written
  to the vector.
- A vector holds two bytes, so the free space has to be in the first bank, from
  0x8000.
- The body ends in `rti` and saves what it uses. Nothing may call it. Several
  vectors may name one body.

A program that has a `Main` class names its vectors there instead. See
[Variables and platforms](../language/variables-platforms.md).

## Moves

A patch may move a function. Super NES only.

```yaml
patches:
    -   name: make room
        move: main::worker
        to: {address: 0x80C000, bank: source}   # may be left out
        accept: unreached
    -   name: and its callers
        move: main::far
        entry: true                    # the map says fixed_entry: false
        accept_possible_pointers: true
```

- The body goes to `to`, or else to the first free space of the grade accepted,
  in its own image and bank first. Each instruction is written again for its
  new place, and a jump to it is left at the old entry.
- With `entry: true` nothing is left behind, and every known jump and call to
  the entry, and every jump table and `pointer` that names it, is written
  again. The function has to say `fixed_entry: false`.
  [Why is an entry fixed by default?](../../why/actions.md#why-is-an-entry-fixed-unless-it-says-otherwise)
- A function moves whole. Each byte of it has to be a known instruction or data
  the map declares, and nothing may enter it except at its entry.
- A number in it that may be an address inside it stops the move, unless the
  patch says `accept_possible_pointers: true`. The receipt counts them.
- A body with `rts` or `phk` moves only inside its bank.
