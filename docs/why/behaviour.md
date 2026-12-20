---
description: Translated code behaves as the original did.
---

# Behaviour and timing

## Behaviour must stay the same

**Decided, as the governing rule.** The *consistency principle*: the same
game must behave the same way, quirks included. Players expect and use the
glitches, priorities, lockouts and frame tricks of a game they know, and on a
SNES-to-SNES hack they will notice a change. A reimplemented function may be
cleaner, but it may not change what a player can do.

The test that follows from it: a recorded run of inputs (a tool-assisted
recording) played against the original and the patched ROM should keep the
game's observable state in step, frame by frame. The comparison is of memory
the project already knows the meaning of, not pixels. It is a *diagnostic*,
not a promise for every function: demanding exact parity on everything is
more than the project needs, and the expensive cases are where players
genuinely depend on timing. Until an emulator may run, the comparison is
made between traces of the original and the changed code, on made-up games
(see "Testing without an emulator").

Two things break that parity even for a perfectly faithful translation, and
both come from being *faster*:

- **Random numbers driven by timing.** Many games advance their generator
  once per idle-loop pass, or read a frame counter at input time. A routine
  with the same result but a different number of passes changes every later
  random draw.
- **Lag frames.** When the original does more than fits in one frame, the
  game visibly stalls a frame. Players and recordings rely on exactly where
  that happens. Faster code removes the lag and desynchronises everything
  after it.

**Decided: timing is an aim and not a guarantee.** No promise of timing
parity can be kept in practice, so none is made. The reasoning is:

- translation loses cycles, and replacing hot functions with optimized ones
  wins more back than it loses, which has held in practice;
- where that leaves time over, *eat cycles* to stay with the original. That
  is preferred to not optimising, and to re-creating each glitch by hand.

A function's **timing contract** is the cycle count that the rest of the
machine can observe: a target to aim at, taken from the original's budget.
Missing it is reported and is not an error. It can be missed with everything
done right, as a slower routine has nothing to eat and a routine's cycles
depend on its path.

**Open:** over what span the surplus is eaten. If every function waits out
its own difference, the gains of the fast ones can never pay for the slow
ones, which is the bet above. The leaning is to pad over a span between two
points that synchronise (a frame, up to the wait for vertical blank), and by
the function only where it is annotated. Padding also changes lengths, and
so which branch forms are chosen, so it must be settled with layout.

The simple contract is one total. A function that touches the picture or sound
hardware at a particular point *inside* its body (a split of the screen on one
scanline, a write timed to the horizontal blank) has also to hit those same
points, so its contract carries a list of **checkpoints**: cycle offsets at
which an externally visible write must land. That is a real limit on how freely
such a function can be restructured, and which functions have it is mechanical
to find: a write to a picture or sound register anywhere but the end.

**Open:** exactly how the padding is emitted (a wait loop, no-ops, a timer
read), and how a checkpoint list is verified. The recorded-run comparison is
the natural check that a list is complete: a divergence that survives an honoured
contract means a checkpoint was missed.

## Hardware the translated code talks to

**Decided in principle, not built.** Do not model a device's *behaviour* by
hand. Game quirks (a game that ignores left and right together, one that
prefers a direction, one that has a bug) are in the game's own code, which
reads some bits and branches. Carry that code across through the normal
pipeline and the quirk comes along unchanged. What has to be right is only
that the code reads *the same bits it read on the original*. So the work is
at the register boundary, and the register annotation kind above exists for it.

- NES to SNES joypad access is nearly literal: the SNES port descends from
  the NES one, and uses the same latch-then-clock protocol.
- Game Boy to SNES needs a small shim. The Game Boy selects a group (pad or
  buttons) by a write and reads four bits back, where the SNES shifts bits out
  serially. The shim presents the Game Boy's register to the translated code,
  backed by the SNES pad. The game's own logic above it is not touched.
- Code that drives the pins by hand, with its own timing, is not covered by a
  shim. Mark it with the timing annotation and deal with it one game at a time.

**Wanted: an object-oriented face on the new code.** Object orientation is
the preferred way to *write* glorp's own code, and it fits. The line is where
it sits. A clean `Joypad` that the new code (a stage loader, say) calls is
fine, so long as it holds no game-specific logic and *wraps* the translated
routines. It must not *replace* them by re-deriving a quirk in a class. The
translated routine underneath stays opaque and is never tidied, because
tidying it silently decides that an original quirk was a mistake.

**Open:** whether register shims are kept as a registry keyed by
(source, target) pair, like the operations, or are one-off code. And
whether one shim exists per game, or a small set of parameterised quirks. The
first is faithful by construction. The second is neater but needs each game
proved to fit. No decision; this is still being explored.
