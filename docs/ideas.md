---
description: Todos, ideas and open questions.
---

# Ideas

What is not built, in no promised order. Things that are wrong today are under [Limits](reference/limits.md).

## Was a requested how do I

Jobs that were asked for as how-to pages and that glorp does in part or not at all, with what each still needs. [How](how/index.md) has the whole table.

### Find the functions in a binary

- **PlayStation** (no): No command finds functions.
    - A command that writes map entries for the functions a binary calls, with their lengths.
    - Finding functions reached by `jalr`, through tables, or not called at all.
- **Super NES** (no): No command finds functions.
    - A command that writes map entries from vectors, direct calls and jump tables, with real function lengths.
    - Jump tables of two byte entries, and finding tables without being told.
    - Calls through registers or pointers, and code reached only by jumps.
    - A way to start on SPC700 code, which has no header.
- **NES** (no): No command finds functions, and `glorp list` refuses a project with a NES image.
    - A command that writes map entries for the functions a NES program calls, with their lengths.
    - Mappers other than 0.
    - Finding what is reached only through pointers.
- **Game Boy** (no): No command finds functions.
    - A command that writes map entries for the functions a Game Boy program calls, with their lengths.
    - Following `jp hl`, jump tables and unknown-bank calls.

### Name a variable in the ROM

- **NES** (no): The map takes the entry, but no command shows or uses the name (`list` and `decode` do not work on a NES image).
    - `glorp list` and `glorp decode` for projects with NES images.
- **Game Boy** (no): The map takes the entry, but no command shows or uses the name (`list` refuses the project and `decode` does not find its functions).
    - `glorp list` and `glorp decode` for projects with Game Boy images.

### Lift a variable

- **Super NES** (partly): A variable named in the map is written by name in decoded portable code; finding it is by hand and it stays in the map. [Page](how/snes/lift-variable.md).
    - A way to find a variable from the ROM.
    - A source declaration that keeps the game's address, so the variable can live in portable source.
    - Decoding an absolute operand without a hand written `entry_state` `db` annotation.
- **NES** (no): The map takes a NES variable, but no command decodes a NES function to show it.
    - `glorp decode` and `decode --portable` for a source image's functions.
    - RAM variables nameable at the NES's own addresses (today they are written as Super NES low RAM).
- **Game Boy** (no): The map takes a Game Boy variable, but no command decodes a Game Boy function to show it.
    - A way to build portable code for the Game Boy, or to bind a Game Boy variable to where the translated program keeps it (bank 0x7E).
    - `glorp decode` reading Game Boy functions (it only reads the project's own, not source images').

### Lift a function

- **PlayStation** (partly): `decode --portable` raises straight-line loads, one operation and stores on named variables, and the result builds back. [Page](how/psx/lift-function.md).
    - Raising of a store in the delay slot of `jr ra` (mips_i/raising.py wants a no-op there).
    - Raising of branches, loops, calls, `gp`-relative addresses and sign-extending loads.
    - A command that lists functions and their lengths.
    - A longer body going into free space with a jump left behind (moving is 65816 only).
- **Super NES** (partly): `decode --portable` raises copies and arithmetic on named variables, if/loops and the hand multiply/divide loops; anything else stays `asm`. [Page](how/snes/lift-function.md).
    - A command that lists functions, their lengths and `convention`.
    - Raising of calls with arguments and results.
    - Raising of indexed reads and writes, and of X and Y in general.
    - Raising of a function whose register widths come from its caller.
    - A longer portable body going into free space with a jump left behind, without doing it by hand.
    - A way to check a portable build behaves as the original.
    - A build that updates the header checksum.
- **NES** (no): No command lifts a function of a NES image.
    - `glorp decode --portable` for source image functions.
    - Raising of indexed accesses, calls and two byte arithmetic on the 6502.
    - Lowering to 6502, or lowering that works in the 65816's emulation mode.
- **Game Boy** (no): No command lifts a function of a Game Boy image.
    - `glorp decode --portable` for functions of a Game Boy image.
    - Raising of calls, ldh, access through hl/bc/de and run-time indexes.
    - Names of source-image functions in decoded calls (project.names_by_address leaves them out).

### Lift an array

- **PlayStation** (partly): An array named in the map (RAM or a ROM table) can be indexed by hand written portable code. [Page](how/psx/lift-array.md).
    - Raising of array accesses on MIPS I, even a fixed element (`raise_body` says `arrays: not read yet`).
    - Writing a table's contents out as source.
