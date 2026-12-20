---
description: Variables, maps, registers and the platform of each machine.
---

# Variables and platforms

A variable of your own is declared in source, and glorp chooses its address. A variable of the game you are changing stays in the [variable map](../files/variables.md). [Why two places?](../../why/language-data.md#why-do-my-variables-have-no-address)

## Declarations

```mermaid
railroad-ebnf
title "Declaration"

declaration = name ":" ( type | annotated_type ) [ "=" array_value ] ;
```

See [type](everything-is-a-class.md#types) and [array_value](arrays.md#values).

```glorp
score:UInt16 = 0
lives:UInt8 = 3
table:UInt8[4]

def reset():
    start_variables()

def add():
    bonus:UInt16 = 100
    score = score + bonus
```

| Where | Means |
| --- | --- |
| top of a module | storage in free RAM, for every function |
| portable function | a local, which has to start with a value |
| machine level function, no value | storage that only that function's text names |

A variable of a module may be an integer, `Bool`, `Char`, fixed point, a class, or an array of these. Its type has to be written. Other modules import it like any name. A local of the same name hides it.

### Where it goes

A variable goes in a free stretch of the map marked `ram: true`. Code is never put there, and variables go nowhere else. Only variables that built code names get a place.

### Start values

`start_variables()` sets every module's variables, in the order of the modules' names. Write it in portable code where your program starts. It writes the values out each time it is called.

If a used variable has a start value and no built code calls `start_variables()`, the build fails.

A class variable takes no value, and its fields' defaults are not applied. Assign its fields.

A patch can change a start value without touching the source:

```yaml
patches:
    -   name: more lives
        what: 'main::lives'
        to: 9
```

It takes `name`, `what` and `to` only. A variable of source cannot be named in a patch's `when`.

## Annotations

An annotation is a text recorded about something. Nothing reads them except where this page and [tables](arrays.md#tables-in-the-image) say so. [Why two forms?](../../why/language-data.md#why-are-there-two-ways-to-annotate)

| Form | Goes on |
| --- | --- |
| `Annotated(type, "...", ...)` | a parameter, a result, a field, a local, a constant with a type, a variable |
| `@annotate("...", ...)` | a function, a method, a class |

```glorp
@annotate("hot")
def twice(value:Annotated(UInt8, "left")) -> UInt8:
    return value + value

fast:Annotated(UInt8, "zero_page")
```

On a variable, the words pick its memory. It is placed in a range that provides every word asked for, or the build fails. A range is a kind of the platform's RAM, or a variable map array typed `Annotated(UInt8[n], "...")`.

## Platforms

A platform names its registers, its kinds of RAM and its register bits, so your map does not have to. Include `glorp:<machine>/map.yaml` for the bits.

| Machine | Include | Registers, for example | Kinds of RAM | Bits |
| --- | --- | --- | --- | --- |
| Super NES | `glorp:snes/map.yaml` | `inidisp`, `nmitimen`, `dmap0` | `zero_page`, `stack_page`, `low_ram`, `wram`, `sram` | `snes.bits` |
| Super NES sound | `glorp:snes_apu/map.yaml` | `cpu_io0`, `dsp_address`, `timer0_target` | `zero_page`, `stack_page`, `apu_ram` | `snes_apu.bits` |
| PlayStation | `glorp:psx/map.yaml` | `i_stat`, `gp0`, `spu_control` | `kernel_ram`, `user_ram`, `main_ram`, `scratchpad` | `psx.bits` |
| NES | `glorp:nes/map.yaml` | `ppuctrl`, `oamdma`, `joy1` | `zero_page`, `stack_page`, `cpu_ram`, `prg_ram` | `nes.bits` |
| Game Boy | `glorp:gbc/map.yaml` | `lcdc`, `ie`, `wave_ram` | `sram`, `wram`, `high_ram` | `gbc.bits` |

Glorp reads NES and Game Boy code but does not build programs written for them.

- Registers are the manual's names in lowercase. The Game Boy's `IF` is `interrupt_flags`, since `if` is taken.
- Wider Super NES registers also answer to a stem: `vmadd` is `vmaddl` and `vmaddh`.
- The map wins over the platform. A register whose name or place the map uses is left out.
- A bit is a constant named for its register, as `from snes.bits import NMITIMEN_NMI`.
- The map still says what RAM is free. A variable goes in the part of a kind that a `ram: true` stretch covers.
- `sram` is battery RAM in the cartridge: 8 KB windows on HiROM, 32 KB on LoROM.
- The register and bit values come from each machine's documentation, and have not been checked against hardware.

```glorp
from snes.bits import NMITIMEN_NMI

counter:Annotated(UInt8, "zero_page")

def enable():
    nmitimen = NMITIMEN_NMI
    inidisp = 0x0F
```

## Main

A program of its own for the Super NES is entered through one class named `Main`, which inherits from `SnesEntry`. The map needs to say only what is free.

```glorp
from snes.entry import SnesEntry

frames:UInt16 = 0

class Main(SnesEntry):
    @static
    def emulation_reset():
        start_variables()

    @static
    def native_nmi():
        frames = frames + 1
```

Each static method is named for a vector (where the processor goes on an interrupt or reset), and takes and gives nothing. The vectors are `native_cop`, `native_brk`, `native_abort`, `native_nmi`, `native_irq`, `emulation_cop`, `emulation_abort`, `emulation_nmi`, `emulation_reset` and `emulation_irq`.

- `emulation_reset` is required. The others go to an idle handler if you leave them out.
- `Main` has no fields and no instance methods. Any other name is an error. [Why?](../../why/language-data.md#why-is-a-misspelled-vector-an-error)
- There is one `Main` in a build.
- Before `emulation_reset` runs, the platform enters native mode, sets the stack to the top of the first 8 KB, and zeroes the direct page and data bank. A, X and Y are 16 bits wide. Write it in portable code. If it returns, the processor stops.
- The stack takes `stack_size` bytes there (a setting, `0x200` by default), and no variable is put in them.

A project with no `Main` can point a vector with a [`vector:` patch](../files/patches.md#vectors). A hand written reset calls `start_native()` to do the same setup.

The other machines have no `Main`.

## Super NES library

What `glorp:snes/map.yaml` brings besides registers and bits. Each is in a program only if it is used.

| Module | Names | For |
| --- | --- | --- |
| `snes.entry` | `SnesEntry`, `start_native` | [`Main`](#main) |
| `snes.screen` | `reset_screen`, `blank_screen`, `show_screen`, `reset_registers`, `clear_video_ram`, `clear_colours`, `clear_sprites` | a known picture chip. The clears need the screen off |
| `snes.pad` | `read_pads`, `pad_held`, `pad_pressed` | [the controllers](../../how/snes/joypad.md) |
| `snes.wram` | `set_wram_address` | the 17 bit address of the work RAM port |
| `snes.stack` | `Stack` | [the stack](#the-stack) |

## The stack

`stack_push(type, value)` and `stack_pull(type)` reach the processor's stack. As a statement, `stack_pull` drops the top. MIPS I has no stack instruction and refuses both.

```glorp
def keep() -> UInt16:
    value:UInt16 = 5
    stack_push(UInt16, value)
    value = stack_pull(UInt16)

    return value
```

A block pulls all that it pushes and no more. A `return` or `goto` with a push still on the stack is refused. [Why?](../../why/language-data.md#why-must-a-block-pull-what-it-pushes)

The class `Stack`, from `snes.stack`, has `push_u8`, `pop_u8`, `drop_u8` and the same for `u16` and `u32`, laid out where called.
