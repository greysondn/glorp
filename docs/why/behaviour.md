---
description: Why changed code should behave as the original did.
---

# Behaviour and timing

## Why keep a game's quirks?

Players expect and use the glitches, priorities, lockouts and frame tricks of a game they know, and they notice a change. A rewritten function may be cleaner, but it may not change what a player can do.

## Why can faster code break a game?

- Many games advance their random number generator once per idle-loop pass, or read a frame counter at input time. A faster routine changes every later draw.
- When the original does more than fits in a frame, the game visibly stalls a frame. Players and recorded runs rely on exactly where that happens.

## Why is timing not guaranteed?

No promise of timing parity can be kept in practice. A slower routine has no time to give back, and a routine's cycles depend on its path. Translation loses cycles and optimized hot functions win more back than that, so timing is something to aim at. [Translation](../internals/translation.md) reports the cycles of each run it replaces.

## Why is a device's quirk not modelled by hand?

The quirk is in the game's own code, which reads some bits and branches. Carry that code across and the quirk comes with it. All that has to be right is that the code reads the same bits it read on the original, so the work is at the register boundary, in shims. For the same reason a translated routine is not tidied: tidying it silently decides that a quirk was a mistake.
