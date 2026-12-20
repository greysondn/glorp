---
description: Use a machine's registers, bits, RAM kinds and vectors from portable code.
---

# Use the platform's data in portable code

A platform is glorp's description of a machine. [Portable code](../reference/language/portable.md) can use it on the Super NES, and the registers and bits on the PlayStation. It does not build for the other machines.

You need glorp [installed](install.md). The example is a Super NES program of its own, with no game under it.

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
            made: {size: 0x20000, fill: 0, layout: LoROM}
    regions:
        rom:
            free:
                -   {start: 0x808000, end: 0x80F000, bank: rom,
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
| an interrupt or reset vector | a static method of [`Main`](../reference/language/variables-platforms.md#main), named for the vector |

A register of two bytes, such as `vmadd` or `joy1`, is a `UInt16`. Nothing converts by itself, so `value:UInt8 = joy1` is an error. Registers of three bytes, such as `wmadd`, cannot be used from portable code, which has no integer of that size. Write `wmaddl`, `wmaddm` and `wmaddh`.

## 3. Build

```powershell
glorp apply project.yaml -o out
```

The image is `out\rom.sfc`. It has vectors and no cartridge header. [Add a picture](picture.md#6-add-a-header) shows how to give it one.

To see every name the platform brought, list the project. The registers are under `variables`.

```powershell
glorp list project.yaml
```

A variable of your map with the same name or place as a register wins, and the register is left out.

## On the PlayStation

Include `glorp:psx/map.yaml`, and take bits from `psx.bits`. This body replaces a function of a game, so it goes in a project that [maps that function](../reference/files/functions.md) and patches it. Its map also needs a `ram: true` stretch in the scratchpad.

```glorp
from psx.bits import INTERRUPT_DMA, INTERRUPT_VBLANK

seen:Annotated(UInt32, "scratchpad") = 0

def setup():
    start_variables()
    i_mask = INTERRUPT_VBLANK | INTERRUPT_DMA
    seen = i_stat
```

The PlayStation has no `Main` and no vectors to name.

## The other machines

- The Super NES's sound processor has a map too, but portable code is not lowered to it. Write its instructions.
- Glorp does not build programs for the NES or the Game Boy, so their registers and bits are not for portable code.

The full list of what each platform names is under [Platforms](../reference/language/variables-platforms.md#platforms).
