---
description: Run a build from a script, with values of your own.
---

# Building from Python

**Built (M5c, 2026-12-16; the design delegated, for `snesai`).**
`glorp.analysis.Analysis` is the supported way in for another program. It
reads a project once, from files or from their text held in memory, against
the game's files given as bytes, and its `build` may be called many times,
each with values that are laid over the project's `settings`. A build starts
from the originals each time and gives back what it wrote into each file as
runs of `(offset, bytes)`, by the image's name or the file's key, and never
a folder. The runs are every byte written, the same as before or not, so
that they can be laid over another build of the same file.

What is learned of the originals is kept between builds: the graph of known
code and the coverage gate's verdict, which depend only on the originals
and the map. A write keeps the graph when it touches no known instruction
and changes no known entry (a jump table, a header vector), because the
walk is decided by the bytes it decoded and where it started. So a build
follows again only what its own writes change. A patch that copies a range
into free space changes no code and follows nothing again.

A build may also be given bytes by name, which a `write` patch puts into
free space (built M6b, for `snesai`'s stages): the bytes belong to the
caller, not the project, so one analysis builds one stage after another.
Writing over what an earlier patch wrote, as sites in a copied bank do,
is refused unless that patch says `overwrite: true`. The owner chose a
flag on the patch over a rule for copies alone, so that a project can
always say it means to write aggressively.

The command line writes a made image into its folder, named for the image
with the machine's ending (built M7a, 2026-12-16). The receipt says its
size and fill and not its bytes, which are the build's.
