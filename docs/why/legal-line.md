---
description: What glorp may hold of a game, and why nothing needs an emulator.
---

# The legal line

A glorp project says where something is in a game and how to call it, along with what you wrote. It holds none of the game. When glorp runs it reads your copy, and checksums say that it is the right one.

That makes a project something you can hand to another person. It also means the person needs the game, which was the idea.

The rule reaches further than bytes: a checksum of four bytes turns back into the four bytes in no time, so short stretches get none.

## The rule

Glorp must never carry a game's original code. What is shared is a
*description* of where something is and how to call it, plus patches and
bodies the user wrote. The game comes from the user's own copy at run time.
So a function the game owns is always a location and a contract, never
embedded bytes. Anything that records original bytes stays on the user's
machine.

**Decided exception (2026-12-15): `gbc.memory.OAM_DMA_STUB`.** Those ten
bytes, the widely documented routine that runs the Game Boy's sprite DMA,
stay in the package. The exception is that constant and nothing else.

**Decided: original data is pulled from the user's copy.** Where glorp needs
a game's own bytes (a value to restore, a value to expect before writing, a
stretch to copy), what is shared says where they are, and checksums say that
the user's copy is the right one or find the place in it. The bytes are read
from that copy at run time. This is so that no copyrighted data is involved.

**A checksum of something short is a copy of it**, so it is shared no more
than the bytes are. The CRC-32 of a four byte instruction turns straight back
into the instruction, and a strong hash of three bytes is found by trying
every value in about a second. Both were tried. So:

- a short value never has a checksum of its own. It is a place (an address
  and length, or an offset into a longer stretch that has a checksum);
- a shared checksum covers a stretch far too long to search: the whole
  image, a loaded file, a whole function of some size;
- all the checksums shared over one stretch add up to far fewer bits than
  the stretch holds, as several small ones can be solved together.

**Open:** the least length that may have a checksum.

**Decided (2026-12-16, by the author): no real game data in the work.**
Glorp reads the user's copy when it runs, as above. Building and testing
glorp does not: tests, checks and measurements use made-up games and traces,
and real games' files are not read to try something out. The read-only runs
over real files listed in the handoff were made before this ruling and are
not repeated. The only outside code known to be fine to use is `snesai`'s
own: its loader stub and its sound drivers, which hold no game's code or
data (see "The larger project this serves").

## Testing without an emulator

**Decided (2026-12-16, by the author).** No emulator runs in this project
for the foreseeable future. The traces (`tests/glorp/mips_trace.py`,
`tests/glorp/w65816_trace.py`, and one for each processor added) stand in
for one, and **a test on a trace is good enough to call a milestone done.**
Where this document asks for a recorded run, the same comparison is made
between traces of the original and the changed code, on made-up games.

**Long-term goal:** testing on an emulator. Recorded runs of real play,
a transport to a running game (BizHawk first, SNI for the SNES), and
evidence of free space from play all wait on it. Nothing is designed
around their absence that would have to be undone to add them.
