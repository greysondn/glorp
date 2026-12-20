---
description: A repointing transpiler for classic game data.
---

# Glorp

Glorp reads, rewrites and relocates the code and data of classic games. You describe where things are in a game, write what you want done in a language that reads like Python, and glorp builds patched copies from your own files.

```glorp
def add_points(points:UInt16):
    total:UInt16 = score + points

    if (total > 9999):
        total = 9999

    score = total
```

Glorp never carries a game's code. A project says where things are, and the bytes come from your copy when it runs.

## What it can do today

- Patch files taken off a disc, or a LoROM or HiROM cartridge's image, or build a new image.
- Decode a function of a game into text you can edit.
- Lower portable code to MIPS I (PlayStation) and the 65816 (Super NES).
- Read the NES, Super NES and Game Boy's headers, memory maps, registers and tiles.

It does not talk to a running game, and it does not put files back on a disc. It is before 1.0 and not yet open to contributions, which is one way to keep the issue count low.

## Where to go

- [Tutorial](tutorial/index.md): build an image from nothing, with no game needed.
- [How](how/index.md): steps for particular jobs.
- [Why](why/index.md): what it is for and why it works as it does.
- [Reference](reference/index.md): the command, the language and the files.
- [API](api/glorp.md): every module, class and function, generated from the code.
- [Limits](reference/limits.md): what is broken or refused.
- [Ideas](ideas.md): what is not built.
