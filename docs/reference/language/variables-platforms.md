---
description: Variables, maps, registers and the platform of each machine.
---

# Variables and platforms

Written down as they were agreed, a nibble at a time. Source variables are
and annotations are built (below); the platform map is not.

**Decided.**

- A variable **we own** is declared in source and its address is chosen at
  build time. It does not go in a map.
- A variable **we do not own** stays in a map: the map is where the original's
  facts are kept.
- **A platform needs a map of its own** (the SNES, for example): its
  registers, RAM ranges, vectors and the like are facts about a machine we do
  not own.
- Fixed addresses belong to the platform map and must be **writable**. The
  author thinks today they are implied to be read-only and need an
  `overwrite` flag. For platform vectors there should be a special set in the
  map that permits injecting a hook address. **Not checked:** whether this
  exists today; the author believes it does not.
- Distinct RAM ranges are needed (zero page and the like). The author and
  the assistant may not agree on how they are structured; that is open.
  **Preferred way to hint a range:** a decorator on the thing, like a tag on
  a Python method. The same mechanism carries any metadata that matters in
  some places and not others.

**Own code needs no address: built 2026-12-19.** Free space and a placer were
already there; the last fixed address a program of its own had to name was
where the processor enters it. A `vector:` patch ([Vectors](../files/patches.md#vectors))
points an interrupt vector at a body, which is placed in free space the vector
reaches, ends in `rti`, and cannot be called. A made image that owns its
vectors needs the map for free space only, then, apart from the registers and
RAM it names (the platform map, not built). Placed code is always called by
`jsl`; calling by `jsr` where both are in one bank is not done.

**The SNES's registers are the platform's: built 2026-12-19.** Every program
for the SNES may name the picture chip's, the sound ports', the work RAM
port's, the CPU's and each DMA channel's registers without a map: by the
manual's name in lowercase (`inidisp`, `bg1hofs`, `mdmaen`, `dmap0`), one
byte each, and the wider ones also by their stem as one word (`vmadd` is
`vmaddl` and `vmaddh`, `joy1`, `a1t0`, `das0`; `wmadd` and `mpy` are three
bytes). The map is surer than the platform: a register whose name or place a
variable or function of the map uses is left out, so a map may give one
another width (snesai's `dmap0` is the control byte and the register it goes
to, as one word).

**The SNES's RAM ranges and register bits: built 2026-12-19.** The machine's
work RAM is of kinds, which a variable asks for by annotation, as before
(`x:Annotated(UInt8, "zero_page")`): `zero_page` (the first 256 bytes, which the
direct page at zero reaches by an 8 bit address), `stack_page` (0x0100 to
0x01FF, where emulation mode keeps the stack), `low_ram` (the first 8 KB, which
every system bank shows, so a 16 bit address reaches it whatever the data bank
is) and `wram` (all 128 KB). A range gives every word of the kinds it is in, so
a variable that asks for `low_ram` may land in the zero page. These are facts
of the machine, and the map still says what is free: a variable is put in the
part of a range that a `ram: true` stretch covers, and is refused when that is
nothing. A map's own annotated array is still a range of its own, wholly. Where
two kinds of range cover the same bytes no two variables share one. The bits of
the registers are constants in a module of the library, `snes.bits`
(`from snes.bits import NMITIMEN_NMI`), named for the register, an underscore
and the bit; the joypad's buttons are `JOY_A` and the rest, and the DMA
channels' bits `DMA_CHANNEL_0` to `_7`. A project includes
`glorp:snes/map.yaml` to have them and `SnesEntry`.

**Battery RAM and the stack: built 2026-12-19.** `sram` is a kind of range too:
where the layout shows the cartridge's battery RAM, which is 8 KB at 0x6000 of
each bank 0x20 to 0x3F on HiROM and 32 KB at 0x0000 of each bank 0x70 to 0x7D
on LoROM. How much a cartridge has, and so how much is free, is the map's to
say, as with all RAM; a variable is put in one window, so is at most 8 KB or
32 KB. A program that has a `Main` has the stack: the top of the first 8 KB,
`stack_size` bytes of it (a setting, 0x200 unless it says), is taken out of
the free RAM, so no variable is put in it. The platform starts the machine:
the reset vector of a `Main` enters `snes.entry.start_up`, which goes to native
mode with the stack at `STACK_TOP` and the direct page and the data bank at
zero, and A, X and Y 16-bit (`start_native()`, an inline for a hand written
entry), then runs the
`Main.emulation_reset` that is copied over `reset_game`; so that reset is
portable code, and a machine level one is refused. If it returns, the processor
stops. A vector may now enter a body written at the machine
level, which is placed too; and a body that machine code names in an operand
(`asm.jsl(long(game))`) is placed when a vector reaches it, as one that a
portable body calls is.

**The stack: built 2026-12-19.** The processor's stack is reached by two
words of the language, written like `load` and `store` with the type first:
`stack_push(UInt16, value)` and `stack_pull(UInt16)`, which as a statement drops
the top. The library class `Stack` (`from snes.stack import Stack`, in
`glorp:snes/map.yaml`) is a static `@inline` method of each, laid out where it
is called: `Stack.push_u16(x)`, `Stack.pop_u16(x)` (which is
`x = stack_pull(UInt16)`) and `Stack.drop_u16()`, for `u8`, `u16` and `u32`.
There is one for each width because a static method is not chosen by what it
is given, and a pull is given what it is pulled into because an inline is
laid out as statements, so has no value to give back; `stack_pull` itself is a
value, `x = stack_pull(UInt16) + 1`. The 65816 lowers them as `pha` and `pla`
(a byte with `m` set, a long as two words, the high one pushed first). The
frame is read from the stack pointer, so what is pushed is added to every
slot as it is (what lowering did already for its own pushes). **A block pulls
all that it pushes and only that:** the push and its pull are in one block,
and a `return` or `goto` after a push that is not pulled is refused, as what is
left would be taken for the caller's address. The processors that have one
raise `pha` and `pla` back (the 65816 at the width `m` says, the 6502 a byte)
where the push and pull pair up in a block; a function that does not is left
as the instructions. MIPS I has no stack instruction, and refuses it with
that reason. The Game Boy's `push` and `pop` of register pairs, the SPC700's
`push a`, and `phx`, `phy`, `phb` and `php` are not raised. A `Stack` of
signed types, and a pull that is a value of an inline, are not built.

**The other platforms: built 2026-12-19.** The same three things (registers
named with no map, kinds of RAM to ask for by annotation, bits as constants in a
library module) for each machine, by the machine's own manual:

| Machine | Registers (lowercase) | Kinds of RAM | Bits |
|---|---|---|---|
| NES (read) | `ppuctrl`, `oamdma`, `joy1`, `sq1_vol` | `zero_page`, `stack_page`, `cpu_ram`, `prg_ram` | `nes.bits` |
| Game Boy (read) | `lcdc`, `ie`, `interrupt_flags` (for `IF`, a word of the language), `wave_ram` | `sram`, `wram`, `high_ram` | `gbc.bits` |
| PlayStation | `i_stat`, `gp0`, `dma_gpu_chcr`, `timer1_mode`, `voice3_rate`, `spu_control` | `kernel_ram`, `user_ram`, `main_ram`, `scratchpad` | `psx.bits` |
| SNES sound | `cpu_io0`, `control`, `dsp_address`, `timer0_target` | `zero_page`, `stack_page`, `apu_ram` | `snes_apu.bits` |

The NES and the Game Boy are machines that code is read from and nothing is
built for, so their names are for reading and for the map; they have no `Main`.
The PlayStation has no made image yet, so no `Main` either: a program for it is
bodies over an executable's functions, and its variables are put in the RAM the
map says is free, in the kind they ask for. The sound processor has no vectors:
its entry is where the main processor starts it, so there is no `Main`. Its
DSP registers are reached through `dsp_address` and `dsp_data`, so
`snes_apu.bits` holds their numbers as constants and they are not variables. A
machine that is an image of another build (the sound processor's RAM in a SNES
build) has its registers in that image, and a project that is for the sound
processor alone has them in its one image. A project includes
`glorp:nes/map.yaml`, `glorp:gbc/map.yaml`, `glorp:psx/map.yaml` or
`glorp:snes_apu/map.yaml` for the bits. The values are from each machine's
documentation and were not checked against a cartridge or a disc.

Not built: a register's bits as names in the registers' own namespace (a bit is
a constant, not a field of `nmitimen`), and a cartridge's battery RAM size from
its header.

**`Main` says it, in source (the author, 2026-12-19; built the same day).** The
`vector:` patch is the low form. A program says how it is entered by one class
named `Main`, which inherits from the class its platform ships
(`SnesEntry`, from `glorp:snes/map.yaml`): each of its static methods is named
for a vector, takes nothing, gives nothing, and is the body that vector
enters. A vector it does not name enters the platform's `idle`; the one the
platform requires (`emulation_reset`) has to be named. `Main` has no fields and
no methods of an instance, and a name that is no vector is an error, so a
typo is not a helper no one enters. One `Main` to a build; its vectors are
those of the only image with a layout (`glorp.main_class`). The class is named
for the platform's entry, never the processor's: vectors are the cartridge's.
Not built: `Main` for platforms but the SNES, a `Main` that names its image
when there are several, and a real fault handler for `idle`.

**Variables declared in source: built 2026-12-19.** `name:Type` or
`name:Type = value` at a module's top level is a variable that glorp puts in
free RAM. It is read and written like a variable of the map, from portable code
and as an operand, and imported from other modules like any name. Integers,
`Bool`, `Char`, fixed point, structs, and arrays of any of them (text of a
charset included) may be declared. A function's local of the same name covers
it.

- **Free RAM** is a stretch of the map's `regions: free:` with `ram: true`.
  Code is never put there, and variables go nowhere else. Only those that built
  code names get a place.
- **Start values** are set where `start_variables()` is written, which sets
  every module's, in the order of the modules' names. A variable with a value
  that is used, with `start_variables()` written nowhere that is built, is an
  error. It is a statement of portable code; machine code calls a portable
  function that says it.

Rules made while building, for the author to review:

- `ram: true` is how free RAM is told from free space for code.
- The values are written out at each `start_variables()`, on every platform. A
  PSX executable could hold them in the image instead, which is not done.
- Nothing hooks `start_variables()` in for you: where a game starts is yours to
  choose and patch.
- A struct variable takes no value, and its fields' defaults are not applied.
- A type has to be said.

**Added the same day:**

- **`Char` and fixed point** are held as integers of their width. A start value
  is worked out to those bits when building, and code reads the bits.
- **In a machine level function**, `name:Type` on its own line is storage that
  only that function's text names. It takes no value. In portable code it is an
  error: a local there says what it starts with.
- **A patch** `{name: n, what: 'module::var', to: 3}` gives the variable's
  start value in place of the declared one. It takes `name`, `what` and `to`
  only, and is part of the build, not a change listed when applying.
- **Annotations.** A map array of type `Annotated(UInt8[256], "zero_page")` is a
  range, which nothing else of the map may be in. `x:Annotated(UInt8, "zero_page")`
  is put in a range that provides every word it asks for, and only there.
- **An unbound helper on the 65816** is placed and called by `jsl`.

**Annotations on the rest: built 2026-12-19.** `@annotate("...", ...)` goes on
a function, method, struct or class, and `Annotated(type, "...", ...)` on a
parameter, a return type, a struct field, a local, a constant (a static one
too) and a variable. Each annotation is a string literal, as `"align(4)"`, the
author's ruling: it is only read when building. They are kept in the tree and
printed back, and change nothing that is built; only a variable's are read, to
pick its range. A constant with no type written cannot be annotated.

A variable declared in source cannot be named in a patch's `when`.

**Annotations (the author, 2026-12-18).** Metadata can belong to a whole
item or to a part of one, and a decorator cannot name a part (one parameter
of a function, say). So there are two forms, one for each case:

- `Annotated(type, annotation, ...)` for a part: a parameter, a field, a
  variable. The type is the first argument and the annotations follow. The
  annotation changes nothing about the type; readers that do not know an
  annotation ignore it.
- `@annotate(annotation, ...)` for a whole unit: a function, a struct or a
  class.

Written with brackets in Python (`Annotated[int, x]`); here it is written
with parentheses, because glorp has **no generics or templates**, and
brackets are what Python uses to give a type a parameter. The author thinks
generics are not feasible ("down that way lies madness"), so there are none.
What each annotation means
(zero page, alignment and so on) is not decided. The existing decorators
(`@static`, `@pack_into`, `@reserved`) are not changed by this.

**No templates, macros or compile-time marks (the author, 2026-12-18).** There
is no way to say "this is a job for the compiler", and none is wanted. The
compiler is expected to do as much at build time as it can, and whatever it
cannot is left to run on the game console. What templates and macros exist
for is already a design constant here. "Clever redefinitions" are not done
yet and will probably come.

**Ranges and annotation words (the author, 2026-12-18).**

- The vocabulary is emergent. If an annotation can apply on every platform,
  use cross-platform words; if it belongs to one platform, use that platform's
  words. Nobody can list them in advance; they are named as they are hit.
- A range is declared in the map as an annotated array of a declared size,
  which gives the range. A variable (or whatever needs a place) then says
  by annotation what it needs there. (Built: see above.)
- **A string's charset goes on a type** (a class that owns it), not in the
  map.

**To do (not started):** look at what glorp already knows about each platform
before designing the platform map.