- **Super NES** (partly): An array named in the map is raised where code reads a fixed element, and hand written portable code can index it by a variable. [Page](how/snes/lift-array.md).
    - Raising of indexed access, including loops over an array.
    - Writing a ROM table out as a source array (`decode` handles functions only).
    - Moving a ROM table into source and repointing its readers.
- **NES** (no): No command lifts a NES function or writes out a ROM table.
    - Raising of X and Y indexed accesses on the 6502.
    - A way to write a ROM table's values out as a source array.
- **Game Boy** (no): No command lifts a Game Boy function or writes out a ROM table.
    - `glorp decode --portable` for Game Boy functions.
    - Loops and run-time indexes through `hl` lifted.
    - A ROM table's contents written out as source.
    - Building for the Game Boy.

### Lift a class with methods

- **PlayStation** (partly): A class written in the project files or in glorp source, typing a map variable, makes decode name its fields; the bodies of methods are written or read by hand. [Page](how/psx/lift-class.md).
    - Generating a class from the fields code touches.
    - Raising of access through a pointer to one of many instances.
    - A patch `to:` a method.
- **Super NES** (partly): A class written in the project files or in glorp source, typing a map variable, makes decode name its fields; the bodies of methods are written or read by hand. [Page](how/snes/lift-class.md).
    - Generating a class from the fields that code touches.
    - Raising of indexed access to an array of instances.
    - A patch `to:` a method.
    - `decode` writing a function of an instance as a method.
- **NES** (no): No command lifts a NES function, so no class can be read from one.
    - The same as lift-function.
    - Raising of two byte fields and of accesses through X or Y.
    - Checking of methods that nothing builds.
- **Game Boy** (no): No command lifts a Game Boy function, so no class can be read from one.
    - `glorp decode --portable` for Game Boy functions.
    - Access through a register pair recognised as fields of an instance.
    - Building classes and methods for the Game Boy.

### Replace a function with your own

- **NES** (no): Glorp cannot write a NES file, and no command makes the Super NES copy a patch could apply to.
    - A command that makes the translated copy.
    - A 6502 build target, or portable lowering for emulation mode.
    - Room to move a longer replacement (32 KB programs do not fit the runtime).
- **Game Boy** (no): Glorp cannot write the cartridge, and no command translates it for a patch to apply to.
    - Replacing a function on the Game Boy itself.
    - A command that translates, taking your functions in place of translated ones.
    - Replacements written in portable code.

### Edit part of a function

- **PlayStation** (no): Sites are 65816 only, so no instruction of a MIPS function can be changed as an instruction.
    - Sites on MIPS I, with a check of the expected instruction.
    - Inserting instructions.
- **NES** (no): Glorp cannot write a NES file, and no command makes the Super NES copy a patch could apply to.
    - Patching of NES images with a NES file as output.
    - A command that makes the translated copy.
- **Game Boy** (no): Glorp cannot write the cartridge, and no command translates it for a patch to apply to.
    - SM83 encoding to edit the cartridge's own function.
    - Translation and image building from a project and the command.

### Use an annotated function

- **NES** (no): Portable code cannot call a NES function: nothing builds it for the NES, and calls into emulation mode are refused.
    - A 6502 build target, or calls into emulation from lowered code.
- **Game Boy** (no): Portable code calling a source-image function is refused ("is not bound to an address").
    - Portable calls from new code into translated functions, with a stated calling convention.

### Use an annotated variable

- **NES** (no): Portable code naming a NES variable cannot be built where the variable exists (only `asm` in a translated copy can use the name).
    - A 6502 build target, or portable lowering for emulation mode.
- **Game Boy** (no): Portable code naming a source-image variable builds, but reaches the Super NES address with the same number (a bug).
    - Refuse it, or bind it to where the translated program keeps the variable.

### Start a game

- **PlayStation** (no): Glorp makes no PlayStation program from nothing.
    - Made images for psx (`A made image on the PlayStation is not built`), with the executable header written by glorp.
    - An entry class like SnesEntry.
    - Screen, pad and sound setup; disc image output.
- **Super NES** (partly): A program with a `Main` builds into a made image, which has vectors and no cartridge header. [Page](how/snes/start-game.md).
    - A cartridge header for a made image, written from the project.
    - Screen setup that a new program can call.
