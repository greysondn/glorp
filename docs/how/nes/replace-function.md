---
description: Make a Super NES copy of a NES game and replace one of its functions.
---

# Replace a function with your own

Glorp cannot write a NES file. What it can do is make a Super NES copy of a small NES game, and replace a function in that. The result is a Super NES ROM, and your function is in 65816 instructions (the Super NES's processor), not portable code.

The copy needs a game with:

- an NROM cartridge (mapper 0) with a 16 KB program and vertical mirroring;
- nothing that [the NES runtime](../../reference/machines/nes-on-snes.md), the code glorp puts round the program, lists as a limit.

The script below puts in no sound driver, so the copy has no sound. It swaps only hardware accesses in code that glorp can follow.

You need glorp [installed](../install.md) and your own copy of the game. The names, addresses and bytes here are made up.

## 1. Make the copy

`translate.yaml`:

```yaml
include: [glorp:nes_snes/map.yaml]
meta:
    game: made up
    platform: snes
    versions:
        usa:
            files:
                main: "b78d096a5fe5fed298ae89a6d61b06005d0cba8c"
    images:
        -   name: game
            file: main
            platform: nes
        -   name: rom
            made: {size: 0x20000, fill: 0, layout: HiROM}
```

`translate.py`:

```python
"""
Make a Super NES copy of an NROM game with a 16 KB program.

    python translate.py translate.yaml game.nes translated.sfc
"""

import pathlib
import sys

from glorp.address import AddressRange
from glorp.analysis import Analysis
from glorp.nes import header, shims, tiles

map_path, nes_path, out_path = sys.argv[1:4]
rom = pathlib.Path(nes_path).read_bytes()
about, program, pictures = header.split_image(rom)
if len(program) != 0x4000 or about["mirroring"] != header.Mirroring.VERTICAL:
    raise SystemExit("a 16 KB program with vertical mirroring is wanted")
analysis = Analysis(pathlib.Path(map_path), [rom])
project = analysis.project
cpu = project.machine_of("game").instruction_set
code = project.source_code("game")

# Each access to hardware becomes a jsr to its shim, three bytes for three.
made = bytearray(program)
done = set()
for start in sorted(code.starts(), key=lambda each: each.offset):
    held = project.original.read(
        AddressRange(start, min(start.offset + 3, 0x10000)),
    )
    node, length = cpu.decode(held, start, code.state_at(start), lambda _: None)
    # A 16 KB program shows at 0x8000 and again at 0xC000.
    place = start.offset % 0x4000
    number = int.from_bytes(held[1:3], "little")
    if length == 3 and place not in done and number in shims.PLACES:
        shim = shims.shim_of(node, shims.PLACES[number])
        if shim is None:
            raise SystemExit(f"no shim for {node.mnemonic} at {start}")
        target = project.symbols[shim].offset & 0xFFFF
        made[place:place + 3] = bytes((0x20, target & 0xFF, target >> 8))
        done.add(place)

# The tiles and the program go where the runtime's map says they are.
image = bytearray(0x20000)
image[0x10000:0x12000] = tiles.background(pictures)
image[0x12000:0x16000] = tiles.sprites(pictures)
image[0x1C000:0x20000] = made
# The runtime glorp builds goes round them.
for run in analysis.build()["rom"]:
    image[run.offset:run.offset + len(run.data)] = run.data

pathlib.Path(out_path).write_bytes(image)
print(f"wrote {out_path}: {len(done)} hardware accesses replaced")
print(f"followed everything: {code.is_whole()}")
```

```powershell
python translate.py translate.yaml game.nes translated.sfc
```

```text
wrote translated.sfc: 1 hardware accesses replaced
followed everything: True
```

If it says `False`, some code was not followed, and any hardware access there was not replaced.

## 2. Name the function

The copy is an ordinary Super NES ROM, so it gets its own map. A function at NES address `n` is at `0xC1C000 + (n & 0x3FFF)`, and work RAM keeps its addresses. Take the checksum with:

```powershell
(Get-FileHash -Algorithm SHA1 translated.sfc).Hash.ToLower()
```

`mod.yaml`:

```yaml
meta:
    game: made up, translated
    platform: snes
    versions:
        usa:
            files:
                main: "65c4932b746c882ad58ebc64dde85f33b1949679"
sources:
    - .
variables:
    -   {name: lives, namespace: main, address: 0x0010, length: 1, format: uint}
functions:
    -   {name: add_life, namespace: main, address: 0xC1C020, length: 0x10, convention: jsr}
annotations:
    -   {address: 0xC1C020, kind: entry_state, state: {e: 1, m: 1, x: 1, db: 1}}
bodies:
    -   file: two_lives.glorp
patches:
    -   name: two lives at a time
        what: main::add_life
        to: two_lives::add_life
```

The annotation says how the program runs: in the 65816's emulation mode, with data bank 1.

To read the function first:

```powershell
glorp decode mod.yaml main::add_life -g translated.sfc
```

## 3. Write the body

`two_lives.glorp`:

```glorp
import main

def add_life():
    asm.lda(absolute(main.lives))
    asm.clc()
    asm.adc(imm8(2))
    asm.cmp(imm8(9))
    asm.bcc(relative(store))
    asm.lda(imm8(9))
    label store
    asm.sta(absolute(main.lives))
    asm.rts()
```

## 4. Build

```powershell
glorp apply mod.yaml -g translated.sfc -o out
```

```text
applied: mod: two lives at a time (usa)
wrote out
```

Run `out\translated.sfc` in an emulator to see that it behaves.

## When it says no

The body has to fit where the old one was. One `nop` more than the above gives:

```text
glorp: error: mod: two lives at a time: two_lives.add_life is 17 bytes and there is room for 16, so it is 1 bytes short. Room is the function and what is free directly after it, graded unreached or surer
```

A portable body in `two_lives.glorp` is refused, because the program runs in emulation mode:

```text
glorp: error: mod.yaml, patches 1 (two lives at a time): two_lives.add_life is entered in emulation, where lowered code cannot have words
```

Do not drop the annotation to get past this. Glorp then builds for the processor's other mode, and the bytes do not mean the same thing in this one.
