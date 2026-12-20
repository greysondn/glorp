---
description: Use the Super NES's registers, bits, RAM kinds and vectors from portable code.
---

# Use the platform's data in portable code

A platform is glorp's description of a machine. [Portable code](../../reference/language/portable.md) can use the Super NES's registers, bits, kinds of RAM and vectors by name.

You need glorp [installed](../install.md). The example is a Super NES program of its own, with no game under it.

## 1. Include the platform's map

`project.yaml`:

```yaml
include: [glorp:snes/map.yaml]
meta:
    game: made up
    platform: snes
    versions:
        built: {files: {}}
    images:
        -   name: rom
            made:
                size: 0x20000
                fill: 0
                layout: LoROM
                header: {title: MY GAME, sram: 0x2000}
    regions:
        rom:
            free:
                -   {start: 0x808000, end: 0x80FFB0, bank: rom,
                    grade: certain, evidence: made empty}
        wram:
            free:
                -   {start: 0x7E0000, end: 0x7E8000, ram: true,
                    grade: certain, evidence: a program of our own}
        sram:
            free:
                -   {start: 0x700000, end: 0x702000, ram: true,
                    grade: certain, evidence: battery RAM of our own}
bodies:
    -   file: program.glorp
```

The platform knows where its kinds of RAM are. It does not know which parts are free. You still say that, with `ram: true`.

## 2. Use the names

`program.glorp`:

```glorp
from snes.bits import INIDISP_BLANK, JOY_START, NMITIMEN_JOYPAD, NMITIMEN_NMI
from snes.entry import SnesEntry

frames:Annotated(UInt16, "zero_page") = 0
best:Annotated(UInt16, "sram")

class Main(SnesEntry):
    @static
    def emulation_reset():
        start_variables()
        inidisp = INIDISP_BLANK
        vmadd = 0x1000
        nmitimen = NMITIMEN_NMI | NMITIMEN_JOYPAD

        label wait

        if ((joy1 & JOY_START) == 0):
            goto wait

        best = frames

        label stop
        goto stop

    @static
    def native_nmi():
        frames = frames + 1
```

| You want | Write |
| --- | --- |
| a register | its name in lowercase, such as `inidisp`. No import |
| a register bit | a constant from `snes.bits`, such as `NMITIMEN_NMI` |
| a variable in a kind of RAM | `Annotated(type, "kind")`, with `zero_page`, `stack_page`, `low_ram`, `wram` or `sram` |
| an interrupt or reset vector | a static method of [`Main`](../../reference/language/variables-platforms.md#main), named for the vector |

A register of two bytes, such as `vmadd` or `joy1`, is a `UInt16`. Nothing converts by itself, so `value:UInt8 = joy1` is an error. Two registers are three bytes, `wmadd` and `mpy`, and portable code has no integer of that size. Use their bytes: `wmaddl`, `wmaddm` and `wmaddh`, or `mpyl`, `mpym` and `mpyh`.

For the work RAM port, `snes.wram` sets the address for you:

```glorp
from snes.wram import set_wram_address

def fill_start():
    # 0x1F000 is 0x7FF000.
    set_wram_address(0x1F000)
    wmdata = 1
    wmdata = 2
```

## 3. Build

```powershell
glorp apply project.yaml -o out
```

The image is `out\rom.sfc`, with its vectors and [cartridge header](start-game.md#3-build). `sram: 0x2000` there says the cartridge has the 8 KB that `best` is kept in.

To see every name the platform brought, list the project. The registers are under `variables`.

```powershell
glorp list project.yaml
```

A variable of your map with the same name or place as a register wins, and the register is left out.

## The sound processor

The Super NES's sound processor has a map too, `glorp:snes_apu/map.yaml`, but portable code is not lowered to it. Write its instructions.

The full list of what each platform names is under [Platforms](../../reference/language/variables-platforms.md#platforms).