- **NES** (no): Glorp writes no NES image (`made` NES images are refused).
    - A NES build target: lowering, iNES writing, vectors.
- **Game Boy** (no): Glorp makes no Game Boy cartridge; it only reads and translates existing ones.
    - Gb as a build platform: SM83 encoding, a made image, header and checksum writing from a project.

### Use the platform's data

- **Super NES** (partly): Registers, bits, RAM kinds and `Main` work from portable code. [Page](how/snes/platform-data.md).
    - Lowering portable code to the SPC700, so that the `snes_apu` registers can be used.
    - A three byte integer type, or byte access to wide registers (`wmadd` is named and refused).
    - A cartridge header for a made image.
- **NES** (no): No portable code builds for the NES or runs inside a translated copy; `nes.bits` is for reading code.
    - A NES build target with 6502 lowering, or portable code that runs in emulation mode inside the translated program.
- **Game Boy** (no): Portable code cannot be built for the Game Boy, so its registers and bits have no use there.
    - A portable lowering for the SM83 (isa/sm83 is a Reader only).
    - Gb as a build platform in cli.PLATFORMS, with encoding and a made cartridge image.

### Work with the stack

- **PlayStation** (partly): All-asm functions use `sp` freely; portable code manages its own frame. [Page](how/psx/stack.md).
    - `stack_push` and `stack_pull` on MIPS I (refused).
- **NES** (no): Portable code does not build for the NES, and glorp offers nothing for the 6502 stack.
    - A NES build target and stack operations in portable code.
- **Game Boy** (no): Portable code has no Game Boy form and SM83 cannot be written; translation handles a game's push and pop but not sp as a value.
    - SM83 assembly or lowering.
    - Translation of code that uses sp as a value.

### Read the joypad

- **PlayStation** (partly): Portable code can test the game's own button variable once you have found it. [Page](how/psx/joypad.md).
    - A pad routine in the psx runtime (by BIOS or the joy_ registers) and named button bits.
- **Super NES** (partly): Portable code reads `joy1` with the `snes.bits` button names. [Page](how/snes/joypad.md).
    - A pad routine in the snes library that waits for the read and tells held from newly pressed.
- **NES** (no): No portable code builds for or runs with a NES game.
    - A NES build target, or portable code inside the translated program.
