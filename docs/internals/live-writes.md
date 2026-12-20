---
description: Changing a PlayStation while it runs.
---

# Writing to a running game

## Memory, and talking to a live machine

**Decided.**

- One reason to want a connection to a running machine is to change its memory
  as it runs, and for that glorp needs a way to take memory in, and to give
  out either what changed or all of it.
- Live memory is *sparse*: addresses and the bytes read there, with the
  ability to compare two snapshots and apply a difference. The byte-by-byte
  model of the whole SNES address space in `snes.ram` is for reasoning about
  code while compiling (what aliases what, what is known). It is the wrong
  tool for a socket and should not be what live patching is built on. Mirrors
  there should be stated as "this range repeats that one" and resolved when
  asked.
- A **transport** is anything that can read and write bytes at an address.
  A cartridge image on disk and a running console are the same thing to the
  code that writes to them, which is what lets the same output path serve
  both.
- Timing and conditions ("only after the player has the item", "only in this
  game state") belong *above* the transport, where patches are applied.

The first two connections:

- **BizHawk**, for the PlayStation, over a socket with a remote-call
  interface. Archipelago's BizHawk connector already does this and is the
  first thing to try. Reusing it avoids writing the protocol again.
- **SNI**, for the SNES, over its own interface.

Each gets a small command-line client so that memory can be read and written
from a terminal.

**The two do not behave alike, and the code must say so.** BizHawk's
connector can write only if some bytes still hold the expected value, in one
step. SNI cannot, so the same "guarded write" there is a read, a compare and
then a write, and something may change in between. A transport says which of
the two it is, and callers that care ask.

The PlayStation is a special case in another way. It runs code out of RAM, so
writing code is possible, and the first need is to alter what is already in
RAM. So the first MIPS back end writes into RAM through a transport, and
rebuilding a disc image is not part of proving the toolchain.

## Writing to a running PlayStation

The rule is the author's: anything may be rewritten except the code and
data that are in use. SNESAI's bootstrap shows the way: **hold execution
in a known place while the writing is done.** A console adds three facts
(psx-spx, "i-Cache" and "FlushCache"):

- a store does not change the instruction cache, so old code goes on
  running until the cache is flushed;
- the kernel's FlushCache can hang if an interrupt comes while it runs;
- DMA goes on with interrupts off, so an overlay can change underneath.

So there is a **parking stub**, a small routine of ours that the game calls
once a frame from its main loop, never from an interrupt:

1. the host writes a ticket in the mailbox and waits;
2. the stub turns interrupts off, saves every register on the stack, says
   where the stack is, echoes the ticket and waits;
3. the host checks that each place holds what it expects (which is also
   the check that the right overlay is loaded) and that nothing on the
   stack points inside code it will replace;
4. the host writes, reads it back, and clears the ticket last;
5. the stub flushes the cache, turns interrupts on and goes on.

If the host gives up before writing, it clears the ticket and nothing has
changed. If a write fails, it puts back what was there before it lets go.
If it cannot, it leaves the game parked and says so, as stopped is better
than half written.

The stack check cannot see a second thread or an address kept in a
variable. Those are for the person who chooses the hook. The stub gets in
through a patched file or a save state. It cannot safely install itself
into a game that is already running.
