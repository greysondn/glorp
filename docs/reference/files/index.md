---
description: The files a project is written in, and their header.
---

# Data files

A project is one or more YAML files that say what is in a game and what to do
to it. Function bodies are not in them. They are `.glorp` files, written in
[the language](../language/index.md).

| Layer | Says | Example |
|---|---|---|
| Map | what exists, where, and how to read it | a lives counter at an address |
| Bodies | what code does | a function written in glorp |
| Plan (patches) | what to do | set this to that, when this holds |

Every file has the same shape, whichever layers are in it, and any of them can
be the [project](projects.md) that the command is given.

## What a file may hold

| Key | Holds | Page |
|---|---|---|
| `meta` | the game, the machine and its memory | below |
| `include` | other data files | [Projects and images](projects.md) |
| `sources`, `bodies` | where modules are, and which to build | [Projects and images](projects.md) |
| `imports` | plain files of names | [Projects and images](projects.md#names-from-another-tool) |
| `variables` | named memory | [Variables and guards](variables.md) |
| `classes` | the game's structures and their methods | [Classes](classes.md) |
| `functions` | code the game has | [Functions and actions](functions.md) |
| `annotations` | other facts about the bytes | [Annotations](annotations.md) |
| `patches` | what to do | [Patches](patches.md) |
| `settings` | named numbers that a build may override | [Patches](patches.md#sites) |

Any other key is an error.

## Header

The `meta` block says which game and machine the files are for. Across all the
files, the platform and at least one release have to be said.

```yaml
meta:
    game: example
    platform: psx
    versions:
        usa:
            files:
                main: "0123456789abcdef0123456789abcdef01234567"
                OVERLAY.BIN: "89abcdef0123456789abcdef0123456789abcdef"
    regions:
        mainram:
            labeled:
                - name: level table
                  start: 0x80010000
                  end: 0x80020000
            free:
                - start: 0x80060000
                  end: 0x80070000
                  grade: unreached
                  evidence: nothing refers to it
    defaults:
        byte_order: little
        format: uint
```

| Key | Meaning |
|---|---|
| `game` | the game's name |
| `platform` | the machine the build is for: `psx`, `snes` or `snes_apu` (the Super NES's sound processor) |
| `versions` | the game's releases, and the SHA-1 of each file of each |
| `banks` | overlays and switched banks, see [Addresses in a file](projects.md#addresses-in-a-file) |
| `images` | [images](projects.md#images), where there is more than one |
| `regions` | stretches of memory that are labeled or free |
| `defaults` | `byte_order` and `format` for entries that say none |
| `load_extra` | further definitions. Only the machine's main processor can be named |
| `workspaces` | accepted and not read |

A file's key under `versions` is what a bank's `loaded_from` calls it, and is
not a file name. `glorp identify` prints the block to paste. See
[Why is a file known by its SHA-1?](../../why/actions.md#why-is-a-file-known-by-its-sha-1)

With more than one release, every entry that has an address says which
releases it is for, under `versions`. What is written under the release's name
is laid over the entry. The machine's registers are the same in every release
and need no `versions`.

## Regions and free space

`regions` holds named groups, each with `labeled` and `free` lists. The group's
name is only a label. A stretch has a `start` and an `end`, where the end is
one past the last address and has to come after the start. It may also say
`name`, `evidence`, `space`, `bank` and `versions`.

- A **labeled** stretch is known to hold something.
- A **free** stretch may be written over. Glorp puts things nowhere else,
  apart from the room a replaced function already has.
- A free stretch with `ram: true` is memory for the variables that source
  declares. Code is not put there.
- Free space that overlaps something the map knows is an error.

A free stretch has a `grade` that says how sure the claim is. From weakest to
strongest:

| Grade | Means |
|---|---|
| `doubtful` | a candidate near code that runs rarely, or with nothing said |
| `unobserved` | never seen touched in recorded play |
| `unreached` | shown that nothing can reach it |
| `certain` | the machine never uses it, or what was there was moved out |

A stretch with no grade is `doubtful`. Code asks for `unreached` or surer,
unless its patch says `accept` with a weaker one. The receipt records the grade
that was used. See
[Why is free space graded?](../../why/memory.md#why-is-free-space-graded)
