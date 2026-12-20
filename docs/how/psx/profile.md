---
description: Time a piece of code on the PlayStation with a hardware timer.
---

# Profile code

Glorp has no profiler and does not count MIPS cycles. The PlayStation has three timers, and portable code can read them. Set one going, run the code, and keep what it reads.

Timer 2 counts either the system clock or an eighth of it. The counter is 16 bits, so it wraps after 65536 counts, and writing `timer2_mode` sets it back to 0. A game may be using the timer you pick.

`timing.yaml` builds on [Lift a variable](lift-variable.md):

```yaml
include: [game.yaml]
bodies:
    -   file: timing.glorp
patches:
    -   name: time add_life
        what: main::take_third
        to: timing::take_third
```

`timing.glorp`:

```glorp
import main

def take_third():
    # 0x0200 counts an eighth of the system clock.
    timer2_mode = 0x0200
    main.add_life()
    main.best = UInt32(timer2_counter)
```

```powershell
glorp apply timing.yaml -g GAME.EXE -o out
```

```text
applied: timing: time add_life (usa), in free space graded certain
wrote out
```

Run it and watch `best`, here `0x80020020`, in a memory viewer. The count includes the call and the reads, and any interrupt in the middle. This has not been run on a console or an emulator.
