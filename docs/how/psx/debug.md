---
description: What helps when a PlayStation patch does not work.
---

# Debug code

Glorp has no debugger. Run the built file in an emulator that has one. Glorp helps you find what to look at.

## Check before building

`--dry-run` does everything but write, and reports the same errors, such as a [load delay or other hazard](replace-function.md#hazards) in `asm`.

```powershell
glorp apply rebuild.yaml -g GAME.EXE --dry-run
```

```text
applied: rebuild: rebuilt add_life (usa), in free space graded certain
dry run: nothing was written
```

`rebuild.yaml` is from [Lift a function](lift-function.md). `glorp status out` says what was done to a built folder.

## Leave a trace

Store a number in a variable you know is unused, at each point you want to see passed, and watch it in the emulator.

## Change a running game

`glorp.psx.live` can write new bytes into a running game from Python. It needs a stub patched into the game and a connection to your emulator that you write, as glorp ships none. It has not been run on a console or an emulator. See [Writing to a running PlayStation](../../internals/live-writes.md#writing-to-a-running-playstation).
