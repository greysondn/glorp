---
description: Why free space is claimed, graded and never assumed.
---

# What is known about memory

Glorp writes into another program's memory, so what it may write over has to be
[claimed](../reference/files/index.md#regions-and-free-space).

## Why is free space never "whatever was not touched"?

That turns everything unexplored into free. One observation proves that a
location is used. No number of observations proves that it is not. Free is a
claim someone stands behind, from the machine's layout, from having moved out
what was there, or from showing that nothing reaches it. The rest is unknown,
and unknown is the safety margin.

## Why is free space graded?

Because evidence is not proof. A complete playthrough covers what the game's
designers made, and misses code that a clean run does not provoke: error paths,
rare random branches, boundary states and timing that depends on an interrupt.
A grade lets each use ask for what it can risk: scratch overwritten every frame
can take less than a word that must never change.

## Why is "unknown" a normal answer when reading code?

Unknown is always safe. A fact wrongly believed is the bug. Where two paths
disagree, or something cannot be shown cheaply, the fact is dropped.

## Why are some facts in the map and others worked out?

A fact about a location, such as "this is the player's health", is true at every
point, so it can be written down once. A fact about a location at a point in the
code, such as the width of the accumulator there, differs from one point to the
next. Following one path from an assumed start cannot show that something is
always true.
