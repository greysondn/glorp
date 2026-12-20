---
description: Call a function of a PlayStation game from your own portable code.
---

# Use a game's function

Describe a function in the map, with what it takes and gives back, and portable code calls it by name. Glorp follows the o32 calling convention (arguments in `a0` to `a3` and then on the stack, the result in `v0`), which compiled games normally use. A function that expects something in another register cannot be called this way.

The made-up game has a function at `0x80010440` that adds its two arguments. `use_game.yaml` builds on [Lift a variable](lift-variable.md):

```yaml
include: [game.yaml]
functions:
    -   name: add_two
        namespace: main
        address: 0x80010440
        length: 0x0C
        args:
            -   {name: first, length: 4, format: uint}
            -   {name: second, length: 4, format: uint}
        returns: {length: 4, format: uint}
bodies:
    -   file: use_game.glorp
patches:
    -   name: use the game's own
        what: main::take_third
        to: use_game::take_third
```

`use_game.glorp`:

```glorp
import main

def take_third():
    main.add_life()
    main.best = main.add_two(main.best, UInt32(main.bonus))
```

```powershell
glorp apply use_game.yaml -g GAME.EXE -o out
```

```text
applied: use_game: use the game's own (usa), in free space graded certain
wrote out
```

A function with no `args` is called with none, and one with no `returns` gives no value. The keys are on [Functions and actions](../../reference/files/functions.md). [Why do arguments not say where they go?](../../why/maps-and-bodies.md#why-do-arguments-not-say-where-they-go)

Calling the function you are replacing is refused, as the original is then gone.
