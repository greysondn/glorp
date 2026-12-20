---
description: The project file, its addresses, images and names.
---

# Projects and images

## A project

The project is the data file the command is given, with everything it includes.

```yaml
include:
    - game.yaml
sources:
    - src                      # where modules are found
bodies:
    -   file: src/better.glorp
```

- Paths are from the file they are written in. What is included is read first,
  and once. A name defined twice is an error.
- An include that starts `glorp:` names a file that ships with glorp, in its
  `runtime` folder, such as `glorp:nes_snes/map.yaml`. That folder is always a
  source root.
- A file of bodies ends in `.glorp` and is a module, named by its path under
  its source root: `src/nes/apu_tables.glorp` is `nes.apu_tables`. A file under
  no root, or one module name under two roots, is an error.
- Without `sources`, the roots are the folders of the files that name bodies.
- `bodies` names the modules a build starts from. What they import comes with
  them.

## Addresses in a file

Write an address as a disassembler or an emulator shows it. Most entries need
nothing more. An entry adds `space` (or its older spelling, `domain`) when the
address is not on the main bus, and `bank` when it is in an overlay or a
switched bank. [Why logical addresses?](../../why/addresses.md)

Banks are declared in `meta`. An address where overlays load has to say its
bank.

```yaml
meta:
    banks:
        -   name: title
            start: 0x80100000
            end: 0x80104000
            loaded_from:
                space: OVERLAY.BIN
                start: 0x20000
```

## Images

A project names images when it has more than one cartridge or executable with
the same addresses, such as a source copied from and a target built into. Each
image is a bank of its own, and its name is what an address says as `bank:`.

```yaml
meta:
    platform: snes
    versions:
        usa:
            files:
                main: "0123456789abcdef0123456789abcdef01234567"
    images:
        -   name: source
            file: main                # a file's key in versions
        -   name: target
            made: {size: 0x400000, fill: 0xFF, layout: HiROM}
```

| Key | Meaning |
|---|---|
| `name` | the image's name |
| `file` | the file of the release it is |
| `made` | an image built from nothing: `size` bytes of `fill` (0 if not said), wired as `layout`, with a `header` if asked |
| `platform` | the machine its file is for, when that is not the build's |

An image has `file` or `made`, not both.

- `layout` is `HiROM` or `LoROM` on the Super NES, and `ram` for a `snes_apu`
  image, which is sound RAM of at most 64 KB. A file's header says its own
  layout.
- `header` writes a Super NES cartridge header into the image, with its
  checksum over the finished bytes. Its keys are `title` (required), `region`,
  `sram`, `version` and `fast`
  ([Start a game](../../how/snes/start-game.md#3-build)). A build that puts
  anything over the header fails. Without it the image has vectors only.
- Each image's addresses are read with its own layout, so `0x008000` is
  `0x808000` in a LoROM image and `0xC08000` in a HiROM one.
- An address where an image loads has to say `bank:`. RAM says no image.
- Free space in a made image is declared in the map like any other.
- The command writes a made image into the output folder, named for the image
  ([A new image](../../how/apply.md#a-new-image)). A
  [build from Python](../python.md) returns what was written into it.
- A release with no files (`versions: {built: {files: {}}}`) is all made
  images, and needs no file from anyone.

## Images of another machine

An image with its own `platform` is a source to read and translate. Its data
may be named and copied into the target. Its functions can only be `use`d, as
it is never patched where it is. Its code is followed with its own processor,
from the header's entries, the functions and the jump tables.

```yaml
meta:
    platform: snes
    versions:
        usa:
            files:
                sound: "0123456789abcdef0123456789abcdef01234567"
    images:
        -   name: sound
            file: sound
            platform: snes_apu
        -   name: target
            made: {size: 0x10000, fill: 0xFF, layout: HiROM}
```

An image's platform is `psx`, `snes`, `snes_apu`, `nes` or `gb`. The last two
are only ever sources.

| Platform | Addresses and banks |
|---|---|
| `nes` | work RAM and the picture registers' mirrors fold into one spelling. Program ROM is at 0x8000, and a 16 KB program shows twice. Only NROM (mapper 0) is read; another board is refused by its number |
| `gb` | a ROM address has a bank, named `image:number`, such as `'game:3'`. Bank 0 shows at 0x0000 to 0x3FFF and the others at 0x4000 to 0x7FFF. From 0x8000 up there is no bank |

On the Game Boy, the entries are 0x0100 and each interrupt vector whose first
byte is not 0xFF. A jump from bank 0 into switched ROM follows the bank in
effect. Glorp keeps track of a bank register written with a plain constant.
Otherwise say it with `entry_state: {rom_bank: 2}` or an `assume` in the code.
With neither, the jump is not followed. An MBC1 board of over 32 banks has a
second bank register that is not followed.

What runs a translated program on the Super NES is on
[Machines](../machines/index.md#game-boy-on-the-super-nes) and
[The NES runtime](../machines/nes-on-snes.md).

## Names from another tool

A file may import plain files of names, one name to a line:

```yaml
imports:
    - api.txt
```

```text
# name          address     image (where an image loads it)
api.hook_slot   0xC10000    target
api.work        0x7E0200
```

A name is written as in source (`api.hook_slot`, or `api::hook_slot`) and is
bound once, like the map's own. Addresses are hex with `0x`.
