---
description: Put your own function where a PlayStation game's function was.
---

# Replace a function

A patch whose `what` is a function and whose `to` is a body writes the body at the function's address, so everything that calls it now runs yours. The body is portable code or MIPS `asm`.

`prize.yaml` builds on [Lift a variable](lift-variable.md):

```yaml
include: [game.yaml]
bodies:
    -   file: prize.glorp
patches:
    -   name: a bigger prize
        what: main::take_third
        to: prize::take_third
```

`prize.glorp`:

```glorp
import main

def take_third():
    bigger_prize()

def bigger_prize():
    if (main.lives < 9):
        main.lives = main.lives + 1
    else:
        main.best = main.best + 1000
```

```powershell
glorp apply prize.yaml -g GAME.EXE -o out
```

```text
applied: prize: place prize.bigger_prize (usa), in free space graded certain
applied: prize: a bigger prize (usa), in free space graded certain
wrote out
```

## Room

The body has the function's own bytes, plus any free space directly after it. A longer one is an error that says how many bytes short it is. [Why does replace not move things?](../../why/actions.md#why-does-replace-stay-in-place)

A portable function that your body calls is placed in any free space, as `bigger_prize` was. So a long replacement can be a short call to a helper. A call that passes nothing still takes 32 bytes. `asm` cannot jump to a helper by name.

## If it says already written

A helper is put in the first free region with room, in the order the map lists them. If that is the space your replacement was about to grow into, the build stops with a message like this one:

```text
glorp: error: clash: clash: psx 0x80010200 to 0x80010288 is already written by clash: place clash.second. To change that, build again from the originals without it, or say overwrite: true on this patch
```

Do not say `overwrite: true`. List first a free region that is not next to the function, and build into a new folder.

## Hazards

MIPS does not wait for a loaded value. Glorp adds the waits to portable code. In `asm` it refuses the mistake and says where the no-op goes:

```text
glorp: error: hz: hz: hz.take_third: load delay: lw at psx 0x80010204, then addiu at psx 0x80010208. Fix: put 1 x asm.sll(reg.zero, reg.zero, 0) right after psx 0x80010204
```
