---
description: Use the PlayStation's registers, register bits and kinds of RAM from portable code.
---

# Use the platform's data

Glorp's description of the PlayStation has the hardware registers, constants for some of their bits, and its kinds of RAM. [Portable code](../../reference/language/portable.md) can use all three.

| You want | Write |
| --- | --- |
| a register | its name in lowercase, such as `i_stat` or `gp0`. No include |
| a register bit | a constant from `psx.bits`, after including `glorp:psx/map.yaml` |
| a variable in a kind of RAM | `Annotated(type, "kind")`, with `scratchpad`, `user_ram`, `main_ram` or `kernel_ram` |

`psx.bits` names the bits of `i_stat` and `i_mask` (`INTERRUPT_`), a DMA channel's control (`CHCR_`), the DMA channel numbers (`DMA_`) and the GPU's status (`GPUSTAT_`). The sound unit's and the timers' bits have no names.

## Example

`data.yaml` builds on [Lift a variable](lift-variable.md). The platform knows where the scratchpad is, not whether the game uses it. You say which part is free, with `ram: true`.

```yaml
include: [glorp:psx/map.yaml, game.yaml]
meta:
    regions:
        scratchpad:
            free:
                -   {start: 0x1F800000, end: 0x1F800100, ram: true,
                    grade: certain, evidence: the game does not use it}
bodies:
    -   file: data.glorp
patches:
    -   name: use the machine
        what: main::take_third
        to: data::take_third
```

`data.glorp`:

```glorp
from psx.bits import INTERRUPT_DMA, INTERRUPT_VBLANK

seen:Annotated(UInt32, "scratchpad") = 0

def take_third():
    start_variables()
    i_mask = INTERRUPT_VBLANK | INTERRUPT_DMA
    seen = i_stat
```

```powershell
glorp apply data.yaml -g GAME.EXE -o out
```

```text
applied: data: use the machine (usa), in free space graded certain
wrote out
```

`start_variables()` sets `seen` each time it runs. The example changes which interrupts the game gets, so take it as a sketch of the syntax and not as a patch to ship.

Every register is listed by `glorp list game.yaml`, under `variables`. The values come from the hardware documentation and have not been checked against a console.
