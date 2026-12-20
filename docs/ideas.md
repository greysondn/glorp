---
description: Todos, ideas and open questions.
---

# Ideas

What is not built, in no promised order. Things that are wrong today are under [Limits](reference/limits.md).

## Was a requested how do I

Jobs that were asked for as how-to pages and that glorp does in part or not at all, with what each still needs. [How](how/index.md) has the whole table.

### Find the functions in a binary

- **PlayStation** (partly): A script over the public API writes map entries for every `jal` target, with guessed lengths. [Page](how/psx/find-functions.md).
    - A command for it.
    - Finding functions reached by `jalr`, tables or not called at all, and lengths that are not guesses.
- **Super NES** (partly): A user script over `glorp.jumps.KnownCode` finds direct `jsr`/`jsl` targets from vectors, map functions and jump tables. [Page](how/snes/find-functions.md).
    - A command that writes map entries.
    - Real function extents (the script's lengths are guesses).
    - Jump tables of two byte entries, and finding tables without being told.
    - Calls through registers or pointers, and code reached only by jumps.
    - A way to start on SPC700 code, which has no header.
- **NES** (partly): A script over `source_code` lists what NROM code calls, with guessed lengths. [Page](how/nes/find-functions.md).
    - a command for it
    - mappers other than 0
    - finding what is reached only through pointers
- **Game Boy** (partly): A script over Project.source_code lists functions reached by calls with a known target. [Page](how/gameboy/find-functions.md).
    - a command for it
    - lengths of found functions
    - following jp hl, jump tables and unknown-bank calls

### Lift a variable

- **Super NES** (partly): A variable named in the map is written by name in decoded portable code; finding it is by hand and it stays in the map. [Page](how/snes/lift-variable.md).
    - A way to find a variable from the ROM.
    - A source declaration that keeps the game's address, so the variable can live in portable source.
    - Decoding an absolute operand without a hand written `entry_state` `db` annotation.
- **NES** (partly): A map names a NES variable and a script over the decoder writes it by name in portable code, which no build can put back. [Page](how/nes/lift-variable.md).
    - a command that decodes a source image's function (`glorp decode` does not find them)
    - RAM variables nameable at the NES's own addresses (today they are written as Super NES low RAM)
    - a way to build or run the portable result against the game
- **Game Boy** (partly): A named variable shows by name in SM83 text and in portable statements from a script, but the result cannot be built. [Page](how/gameboy/lift-variable.md).
    - a way to build portable code for the Game Boy, or to bind a Game Boy variable to where the translated program keeps it (bank 0x7E)
    - `glorp decode` reading Game Boy functions (it only reads the project's own, not source images')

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
- **NES** (partly): A script raises functions made of byte copies and simple arithmetic to portable code; others stay 6502 instructions, and nothing builds the result for the game. [Page](how/nes/lift-function.md).
    - `glorp decode --portable` for source image functions
    - raising of indexed accesses, calls and two byte arithmetic on the 6502
    - lowering to 6502, or lowering that works in the 65816's emulation mode
- **Game Boy** (partly): A script over decoder.raise_function writes simple byte-wide functions as portable statements; they cannot be built. [Page](how/gameboy/lift-function.md).
    - `glorp decode --portable` for functions of a Game Boy image
    - raising of calls, ldh, access through hl/bc/de and run-time indexes
    - names of source-image functions in decoded calls (project.names_by_address leaves them out)

### Lift an array

- **PlayStation** (partly): An array named in the map (RAM or a ROM table) can be indexed by hand written portable code. [Page](how/psx/lift-array.md).
    - Raising of array accesses on MIPS I, even a fixed element (`raise_body` says `arrays: not read yet`).
    - Writing a table's contents out as source.
- **Super NES** (partly): An array named in the map is raised where code reads a fixed element, and hand written portable code can index it by a variable. [Page](how/snes/lift-array.md).
    - Raising of indexed access, including loops over an array.
    - Writing a ROM table out as a source array (`decode` handles functions only).
    - Moving a ROM table into source and repointing its readers.
- **NES** (partly): Reads at a fixed offset of a RAM array or ROM table come out as elements; indexed reads stay instructions. [Page](how/nes/lift-array.md).
    - raising of X and Y indexed accesses on the 6502
    - a way to write a ROM table's values out as a source array
- **Game Boy** (partly): Constant-index elements of a declared byte array are lifted by name. [Page](how/gameboy/lift-array.md).
    - loops and run-time indexes through hl lifted
    - extraction of a ROM table's contents into source
    - building for the Game Boy

### Lift a class with methods

- **PlayStation** (partly): A hand written class typing a map variable makes decode write its fields; methods are hand written and reached through a replacing function. [Page](how/psx/lift-class.md).
    - Generating a class from the fields code touches.
    - Raising of access through a pointer to one of many instances.
    - A patch `to:` a method.
- **Super NES** (partly): A hand written class typing a map variable makes `decode --portable` write its fields; methods are hand written and reached through a replacing function. [Page](how/snes/lift-class.md).
    - Generating a class from the fields that code touches.
    - Raising of indexed access to an array of instances.
    - A patch `to:` a method, or a map function that is a method with `self` as its argument.
    - `decode` writing a function of an instance as a method.
- **NES** (partly): A struct at a fixed address lifts single byte field accesses by name; methods are written by hand and are neither built nor checked. [Page](how/nes/lift-class.md).
    - the same as lift-function
    - raising of two byte fields and of accesses through X or Y
    - checking of methods that nothing builds
- **Game Boy** (partly): Fields of a class placed on a Game Boy variable are named in lifted functions; methods are written by hand and the class is not built. [Page](how/gameboy/lift-class.md).
    - access through a register pair recognised as fields of an instance
    - building classes and methods for the Game Boy

### Replace a function with your own

- **NES** (partly): In a script-made Super NES copy a function can be replaced with 65816 `asm` that fits where it was; portable bodies are refused (emulation mode). [Page](how/nes/replace-function.md).
    - portable lowering for emulation mode, or a 6502 build target
    - a command that makes the translated copy
    - room to move a longer replacement (32 KB programs do not fit the runtime at all)
- **Game Boy** (partly): A 65816 function of the same name takes the place of a translated one. [Page](how/gameboy/edit-function.md).
    - replacing it on the Game Boy itself
    - writing the replacement in portable code

### Edit part of a function

- **PlayStation** (partly): A variable patch writes single instruction words. [Page](how/psx/edit-function.md).
    - Sites on MIPS I (65816 only), with a check of the expected instruction.
    - Inserting instructions.
- **NES** (partly): A `site` changes single instructions in a Super NES copy made by a script (16 KB NROM only); the NES file cannot be edited. [Page](how/nes/edit-function.md).
    - patching of NES images and a NES file as output
    - a command that makes the translated copy
- **Game Boy** (partly): The translated 65816 function can be printed, edited, read back and built into the Super NES image from Python; the cartridge itself cannot be edited. [Page](how/gameboy/edit-function.md).
    - SM83 encoding to edit the cartridge's own function
    - translation and image building from a project or the command

### Use an annotated function

- **NES** (no): Portable code cannot call a NES function: nothing builds it for the NES, and calls into emulation mode are refused.
    - a 6502 build target, or calls into emulation from lowered code
- **Game Boy** (no): Portable code calling a source-image function is refused ("is not bound to an address").
    - portable calls from new code into translated functions, with a stated calling convention

### Use an annotated variable

- **NES** (no): Portable code naming a NES variable cannot be built where the variable exists (only `asm` in a translated copy can use the name).
    - a 6502 build target, or portable lowering for emulation mode
- **Game Boy** (no): Portable code naming a source-image variable builds, but reaches the Super NES address with the same number (a bug).
    - refuse it, or bind it to where the translated program keeps the variable

### Start a game

- **PlayStation** (partly): A script writes a blank PS-X EXE and a patch puts a portable program at its start (run on the MIPS trace only). [Page](how/psx/start-game.md).
    - Made images for psx (`A made image on the PlayStation is not built`), a header writer, an entry class like SnesEntry.
    - Screen, pad and sound setup; disc image output.
- **NES** (no): Glorp writes no NES image (`made` NES images are refused).
    - a NES build target: lowering, iNES writing, vectors
- **Game Boy** (no): Glorp makes no Game Boy cartridge; it only reads and translates existing ones.
    - gb as a build platform: SM83 encoding, a made image, header and checksum writing from a project

### Use the platform's data

- **Super NES** (partly): Registers, bits, RAM kinds and `Main` work from portable code. [Page](how/snes/platform-data.md).
    - Lowering portable code to the SPC700, so that the `snes_apu` registers can be used.
    - A three byte integer type, or byte access to wide registers (`wmadd` is named and refused).
    - A cartridge header for a made image.
- **NES** (no): No portable code builds for the NES or runs inside a translated copy; `nes.bits` is for reading code.
    - a NES build target with 6502 lowering, or portable code that runs in emulation mode inside the translated program
- **Game Boy** (no): Portable code cannot be built for the Game Boy, so its registers and bits have no use there.
    - a portable lowering for the SM83 (isa/sm83 is a Reader only)
    - gb as a build platform in cli.PLATFORMS, with encoding and a made cartridge image

### Work with the stack

- **PlayStation** (partly): All-asm functions use `sp` freely; portable code manages its own frame. [Page](how/psx/stack.md).
    - `stack_push` and `stack_pull` on MIPS I (refused).
- **NES** (no): Portable code does not build for the NES, and glorp offers nothing for the 6502 stack.
    - a NES build target and stack operations in portable code
- **Game Boy** (no): Portable code has no Game Boy form and SM83 cannot be written; translation handles a game's push and pop but not sp as a value.
    - SM83 assembly or lowering
    - translation of code that uses sp as a value

### Read the joypad

- **PlayStation** (partly): Portable code can test the game's own button variable once you have found it. [Page](how/psx/joypad.md).
    - A pad routine in the psx runtime (by BIOS or the joy_ registers) and named button bits.
- **NES** (no): No portable code builds for or runs with a NES game.
    - a NES build target, or portable code inside the translated program
- **Game Boy** (no): No code of yours can be built for the Game Boy (a translated game's own reads of the pad are served by gbc.pad).
    - SM83 lowering or assembly, with Game Boy builds

### Add a picture to your code

- **PlayStation** (partly): A script turns a PPM into constant words and portable code copies them to video memory; checked on the MIPS trace only. [Page](how/psx/picture.md).
    - A picture import and GPU upload routine.
    - A way to try output on an emulator.
    - More room for data than free space in the executable (no file or disc loading).
- **Super NES** (partly): A still picture in a program of its own, with a user script over `glorp.machine.tiles` and `glorp.machine.color`. [Page](how/snes/picture.md).
    - An image converter in glorp that reads an image file.
    - A way to bring an image file into a project without a generator script.
    - DMA from portable code (`address_of` of a constant array is refused).
    - A header for a made image.
    - A library for screen setup, and help drawing over a running game.
- **NES** (no): Glorp builds no NES program, and portable code cannot run in a translated copy.
    - a NES build target (lowering, iNES writing, made images) and a PPU upload routine
- **Game Boy** (no): Portable code cannot be built for the Game Boy.
    - SM83 lowering and Game Boy builds
    - image file to Game Boy tile, map and palette conversion as part of glorp

### Show an image

- **PlayStation** (partly): The same copy shows the picture where that video memory is displayed; checked on the MIPS trace only. [Page](how/psx/picture.md).
    - GPU display and drawing setup routines.
    - A way to try output on an emulator.
- **Super NES** (partly): Showing a still image is the same job as adding a picture. [Page](how/snes/picture.md).
    - The same as for picture.
- **NES** (no): No NES build; the tile functions encode bytes and put nothing on screen.
    - a NES build target and PPU upload routines
- **Game Boy** (partly): Only by writing over a game's uncompressed tiles in a copy of the cartridge used for the translated image. [Page](how/gameboy/image.md).
    - Game Boy builds with code that draws your own image
    - finding and replacing tile maps, and compressed tiles

### Draw a sprite

- **PlayStation** (partly): Portable code writes the GP0 words for a textured rectangle; checked on the MIPS trace only. [Page](how/psx/sprite.md).
    - Sprite and texture upload routines, GPU command constants, ordering with the game's DMA.
- **NES** (no): No NES build and no sprite routines.
    - a NES build target and OAM routines
- **Game Boy** (partly): A game's sprite tiles can be replaced in the translated image; no new sprite can be drawn. [Page](how/gameboy/image.md).
    - Game Boy builds, or a way to add your own code that writes OAM

### Display text

- **PlayStation** (partly): A script turns a word into dot positions that portable code draws; checked on the MIPS trace only. [Page](how/psx/text.md).
    - A font, a text routine and a charset path to the screen.
- **NES** (no): No NES build and no text routines.
    - a NES build target, a font upload and a print routine
- **Game Boy** (no): Glorp has no text or font support for the Game Boy and builds no code for it.
    - Game Boy builds, a font and a routine that writes to a tile map

### Play a sound

- **PlayStation** (partly): Portable code can key on an SPU voice on a sample the game already loaded; never run against an SPU. [Page](how/psx/sound.md).
    - ADPCM encoding, sound RAM upload and voice routines.
    - Names for the SPU's control bits.
- **Super NES** (partly): A hand written SPC700 program and sample build as a `snes_apu` image, and portable code sends it; checked up to the bytes arriving and the DSP register writes, not heard. [Page](how/snes/sound.md).
    - Lowering portable code to the SPC700.
    - A sound driver or library that ships with glorp, including the upload routine.
    - A BRR sample encoder.
    - A way to include one project's built image in another without a generator script.
- **NES** (no): No NES build and no sound routines.
    - a NES build target and an APU library
- **Game Boy** (no): Nothing lets your code play a sound; a translated game's own sound writes go to a driver you supply.
    - Game Boy builds, or a documented driver and call for playing a sound from your own code in a translated program

### Debug code

- **PlayStation** (partly): Build errors, `--dry-run`, a script that disassembles the built file, and marker variables. [Page](how/psx/debug.md).
    - A command that shows what was built (`decode` needs a map entry and the original's checksum).
    - An emulator transport for `glorp.psx.live`; source-level debug information.
- **Super NES** (partly): `@env_if(env.debug ...)` makes debug-only code, and a user script prints placed addresses for an emulator's breakpoints. [Page](how/snes/debug.md).
    - A symbol file for emulator debuggers.
    - A map from addresses back to source lines.
    - A way to print or log from portable code.
    - Addresses in the receipt or a command that lists them.
- **NES** (no): Glorp runs no NES code and writes no symbol or debug files.
    - symbol files for an emulator from the map, or an emulator hookup
- **Game Boy** (partly): A script maps Game Boy instruction addresses to the translated Super NES ones for use in an emulator's debugger. [Page](how/gameboy/debug.md).
    - a symbol or address-map file written by the build
    - build.image returning its placements, so the map needs no second layout

### Profile code

- **PlayStation** (partly): Portable code can read a hardware timer round a call. [Page](how/psx/profile.md).
    - A MIPS cycle counter (cycles modules exist only for 65816 and SPC700).
    - Names for the timer mode bits.
- **Super NES** (partly): A user script adds up the cycles of one placed function's instructions; real profiling is an emulator's. [Page](how/snes/profile.md).
    - A profiler, or a command that reports cycles for a function.
    - Counting of loops, calls and memory speed.
- **NES** (partly): A script prints each instruction's cycle cost for a NES function; no paths, no measurement. [Page](how/nes/profile.md).
    - running NES code, or path analysis over a function and its calls
- **Game Boy** (partly): A script prints static cycle sums per translated function, Game Boy and 65816. [Page](how/gameboy/profile.md).
    - measurement of running code, or path-aware and whole-call totals including runtime routines

### Add a lowering rule

- **NES** (no): Nothing lowers to the 6502; `isa.mos6502` is a reader only.
    - a 6502 `InstructionSet` with `lower` (a compiler), encoding and layout
- **Game Boy** (no): The SM83 has no compiler, so there is nothing to add a lowering rule to (translation rules in gbc.to_snes are a different thing).
    - an SM83 instruction set that encodes, and an SM83 compiler with a `lower` method

### Add a peephole optimization

- **PlayStation** (no): MIPS I lowering has no peephole pass and no place for one; only the 65816 has `tidy.py`.
    - A pass over lowered MIPS I in isa/mips_i (before `emitter.with_waits`), with read/write and liveness facts, and hazard waits put in after it.
- **Super NES** (partly): Works for compiled 65816 code by editing `isa/w65816/tidy.py`; nothing for translated code or `asm`. [Page](how/peephole.md).
    - A pass over translated and hand written `asm` code.
    - Only if passes should be added without editing glorp: a registry of passes that `tidied` runs.
- **NES** (no): There is no lowered 6502 code to optimize.
    - the 6502 compiler first, then a tidy pass for it
- **Game Boy** (no): There is no lowered SM83 code, and translated code gets no peephole pass.
    - an SM83 compiler, then a tidy pass for it (or a tidy pass over translated 65816 code)

### Annotate the same field in several images

- **Every platform** (partly): One map per release with the same names works, as do distinct names across images in one project; one project with two releases is refused on every build platform. [Page](how/annotations/multi-image.md).
    - Fix the bug: Project._take_hardware reads platform registers through entries.Reader.for_release, which refuses any entry without versions when there are two or more releases.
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
- Doc comments on variable map entries (variables, sites), in YAML.

## Optimization

- A switch for each pass, or levels such as `-O1`, or both.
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
- Raise methods: let the map say a function is a method and which `self` its callers pass.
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
