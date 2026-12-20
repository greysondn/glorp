---
description: Put your own function where a Super NES game's function was.
---

# Replace a function with my own

A patch with `what` and `to` puts your body at the function's address. Callers do not change.

You need your own copy of the ROM and glorp [installed](../install.md). This uses the made-up [`game.yaml`](edit-function.md#the-map). Your body has to keep what callers count on: what it takes, what it gives back, and how it returns (`rtl` here, as `convention: jsl` says).

## When it fits

`better.glorp`:

```glorp
import main

def hurt():
    if (main.hp > 3):
        main.hp = main.hp - 3
    else:
        main.hp = 0
```

`direct.yaml`:

```yaml
include: [game.yaml]
bodies:
    -   file: better.glorp
patches:
    -   name: my hurt
        what: main::hurt
        to: better::hurt
```

```powershell
glorp apply direct.yaml -g game.sfc -o out_direct
```

It does not fit:

```text
glorp: error: direct: my hurt: better.hurt is 60 bytes and there is room for 14, so it is 46 bytes short. Room is the function and what is free directly after it, graded unreached or surer
```

The room is the function and any [free space](../../reference/files/index.md#regions-and-free-space) directly after it. With room, this is all there is to do.

## When it does not fit

Put your body somewhere free, and replace the function with a jump to it. A jump is 4 bytes.

`jump.glorp`:

```glorp
import main

def hurt():
    asm.jml(long(main.better_hurt))
```

`replace.yaml`:

```yaml
include: [game.yaml]
bodies:
    -   file: better.glorp
    -   file: jump.glorp
functions:
    -   name: better_hurt
        namespace: main
        address: 0x808500
        length: 0x80
        convention: jsl
        action: {type: replace, body: better::hurt}
patches:
    -   name: my hurt
        what: main::hurt
        to: jump::hurt
```

```powershell
glorp apply replace.yaml -g game.sfc -o out_replace
```

```text
applied: replace: main::better_hurt (usa)
applied: replace: my hurt (usa)
wrote out_replace
```

`main::better_hurt` is a map function at bytes you know to be free. Its `length` is the most its body may take, and `convention: jsl` makes the portable body end in `rtl`. Choose bytes that are not under `free`.

A body of instructions is patched in the same way, without the `asm.jml`, when it fits.
