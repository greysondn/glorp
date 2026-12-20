---
description: What is built, milestone by milestone.
---

# Status

Every milestone is tested on made-up games, on [traces](../why/legal-line.md) of the processors. None has been run on an emulator or a console.

| Milestone | What it gave | State |
| --- | --- | --- |
| M0, M1 | the front end: nodes, parser and printer for the machine level | done |
| M2 | MIPS I: decode, encode, layout | done |
| M3 | maps, patching and the command | done on the trace |
| M4 | the portable level, lowered to MIPS I | done |
| M5 | the 65816 and the Super NES | done |
| M5a | one graph of known code, the coverage gate | done |
| M5b | `site` changes | done |
| M5c | two images in a project, HiROM, building from Python | done |
| M6 | moving code and data, and repointing to it | done for the 65816 |
| M6b | a whole transplant from one cartridge to another | done |
| M6c | SPC700, and `snesai`'s loader and sound drivers as glorp source | done, to the bytes asar builds |
| M7 | translating 6502 and SM83 to the 65816, with sound | in progress: both are translated and run on the trace |
| M8 | structs and doc comments | built, as classes. Doc comments on map entries are not |

## Left in M7

- A translated Game Boy program has to fit in one bank.
- A translated Game Boy game gets no vertical blank interrupt of its own: that needs `ei`, `di`, `halt`, `reti` and `push af`.
- The NES runtime's gaps are under [known limits](known-bugs.md#nes-on-the-super-nes).

## Rebuild old output

A Super NES folder built before M5a (2026-12-16) may have had a real jump dismissed. Rebuild it from the originals.