- **Game Boy** (no): No code of yours can be built for the Game Boy (a translated game's own reads of the pad are served by gbc.pad).
    - SM83 lowering or assembly, with Game Boy builds.

### Add a picture to your code

- **PlayStation** (no): Glorp reads no image file and has no routine that puts a picture in video memory.
    - An image import in glorp.
    - A GPU upload routine in the psx library.
    - More room for data than free space in the executable (no file or disc loading).
- **Super NES** (no): Glorp reads no image file; it has only the functions that encode tiles and colours.
    - An image import in glorp that brings a picture into a project.
    - A library routine for screen setup and showing the picture, also over a running game.
    - DMA from portable code (`address_of` of a constant array is refused).
- **NES** (no): Glorp builds no NES program, and portable code cannot run in a translated copy.
    - A NES build target (lowering, iNES writing, made images) and a PPU upload routine.
- **Game Boy** (no): Portable code cannot be built for the Game Boy.
    - SM83 lowering and Game Boy builds.
    - Image file to Game Boy tile, map and palette conversion as part of glorp.

### Show an image

- **PlayStation** (no): Glorp has no way to show an image.
    - The same as for a picture.
    - GPU display and drawing setup routines.
- **Super NES** (no): Glorp has no way to show an image.
    - The same as for a picture.
- **NES** (no): No NES build; the tile functions encode bytes and put nothing on screen.
    - A NES build target and PPU upload routines.
- **Game Boy** (no): Glorp has no way to show an image of yours.
    - Game Boy builds with code that draws an image.
    - Tiles and tile maps found and replaced by glorp, compressed ones too.

### Draw a sprite

- **PlayStation** (no): Glorp has no sprite routine; only the GPU's registers are named.
    - Sprite and texture upload routines in the psx library.
    - GPU command constants.
    - Ordering with the game's DMA.
- **Super NES** (no): Glorp has no sprite routine; only the registers are named.
    - A sprite library: screen setup, clearing the sprite table, loading tiles and colours, placing a sprite.
- **NES** (no): No NES build and no sprite routines.
    - A NES build target and OAM routines.
- **Game Boy** (no): Glorp has no sprite routine for the Game Boy and builds no code for it.
    - Game Boy builds, or a way to add your own code that writes OAM.

### Display text

- **PlayStation** (no): Glorp has no font and no text routine.
    - A font and a print routine in the psx library.
    - A charset path from a string to the screen.
- **Super NES** (no): Glorp has charsets but no font and no print routine.
    - A font and a print routine in the snes library.
- **NES** (no): No NES build and no text routines.
    - A NES build target, a font upload and a print routine.
- **Game Boy** (no): Glorp has no text or font support for the Game Boy and builds no code for it.
    - Game Boy builds, a font and a routine that writes to a tile map.

### Play a sound

- **PlayStation** (no): Glorp has no sound routine; only the SPU's registers are named.
    - Voice routines in the psx library.
    - ADPCM encoding and sound RAM upload.
    - Names for the SPU's control bits.
- **Super NES** (no): Glorp has no sound driver, no upload routine and no sample encoder.
    - A sound driver and upload routine that ship with glorp.
    - A BRR sample encoder.
    - Lowering portable code to the SPC700.
    - A way to include one project's built image in another.
- **NES** (no): No NES build and no sound routines.
    - A NES build target and an APU library.
- **Game Boy** (no): Nothing lets your code play a sound; a translated game's own sound writes go to a driver you supply.
    - Game Boy builds, or a documented driver and call for playing a sound from your own code in a translated program.

### Debug code

- **PlayStation** (partly): Build errors and `--dry-run` work, and marker variables of your own. [Page](how/psx/debug.md).
    - A command that lists or disassembles what a build placed.
    - A symbol file for emulator debuggers, and a map back to source lines.
    - An emulator transport for `glorp.psx.live`.
- **Super NES** (partly): `@env_if(env.debug ...)` makes debug-only code. [Page](how/snes/debug.md).
    - A command or receipt that gives the addresses of what was placed.
    - A symbol file for emulator debuggers, and a map back to source lines.
    - A way to print or log from portable code.
- **NES** (no): Glorp runs no NES code and writes no symbol or debug files.
    - Symbol files for an emulator from the map, or an emulator hookup.
- **Game Boy** (no): Glorp writes no symbol or address-map file for a translated program.
    - A symbol or address-map file written by the build.
    - `build.image` returning its placements, so the map needs no second layout.

### Profile code

- **PlayStation** (no): Glorp has no profiler and counts no MIPS cycles.
    - A MIPS cycle counter and a command that reports a function's cycles.
    - A timing routine over the hardware timers, with the mode bits named.
- **Super NES** (no): Glorp has no profiler and no command that reports cycles.
    - A command that reports the cycles of a function, counting loops, calls and memory speed.
    - A profiler for running code.
- **NES** (no): Glorp reports no cycles for NES code.
    - A command that reports the cycles of a function and its calls.
- **Game Boy** (no): Glorp reports no cycles for Game Boy code or its translation.
    - A command that reports the cycles of a function and its calls, runtime routines included.

### Add a lowering rule

- **NES** (no): Nothing lowers to the 6502; `isa.mos6502` is a reader only.
    - A 6502 `InstructionSet` with `lower` (a compiler), encoding and layout.
- **Game Boy** (no): The SM83 has no compiler, so there is nothing to add a lowering rule to (translation rules in gbc.to_snes are a different thing).
    - An SM83 instruction set that encodes, and an SM83 compiler with a `lower` method.

### Add a peephole optimization

- **PlayStation** (no): MIPS I lowering has no peephole pass and no place for one; only the 65816 has `tidy.py`.
    - A pass over lowered MIPS I in isa/mips_i (before `emitter.with_waits`), with read/write and liveness facts, and hazard waits put in after it.
- **Super NES** (partly): Works for compiled 65816 code by editing `isa/w65816/tidy.py`; nothing for translated code or `asm`. [Page](how/peephole.md).
    - A pass over translated and hand written `asm` code.
    - Only if passes should be added without editing glorp: a registry of passes that `tidied` runs.
- **NES** (no): There is no lowered 6502 code to optimize.
    - The 6502 compiler first, then a tidy pass for it.
- **Game Boy** (no): There is no lowered SM83 code, and translated code gets no peephole pass.
    - An SM83 compiler, then a tidy pass for it (or a tidy pass over translated 65816 code).

### Document an annotation fully

- **Every platform** (partly): Docs, types, addresses and registers are written out; other keys of an entry are not. [Page](how/annotations/docs.md).
    - Documentation that carries every key of an entry.
    - Text on the annotation layer's facts, which cannot carry any.

### Annotate the same field in several images

- **Every platform** (partly): One project serves several releases, each entry saying its place in each. Two images used together in one project need a name each. [Page](how/annotations/multi-image.md).
    - A way for one name to have a place in each image of one project (versions keys are releases only, and a second entry of the same name is refused).

## Language: branches, loops and portable code

- Lift a loop that ends a function.
- Join a compare to a branch when other instructions are between them, from each instruction's flag effects.
- Signed comparisons on registers.
- Rejoin a decoded long branch, and `>` and `<=` made of two branches.
- Lift the SPC700's `cbne`, `dbnz` and bit branches and the Game Boy's conditional `jp`, `call` and `ret`.
- Recover the whole conditional graph, and decide how decoded code gets locals.
- A label inside a block in portable code.
- The short jump for a portable `goto`.
- Infer loop structures, including counted `for` loops.
- A flow analysis engine to host flag analysis.
- References to `Bool`, `Char` and fixed point, and `@inline` functions that take or give them.
- Values of `Bool`, `Char` and fixed point for array elements and variables, without writing the integer.
- Copy a class that holds an array of classes; hold a class by value in a field or local array.
- Variables in the other byte order, and unaligned variables on MIPS I.
- Calling conventions other than o32, `jsr` and `jsl`.
- Code for guards that look at memory.
- Check stores at computed addresses against guards.
- Find recursion through assembly calls, other projects and interrupts.
- Check division by zero at run time.

## Language: types and constants

- A fix for type names and constant names colliding in spelling.
- Bring the data format hints (`"uint"`, `"ascii"`, YAML `format:`) up to the type names.
- `Float32` and `Float64` for working out constants.
- Rounding a fixed-point literal, with the rounding stated.
- Check typed constants against field widths on MIPS I.
- A part of a name plus a constant, `low(table + OFFSET)`.
- Work out `@env_if` again for each build.
- Confirm that map names with no namespace are reached without an import.
- `source()` with its own space and bank: `source(0x100, 0x110, "gb", "5")`.
- Text encodings for data other than `ascii`.
- Resolving names as a pass of its own.
- A test that checks the railroad diagrams against the parser.
- Refuse a module doc comment that follows a variable (the parser accepts it).

## Language: classes and overloading

- Lifting a game's access to a field through a pointer in a register, so that a decoded method reads as `self.hp` and not as instructions. The class annotations declare what it would need.
- Replacing a method of an annotated class with portable code: a pointer in one register is passed in a call and not yet received.
- Passing a child where a later parent is taken.
- A data-oriented way to describe objects kept as one table per field.
- A choice of method made while running, as a separate and visible feature with its cost.
- Allocation while running (`new`), on the stack or elsewhere.
- Classes of your own that can be called, through `__call__`.
- A class by value in a field or an array (so local arrays of classes, and copying a class that holds an array of classes).
- Calling a method on a class held in a field, or on an element of an array of classes declared in source.
- Reaching a static constant through an instance (`lead.TOP`); static functions already work that way.
- Constants worked out of a field's offset, and an `Offset` class to replace the offset forms.
- Declared statics.
- `@inline` functions and methods that give a value.
- Binding a method to an existing translated routine, with calling conventions recorded per routine in the map; a child inherits its parent's.
- An object-oriented face over translated routines that wraps them and does not replace them.
- Overloading static functions.
- More argument words on the 65816, so a function can take a class and give one back.
- `**` (`pow`), and the methods `give` and `assign` for `x = a`.
- How a value becomes a `Bool`, for `and`, `or`, `not` and casting as a whole.
- A comparison returned as a value.
- Operators on a field or an expression as the left operand, and a comparison method that takes a class by value.
- `load`, `store` and the conversions as methods or overloads.
- Replacing the remaining special cases by type name with the primitive classes, so that a build refuses arithmetic on a `Bool` or a `Char`.
- Naming an overloaded function by its parameter types in YAML, so it can be bound or replaced.
- What `Int` itself holds, and whether it wraps.
- Whether `=` on a class is something a class may define.
- What `Float` is on a machine with no floating point; `Float32` and `Float64` as variable types.
- Whether fixed point stays a class built on the integers or becomes a form of `Float`.
- More collection types as real use shows them.
- Clever redefinitions of things at build time.

## Language: arrays, pointers and text

- Array results.
- Passing a whole constant array to a function.
- Indexing a table written in a function's body from portable code.
- A list mixing text and numbers for a variable of a module (works in constants).
- Filling a variable of a module with a charset character, `Text(" ")`.
- A run time index on elements whose size is not a power of two, without a local.
- Removing `data(...)`, once an array can say a range of the original and an address plus a number.
- Pointers in a field or a variable, to an array, and in a local array.
- `p[i]`, `p - q`, and stepping a pointer to a class.
- Raising pointers from machine code (needs the decoder to name direct page operands and the raiser to know what is pointed at).
- Raising charset text where the map says a variable or table is `Text`.

## Language: variables, platforms and doc comments

- A register's bits as names under the register.
- A cartridge's battery RAM size read from its header.
- `Main` for platforms other than the Super NES, and a `Main` that names its image when there are several.
- A real fault handler as the idle vector.
- Calling placed code with `jsr` where both are in one bank.
- Start values held in the image on the PlayStation, not written out by `start_variables()`.
- Start values and field defaults for class variables.
- What each annotation means (zero page, alignment and so on), and annotations that change what is built.
- Signed types on `Stack`, and a pull from it as a value.
- Raising the Game Boy's `push` and `pop`, the SPC700's `push a`, and `phx`, `phy`, `phb`, `php`.
- A `doc` on sites and other entries that are not variables, functions or classes.

## Optimization

- A switch for each pass, or levels such as `-O1`, or both.
- A multiplication by 0 on the 65816 should be a mask of no bits, still reading the other value. Today it counts 16 times round the multiply loop.
- A tidy pass that drops two `eor`s of the same number in a row, as `~~x` writes, where nothing reads the second one's flags.
- Whether a pass that shortens a function with a timing contract pads it back.
- Constants: fold expressions, identities and comparisons of constants; divide by numbers that are not powers of two without the loop.
- Keep the range of each value, to leave out masks, carry clears and 16 bit compares.
- Keep the last result in the accumulator and stop spilling to the stack.
- No stack frame for a leaf function.
- Shorter compare and branch sequences, and `cmp` for a compare.
- Fewer register width switches; absolute or direct page addressing where the bank and page are known; indexed forms for arrays walked in loops.
- Peephole rules for each processor, and filling MIPS delay slots.
- Remove dead code, dead stores and unused locals.
- Share function exits and identical code, and pack it.
- Work out at build time what a program computes once; improve loops.
- Cheaper calls (`jsr` within a bank), and perhaps a second convention between glorp's own functions.
- `low(x)` and `bank(x)` of an address in portable code, and statements of the data bank and exit widths.
- Give a function with no pinned length the next free address.

## Lowering and raising

- Pass more than three words of arguments on the 65816.
- Follow known values through memory, call results and loops.
- Allocate registers, and use liveness on MIPS I.
- Calling conventions beyond o32 on MIPS I.
- Read a variable array index on the 65816 and 6502 (`ldx i` then `lda table,x`) as `table[i]`.
- Read `addu base, base, index` and a load as an array element on MIPS I.
- Read arrays of more than one dimension, array fields of an instance, and local arrays.
- Raise `if`, `while` and `do while` on MIPS I: keep register values across labels, read `beq`/`bne` and `sltu`/`sltiu` pairs as conditions, handle the delay slot, and share the structure code with the accumulator machines.
- Read a formula whose group is held on the stack.
- Read a condition whose tests differ in width.
- Read a `do while` with more than one test.
- Read multiply and divide loops on the 6502, Game Boy and SPC700, and more 65816 forms: fewer turns than bits, shifts done in memory, the multiplier kept in A, no `bcs` for the bit out, and the loop lowering writes itself.
- Raise methods: a class in the project files says which functions are its methods and how `self` arrives, and decoding does not use that yet.
- Decide whether to fold `lui` and `addiu` into one named reference or leave both with a comment.
- Decide whether `asm` and sums may mix in one raised function.

## Processors and translation

- Effects and cycles for MIPS I.
- What a cycle costs in time by the memory it touches, per platform.
- MIPS pseudo-instructions (`li`, `move`, `la`) as lowerings.
- Register the MIPS coprocessor branches and `rfe`.
- Friendlier names for the GTE's registers.
- Portable lowering for further processors.
- A Z80 and an x86 back end.
- A development-only check of encoders against an independent assembler such as Keystone.
- Decide whether translation is limited by register width or bus width for 32 bit processors on a 16 bit bus (68000, TLCS-900H), by a trial on a real routine.
- NES: horizontal mirroring, 8 by 16 sprites, 32 KB programs, PPUDATA reads, OAMDATA writes, the exact dot of the sprite 0 hit, the header checksum, a command for translating.
- NES: see accesses to registers named in the map and accesses through pointers.
- Game Boy: interrupts (`ei`, `di`, `halt`, `reti`), `sp` as a value, the timer and serial link, Color registers, programs over one bank, the MBC1 high bank register, a command for translating.

## Finding code, layout and moving

- Declared segments and packing several functions into a free region automatically.
- A call that picks `jal` or a jump through a register by how far the target is.
- Where `m`/`x` states disagree at a join, choose between emitting one copy per state and requiring one stated truth.
- Recognise jump table idioms and read the table's length from its bounds check.
- Symbolic execution for the jumps left over.
- A pointer annotation that covers what any other pointer enters.
- The coverage gate for processors other than the 65816.
- Clear indirect and unbanked accesses from a running game.
- Move code on MIPS I, and move what jumps through a register.
- Bind a bare number in code to an overlay by where it is used.
- ExHiROM and images past 4 MB.
- A registry of known functions per game and machine, and an expected set of names with signatures: warn about gaps at start, mark unbound names, fail only at the point of use.
- Emit a body only when everything it refers to is emittable, and report the chain down to the missing name.
- Stand-in functions: an ordered list of candidates, bound to the first whose signature matches.
- A check that a function marked portable calls nothing machine-specific.
- A finder of known functions through masked checksums (checksum, mask, length, signature), with per-processor offsets to try.

## Projects, patching and the command

- Use the `register` and `timing` annotations; they are read and ignored.
- Use `workspaces` in meta.
- Use `equivalent_to`, `machine_specific` and `fingerprint` on function entries.
- Let `load_extra` bring in further definitions: a processor's conventions, a middleware library, a BIOS.
- Let a function entry name a coprocessor in `isa`.
- `aliases` for two names of one address.
- Warn when a patch only puts no-ops over instructions in a function glorp owns, and prefer a function change there.
- Trampoline hooks for sites (what is taken is moved, with its own way back).
- Chaining: a long body spread over free regions joined by jumps.
- Choose where a copy goes when `to` is not given.
- Allow a replacement in place in a function that owns a jump table, keeping the table right.
- Grow an image and hand out new banks.
- Put right a cartridge's checksum after patching.
- Put patched files back on a disc.
- Warnings for `-W pedantic` (the coding standard in source).
- Settle the least length that may have a shared checksum (now 0x1000).

## Machines

- ExHiROM addresses and building; cartridges with extra chips.
- The rare Game Boy boards (MBC6, MBC7, MMM01).
- NES boards that switch banks.

## A running game and its memory

- Gather touched addresses from recorded playthroughs (BizHawk watches) as free-space candidates, graded.
- Prove unreached regions by static reachability.
- Check the addresses chosen for an injection against existing recordings.
- Guard injected data at run time, so a missed use stops loudly.
- A map of memory with per-region properties (writable, reachable, where mapped).
- Test on an emulator, with recorded runs of real play compared on known memory, frame by frame.
- A transport for BizHawk (Archipelago's connector is the first thing to try) and one for SNI, each with a small command-line client.
- Sparse snapshots of live memory, with compare and apply-difference.
- Conditions on when patches apply, above the transport.
- Rebuild `snes.ram` so that mirrors are resolved when asked.

## Timing and hardware shims

- Timing contracts per function: a cycle target from the original, reported when missed.
- Eat spare cycles, padding over a span between synchronisation points; decide the span and the method (wait loop, no-ops, timer).
- Checkpoints: cycle offsets at which a visible write must land, verified by recorded runs.
- Decide whether register shims are a registry keyed by source and target, and whether per game or parameterised.

## Working with snesai

- NES sample playback (DMC), reading channel status back, and better mixers in the sound drivers.
- Prove each sound driver on more than one game.
- Bring other snesai pieces into glorp as they generalize: branch relaxation, flag liveness tests, per-game site tables and shims.
- Build the real engine through glorp, with the check kept in `snesai` so that no game data comes here.
- A test that writes over a copied range.
- Give the examples' palette, font and sound tables to the build as bytes.
