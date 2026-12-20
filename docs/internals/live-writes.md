---
description: Changing a PlayStation while it runs.
---

# Writing to a running game

`glorp.psx.live` changes a PlayStation's memory while a game runs. It has only run on the tests' trace of a MIPS, never on a console or an emulator. No connection to either ships with glorp: the caller supplies a `Transport`.

A transport reads and writes bytes at an address. It also says whether it can write only if some bytes still hold a value, as one step (`is_atomic`), because not every connection can.

## Writing to a running PlayStation

Anything may be rewritten except code and data in use, so the game is held in a known place while the writing is done. Three facts of the console (from psx-spx) shape how:

- a store does not change the instruction cache, so old code runs until the cache is flushed;
- the kernel's `FlushCache` can hang if an interrupt comes while it runs;
- DMA goes on with interrupts off, so an overlay can change underneath.

`park_source` writes a **parking stub**, a small routine the game calls once a frame from its main loop, never from an interrupt. `write` then does this:

1. the host writes a ticket in the mailbox and waits;
2. the stub turns interrupts off, saves the registers, says where the stack is, echoes the ticket and waits;
3. the host checks that each place holds what it expects (which also checks that the right overlay is loaded) and that nothing on the stack points inside code it will replace;
4. the host writes, reads back, and clears the ticket last;
5. the stub flushes the cache, turns interrupts back on and goes on.

If the game never parks, the host clears the ticket, raises `TimeoutError` and writes nothing. If a write fails, it puts back what was there before letting go. If that fails too, it raises `RuntimeError` and leaves the game parked, as stopped is better than half written.

The stack check cannot see a second thread or an address kept in a variable. Whoever chooses the hook has to. The stub gets in through a patched file or a save state: it cannot safely install itself into a running game.
