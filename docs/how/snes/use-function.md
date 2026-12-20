---
description: Call a Super NES game's own function from your portable code.
---

# Use a function of the ROM in my code

Name the function in the map, say how it is called, and call it from a body.

You need your own copy of the ROM and glorp [installed](../install.md). This uses the made-up [`game.yaml`](edit-function.md#the-map).

## What the map has to say

| Key | Why |
| --- | --- |
| `convention` | `jsl` or `jsr`, by how the function returns |
| `args`, `returns` | what it takes and gives. Glorp passes them as up to three words in A, X and Y, in that order, and takes the result from A, unless `in` names [other registers](../../reference/files/functions.md) |
| an `entry_state` annotation | the widths `m` and `x` it expects |

A function that takes its input some other way, such as in a variable, has no `args`. Set the variable before the call.

## Call it

`mine.glorp`:

```glorp
import main

def reward():
    main.add_score(500)
    extra:UInt16 = main.get_bonus()
    main.add_score(extra)
    main.bonus = 0
```

`call.yaml` runs it in place of `tick`, which has free space after it:

```yaml
include: [game.yaml]
bodies:
    -   file: mine.glorp
patches:
    -   name: reward each tick
        what: main::tick
        to: mine::reward
```

```powershell
glorp apply call.yaml -g game.sfc -o out_call
```

```text
applied: call: reward each tick (usa), in free space graded certain
wrote out_call
```

Glorp takes your word for `args`, `returns` and the widths. If they are wrong, the build succeeds and the game does not.
