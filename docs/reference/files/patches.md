---
description: Sites, copies, writes, vectors and moves.
---

# Patches

A patch is **what** (a name in the map), **to** what, and **when**.

```yaml
patches:
    -   name: unlock first world
        what: first world
        to: unlocked               # one of that variable's named values
        when:
            type: always
    -   name: better stuff
        what: main::do_stuff
        to: main::do_stuff_better  # a body
        accept: unobserved         # weaker free space than code asks for
```

- `what` is the map's name or the name in source.
- `to` for a variable is a named value, `original`, a number or a list of
  bytes. For a function it is a body, and may be left out when the
  function's action already names one.
- `when` left out is `always`.
- A function whose action is `replace` is a patch named by its full name,
  unless a patch here is about that function. Those go first, in the
  functions' order, then the patches in theirs.
- `accept_possible_jumps: true`, for a processor like the 65816, accepts
  bytes that only may be jumps into what is replaced. Left out is `false`. It
  is for that patch only, of a function or a variable: the later of two
  patches is the one that answers. It never covers a known jump, and is an
  error on a processor where every jump found is known, as on MIPS.
- `overwrite: true` lets a patch write over what an earlier patch in the
  same build wrote, as a site in a copied bank does. Left out, writing
  twice to a byte is refused, so that two patches never quietly fight.
  It answers only that: the checks on known code and jumps still apply.
- The older shape (`value`, and a `guard` on a patch) is an error that says
  what to write: it named no variable, and called its condition a guard.

A patch that puts no-ops over instructions in a function glorp owns should
in time be a function change: say what behaviour is wanted, and let a
replacement achieve it. In one it does not own, it is a site.

## Sites

A patch may say `site` in place of `what` and `to` (built for the 65816):

```yaml
patches:
    -   name: skip the check
        site:
            address: 0x808123
            state: {m: 1, x: 0}       # what the instructions decode in
            expect: [lda, beq]        # each instruction's mnemonic
            goes_to: 0x808140         # where the jump, call or branch goes
            change: no_op
    -   name: start where the build says
        site:
            address: 0x808200
            state: {m: 1}
            expect: lda
            change: load
            value: start_level        # a number, or a setting's name
    -   name: hook the reader
        site:
            address: 0x808300
            state: {m: 1}
            expect: [lda, sta]
            change: hook
            to: shims::reader         # a name or an address
            label: main::reader_hook  # names reader_hook.next and .target
settings:
    start_level: 3                    # a build may be given others
```

- `change` is one of `no_op`, `return` (with `returns: rts` or `rtl`
  where no function's `convention` says), `retarget` (a `jmp` in its own
  bank goes to `to`, or a `jsr` becomes a `jmp` there, same length), `always` (a conditional branch becomes `bra`), `load`
  (`lda`, `ldx`, `ldy`, `adc`, `and`, `cmp`, `eor`, `ora` or `sbc` from an
  address becomes the same of the number `value`; the same of a number gets
  the new number, in the width it had), `hook`
  (a `jml` to `to`), `call` (a `jsr` or `jsl` to `to`), `operand` (an
  absolute or long address becomes `to`, which the data bank in `state`
  must reach), `byte` (`byte` is the byte expected, `value` the new one,
  and there is no `expect`), and `track` (checked, nothing changed).
- What is left after a shorter change is `nop`. A longer one is an error.
- `goes_to` is needed exactly when one of the instructions jumps, calls or
  branches, and is an error otherwise. A site over several of them gives a
  list, one target for each, in order.
- `label` names the address after what the site covers (`label.next`) and
  where a branch in it went (`label.target`), for a body to use.
- A site accounts, in the coverage gate, for an access at its address.
- `bank` names the image the site is in, and the image a number in `to` or
  `goes_to` is in.
- A site in a copy is checked against the bytes copied there, and in the
  coverage gate it accounts for the access in the range it was copied
  from as well. A site there says `overwrite: true`, as it changes what
  the copy wrote.

## Copies

A patch may copy a range of one image into another, or into itself:

