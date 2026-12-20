---
description: The files a project is written in, and their header.
---

# Data files

What the data files hold and why. The reasons for the design are in
[What glorp is for](../../why/purpose.md); this page is about the files. `glorp.loader` and
`glorp.project` read them. Of what is below, `workspaces`,
`machine_specific` and the `register` and `timing` annotations are accepted and not yet used. `no_return` also stops the jump check following past a call. `entry_state`
is used on the 65816, where it may say `m`, `x`, `e`, `db` and `dp`, at a
function's start or inside one. `args`, `returns` and `convention` are used
by portable bodies
alone, so what is in an argument is checked when a body needs its type.
The function action `copy` is accepted and not built: a copied function
has no name in source.

Every file has the same shape, whichever layers are in it, and any of them
can be a project.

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
    versions:
        usa:
            files:
                main: <SHA-1 of the whole file, 40 hex digits>
                OVERLAY.BIN: <SHA-1 of that file>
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
                - start: 0x60000
                  end: 0x70000
                  grade: unreached
                  evidence: <how that is known>
    defaults:
        byte_order: little
        format: hex
```

- `versions` is the game's releases. A file's key is what a bank's
  `loaded_from` calls it, and is not a file name. `glorp identify` prints
  the line to paste.
- `grade` is `doubtful`, `unobserved`, `unreached` or `certain` (see
  [How sure free space is](../../why/actions.md#how-sure-free-space-is)). None is `doubtful`.
- `load_extra` names further sets of definitions to bring in: a processor's
  conventions, a middleware library's functions, a BIOS.
- A `free` stretch with `ram: true` is memory for the variables that source
  declares. Code is not put there.
- `workspaces` are the places memory lives in (RAM, ROM). `regions` split
  one into stretches. **`labeled`** regions are known to hold something and
  **`free`** regions may be written over. An `end` is exclusive, one past
  the last address, and must come after its `start`.
- The map's own `domain` (for example `MainRAM`) is an older spelling of
  `space`, and both are accepted.
