---
description: Why patches, actions and builds work the way they do.
---

# Actions and patches

The rules themselves are in [Functions and actions](../reference/files/functions.md)
and [Patches](../reference/files/patches.md).

## Why does replace stay in place?

A body that does not fit is an error, not a cue to move things. Moving a
function means finding and fixing everything that refers to it, which is the
expensive part, and putting a body where the old one was needs none of it. A
[move](../reference/files/patches.md#moves) is something you ask for.

## Why is the rest of a replaced function filled with a trap?

So that running into it stops at once. A no-op would slide silently into
whatever follows. On MIPS zero is a no-op, so zeros will not do.

## Why does copy do nothing but copy?

A copy is where other work starts: turning the bytes into glorp, repointing
what refers to them, or building them again. Those are things done to a copy,
not part of making one.

## Why does a site name instructions and not bytes?

On the 65816 an instruction's length depends on the processor's state, so the
same bytes read differently. The site says the state and the instructions, and
a missing state is asked for instead of guessed. It also keeps the game's bytes
out of the project.

## Why is it called a site and not a patch?

A patch is already a thing of a different size: what, to what and when. A site
is one kind of what.

## Why is an entry fixed unless it says otherwise?

A wrongly fixed entry fails at once, with "does not fit". A wrongly moved one
fails later and quietly. On the PlayStation, main RAM is shared with a loader
that glorp does not see, which expects streamed code at fixed addresses, and
moving an entry there breaks the game far from the cause.

"Fixed" and "free" are separate facts: a function can have an entry that must
stay and a body that may be laid out anywhere.

## Why is a file known by its SHA-1?

Its name can be anything, and game databases publish SHA-1s. There is no way
past a file that matches no release, as every address rests on it. For the same
reason every entry says its release when there is more than one, so that an
address never carries from one release to another silently.

## Why is there no binary patch format?

A difference of bytes can carry the game's own code, which `original` values
and copied ranges put there. What is shared is the project, which holds none of
the game. What is built is a copy of your files, which stays on your machine,
and the original is never written to.

## Why may a patch not write over an earlier one?

So that two patches never fight without saying so. It is a flag on each patch,
`overwrite: true`, and not a rule for copies alone, so that a project can
always say it means to write over something.

## Why are functions checked again after each patch?

A new neighbour can break a rule about how instructions may follow one another.

## Why does a free stretch with no grade count as doubtful?

So that leaving the grade out can never make space safer.

## Why are guards and conditions separate?

A guard is a standing rule of the memory itself. A condition is part of one
action. Conditions sit on patches because some writes are only wanted at certain
times or after the player holds an item, which is how Archipelago works.

## Why is an unknown condition shape an error?

Reading it as "always" would write when it should not. `type:always` without the
space is a plain string in YAML, and an unchecked reader would let it through.
