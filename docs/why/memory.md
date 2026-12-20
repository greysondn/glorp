---
description: Maps, traces and how free space is found.
---

# What is known about memory

**Decided as direction, not built.** "Memory, and talking to a live machine"
is about connecting to a running machine. This section is about what glorp
*knows* of a machine's memory. They are different: what is known is a
reverse-engineering record, and live memory is a sparse snapshot.

## The map and the trace

There is one map over RAM, ROM, VRAM, registers and the rest, each in its
address space (see "The one address type"), as regions with their own
properties (writable, reachable at run time, where it is mapped). Bits
become bytes, bytes become types, types become structures, and a location is
tagged with what it is for, whether it is occupied and what it holds, each as
known or unknown. This is the **map**.

Two kinds of fact need keeping apart, because they do not take the same
arguments. A fact about a location (this is the player's health, it is
sixteen bits) is true at every point and belongs in the map. A fact about a
location at a point in execution (here the accumulator is 8 bit, this pointer
resolves there) is different at different points.

- **The trace is a question, not a store.** Given a start with a known state
  and something to find out, it follows the code forward in one pass until it
  can answer, returns the answer, and throws its working state away. What
  survives is the answer.
- **The answer is recorded on the instruction that asked.** An instruction is
  a point in execution, so a fact it needs to be encoded or to choose its form
  holds *there*, and the instruction keeps it. Encoding reads the facts it
  holds and never runs an analysis. This is what "carry each fact forward as
  known or unknown" (see "Reading code") produces and where it is kept.
- **A trace may say it does not know**, and that is a normal answer, never an
  error. At a join, two paths that agree keep the fact and two that disagree
  lose it. A call sets what its convention says it clobbers to unknown.
  Whatever cannot be shown cheaply (a loop it does not iterate, an address it
  cannot resolve, anything through hardware) becomes unknown. **Unknown is
  always safe, and a fact wrongly believed is the only bug.** The trace is not
  an emulator: it does not model stack depth, DMA or interrupts.
- **The trace's scratch state is one named bundle** on the context, which is
  reset whole when a trace ends. It is never a set of loose attributes reset
  one by one, because a forgotten one would carry a fact from one path into
  the next.
- **A trace cannot say a fact is always true.** It follows one path from an
  assumed start. Facts reach the map by being written there by the author,
  from what the traces keep finding. A trace writes only onto instructions. The
  one thing a single observation does establish is existence: seeing an
  address written once proves it is touched (below).

## Occupancy: touched, free, unknown

This is the safety-critical part, for glorp writes into another program's
memory.

- **Touched**: at some point in the life of the program this location is
  read, written or run. One observation proves it, so it can grow
  automatically and never shrinks.
- **Free**: nothing ever touches it. No number of observations proves that.
  Free has to be *established*: by the machine's own layout (regions it never
  uses), by something we did (we moved what was there out), or by proving it
  is unreached. It is a claim we stand behind and never the absence of a
  record.
- **Unknown**: neither. This is most of memory, and it is the safety margin.

Keep touched and free as two explicit sets and never compute free as "not
touched", because that quietly turns everything unexplored into free. **The
injector allocates only from free, never from unknown.**

What a location holds is a separate axis: known or unknown. The two move
independently. A slot can be reserved and its value unknown, or free with its
old value still known.

The "free" in "Entries that may not move, and space that is free" is this
claim. That section says what free permits. This one is how it is earned.

## Evidence from play

On the PlayStation the first source of free space is recorded input: complete
playthroughs of the game replayed in BizHawk with every RAM address watched
for reads, writes and execution. Whatever was never touched is a free
*candidate*. This waits on the long-term goal of testing on an emulator;
until then free space is what the layout and the map say.

That is *not observed touched under this coverage*, which is a confidence
and not a proof. A complete playthrough covers what the game's designers made,
and it will miss code a clean run does not provoke: error and defensive
paths, rare random branches, boundary states, and addresses that depend on
exactly when an interrupt landed. A game whose state combines freely (a
party, a build, an inventory) has writes that only one combination causes, and
finishing the content does not run them all.

So candidates carry a *grade* and not just a yes. The grade is lower near code
of those kinds, whatever the sweep saw. Each injection asks for the grade it
needs: scratch overwritten every frame can take less than a word that must
never change.

Cost is spent in order, cheapest first, each step shrinking the work for the
next:

1. the machine's own layout, which is certain and costs nothing;
2. static reachability: follow what the code can reach. It proves *never* for
   regions nothing refers to, and gives up at indirect jumps and computed
   addresses;
3. the sweep, only over what is left;
4. a check of the few addresses chosen for an injection against the existing
   recordings, which costs almost nothing.

The grades are kept in the map, so confidence once bought is never bought
again.

## Failing loudly

Completeness cannot be reached for a real game, and a large part of the work
is to make what is missed visible, not to remove it. Injected data that can
be verified at run time (a signature, a known value) is guarded, so that a
missed touch stops cleanly and does not corrupt something hours later. The
grade an injection was made at is recorded, so a failure says whether the
risk was priced in or a mistake. This is the same stance as "Building a back
end: on demand, and loudly".