```yaml
patches:
    -   name: the engine's bank
        copy:
            from: {address: 0x818000, bank: source}
            length: 0x8000
            to: {address: 0xC18000, bank: target}
            checksum: <SHA-1 of the range>   # only for 0x1000 bytes or more
        accept: unreached                     # the weakest free space
```

It is checked before anything is written: the range is all loaded, it has
the checksum said, and where it goes is all free space of the grade the
patch accepts (`unreached` or surer when not said). A checksum of fewer than
0x1000 bytes is refused, as a checksum of something short is a copy of it.
Copying a function, as an action, is not this: see "Moves" below.

## Writes

A patch may write bytes that are not in any image, given to the build by
name when it is run from Python (see
[Building from Python](../python.md)):

```yaml
patches:
    -   name: the stage
        write:
            to: {address: 0xC60000, bank: target}
            value: stage           # the name the build is given it by
            length: 0x10000        # left out: as long as what is given
            fill: 0xFF             # what follows it to the length; 0 if not said
        accept: unreached
```

The bytes go in as they are, then the fill to `length`. Where they go has
to be all free space of the grade the patch accepts. A build not given the
name, or given more bytes than `length`, is refused. Each build of one
analysis may be given different bytes.

## Vectors

A program of its own says this with a `Main` class instead (see
[Variables, maps and platforms (the author, 2026-12-18)](../language/variables-platforms.md)); this is the patch it is
made into, for a project that has no `Main`. A patch may point an interrupt
vector at a body of source (built for the SNES):

```yaml
patches:
    -   name: own the frame interrupt
        vector: native_nmi        # as the header names it
        bank: rom                 # the image; left out for the only one
        to: engine::on_frame      # a body
```

The body is put in free space like any body no function binds (and what it
calls with it), and the two bytes of the vector are written to where it
went. No address is written anywhere. The names are the header's:
`native_cop`, `native_brk`, `native_abort`, `native_nmi`, `native_irq`,
`emulation_cop`, `emulation_abort`, `emulation_nmi`, `emulation_reset` and
`emulation_irq`.

- A vector holds two bytes, so the body is put only in free space in the
  first bank, from 0x8000. A map with none there is refused, as one with no
  room is.
- The body ends in `rti`, and saves what it uses. Nothing may call it: a
  call to it is a build error. A body that several vectors name is one body.
- The patch writes the vector, so it is refused over bytes an earlier patch
  wrote, unless it says `overwrite: true`.
- `accept` says the weakest free space that will do, as for any body.

## Moves

A patch may move a function (built for the 65816):

```yaml
patches:
    -   name: make room
        move: main::worker
        to: {address: 0x80C000, bank: source}   # may be left out
        accept: unreached
    -   name: and its callers
        move: main::far
        entry: true                    # the map says fixed_entry: false
        accept_possible_pointers: true # a number in it is not an address
functions:
    -   name: helper
        address: 0x808300
        length: 0x20
        action: {type: copy, to: 0x818000}   # a function of our own
```

- The body goes to `to`, or else to the first free space of the grade the
  patch accepts, in its own image and its own bank first. Each instruction
  is written again for its new place, and a `jmp` (or `jml` across banks)
  to it is left at the old entry, then fill.
- With `entry: true` nothing is left but fill, and every known jump and
  call to the entry, and every jump table and `pointer` that names it, is
  written again. The entry has to be one the map frees with
  `fixed_entry: false`.
- A function moves whole: each of its bytes has to be a known instruction
  or data the map says (`inline_data`, `jump_table`, `pointer`), and
  nothing may enter it anywhere but its entry.
- A number in it that may be an address inside it (a word immediate, or an
  address read through a data bank nobody said) stops the move, unless the
  patch says `accept_possible_pointers: true`. The receipt counts them.
- `rts` and `phk` tie code to its bank, so a body with either moves only
  inside its bank.
- A function whose action is `copy` with `to` is copied there, written
  again for that place, and its name in source is the copy. The original
  is left as it was.
