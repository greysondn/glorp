---
description: Change a few instructions of a Super NES function, or edit its decoded text.
---

# Edit part of a function

There are two ways. A [site](../../reference/files/patches.md#sites) changes chosen instructions and leaves the rest of the function alone. Decoding gives you the whole function as text to edit.

You need your own copy of the ROM and glorp [installed](../install.md). The names, addresses and bytes here are made up.

## The map

`game.yaml`:

```yaml
meta:
    game: made up
    platform: snes
    versions:
        usa:
            files:
                main: "15a990f5870de4f1dd9c129eaaa48004bbad9721"
    regions:
        rom:
            free:
                -   {start: 0x808305, end: 0x808400, grade: certain,
                     evidence: zeros that nothing reads}
variables:
    -   name: player score
        namespace: main
        symbol: score
        address: 0x7E0010
        length: 2
        format: uint
    -   {name: hp, namespace: main, address: 0x7E0020, length: 1, format: uint}
    -   {name: bonus, namespace: main, address: 0x7E0022, length: 2, format: uint}
functions:
    -   name: add_score
        namespace: main
        address: 0x808000
        length: 0x0C
        convention: jsl
        args:
            -   {name: points, length: 2, format: uint}
    -   name: get_bonus
        namespace: main
        address: 0x808100
        length: 0x07
        convention: jsl
        returns: {length: 2, format: uint}
    -   {name: hurt, namespace: main, address: 0x808200, length: 0x0E, convention: jsl}
    -   {name: tick, namespace: main, address: 0x808300, length: 0x05, convention: jsl}
annotations:
    -   address: 0x808000
        kind: entry_state
        state: {m: 0, x: 0}
    -   address: 0x808100
        kind: entry_state
        state: {m: 0, x: 0}
```

`glorp identify game.sfc` prints the checksum for `versions`.

## 1. Read the function

```powershell
glorp decode game.yaml main::hurt -g game.sfc
```

```glorp
import main

# from snes 0x808200 to 0x80820e
def hurt():
    asm.sep(imm8(0x20))
    asm.lda(long(main.hp))
    reg.a = reg.a - 0xa
    asm.sta(long(main.hp))
    asm.rtl()
```

A site needs each instruction's address. Count from the start, or use an emulator's debugger: `sep` is 2 bytes, `lda long` 4, the carry set of the subtraction 1, `sbc` 2 and `sta long` 4.

## 2. Change instructions with sites

This makes a hit cost 3 rather than 10, and stops `hp` going below 1 by way of new code. `guard.glorp`:

```glorp
import main

def keep_alive():
    # The hook jumps here with a byte in A.
    asm.assume(m(1))
    # The carry is clear if the subtraction went below 0.
    asm.bcs(relative(store))
    asm.lda(imm8(1))
    label store
    asm.sta(long(main.hp))
    asm.jml(long(main.after_hit.next))
```

`sites.yaml`:

```yaml
include: [game.yaml]
bodies:
    -   file: guard.glorp
functions:
    -   name: keep_alive
        namespace: main
        address: 0x808500
        length: 0x0C
        convention: jsl
        action: {type: replace, body: guard::keep_alive}
settings:
    damage: 3
patches:
    -   name: softer hits
        site:
            address: 0x808207
            state: {m: 1}
            expect: sbc
            change: load
            value: damage
    -   name: never below nothing
        site:
            address: 0x808209
            state: {m: 1}
            expect: sta
            change: hook
            to: main::keep_alive
            label: main::after_hit
```

```powershell
glorp apply sites.yaml -g game.sfc -o out_sites
```

```text
applied: sites: main::keep_alive (usa)
applied: sites: softer hits (usa)
applied: sites: never below nothing (usa)
wrote out_sites
```

- `load` puts a number where `sbc` had one. `settings` holds it.
- `hook` puts a jump of 4 bytes over `sta`, also 4 bytes. `label` names the place after it, `main.after_hit.next`, for the jump back.
- A site's `to` takes a map name or an address, not the name of a body. So the new code is a map function at free bytes of your choosing. Do not list those bytes under `free` as well.

The other changes are on [Patches](../../reference/files/patches.md#sites). `call` only points an existing `jsr` or `jsl` somewhere else.

## 3. Or edit the decoded text

Use `-o` and not `>`, as Windows PowerShell 5's `>` does not write UTF-8. `-o` does not overwrite a file.

```powershell
glorp decode game.yaml main::hurt -g game.sfc -o edited.glorp
```

In `edited.glorp`, change `reg.a - 0xa` to `reg.a - 2`. Then patch it in, with `edited.yaml`:

```yaml
include: [game.yaml]
bodies:
    -   file: edited.glorp
patches:
    -   name: gentler hurt
        what: main::hurt
        to: edited::hurt
```

```powershell
glorp apply edited.yaml -g game.sfc -o out_edit
```

The decoded text is made of the game's code, so it stays on your machine. The project is what you share. If glorp refuses, see [When it says no](../apply.md#when-it-says-no).

To write the function anew, see [Replace a function](replace-function.md).
