---
description: Todos, ideas and open questions.
---

# Ideas

What is not built, in no promised order. Things that are wrong today are under [Limits](reference/limits.md).

## Was a requested how do I

Jobs that were asked for as how-to pages and that glorp does only in part, with what each still needs.

### How do I lift a variable from an SNES ROM to the portable format?

Works today: partly. A variable you name in the map is written by name in decoded portable code; finding it is by hand, and it stays in the map. [The page](how/lift-variable.md) has the part that works.

- A way to find a variable from the ROM (no command; an emulator or disassembler is needed).
- A source declaration that keeps the game's address, so the variable can live in portable source instead of the map (`name:UInt8` always gets glorp's own address).
- Decode an absolute operand without a hand written `entry_state` `db` annotation (work out the data bank by following code).

### How do I lift a function from an SNES ROM to the portable format?

Works today: partly. `decode --portable` raises copies and arithmetic on named variables, if/loops, and the hand multiply/divide loops; anything else leaves the whole function as `asm`. [The page](how/lift-function.md) has the part that works.

- A command that lists functions and their lengths, and works out `convention` from `rts`/`rtl`.
- Raising of calls (`jsr`/`jsl`), with arguments and results.
- Raising of indexed reads and writes, and of X and Y in general.
- Raising of a function whose register widths come from its caller: `entry_state` `m` is used to decode it, but `raising.Vocabulary` learns the width only from `sep`/`rep` in the function (checked: such a function is left as `asm`).
- A way for a longer portable body to go into free space with a jump left behind (`replace` needs room in place; the small `add_life` went from 14 to 24 bytes).
- A way to check a portable build behaves as the original (only an emulator by hand today).
- A build that updates the header checksum (`glorp apply` leaves the old one; the old checksum is also listed under [Limits](reference/limits.md)).

### How do I lift an array from an SNES ROM to the portable format?

Works today: partly. An array named in the map is raised where code reads a fixed element; hand written portable code can index it by a variable. [The page](how/lift-array.md) has the part that works.

- Raising of indexed access (`lda table,x`), including loops over an array.
- Writing a ROM table as a source array: `decode` handles functions only. It would need to read the bytes into a `@constant()` declaration (the file holds the game's data, so it stays on the user's machine).
- Moving a ROM table into source and repointing its readers.

### How do I lift a class with methods from an SNES ROM to the portable format?

Works today: partly. A hand written class typing a map variable makes `decode --portable` write `player.hp`; methods are hand written and reached through a replacing function. [The page](how/lift-class.md) has the part that works.

- Generating a class from the fields that code touches.
- Raising of `long_x`/direct page indexed access to an array of instances (the usual layout for actors).
- A patch `to:` a method (`types::Player.heal` is "no file of bodies has"), or a map function that is a method, with `self` as its argument.
- `decode` writing a function of an instance as a method.

### How do I make use of the platform provided data (registers, bits, RAM ranges, vectors, Main) in portable glorp code?

Works today: registers, bits, RAM kinds and `Main` on the Super NES; registers, bits and RAM kinds on the PlayStation ([the page](how/platform-data.md)).

- Lowering portable code to the SPC700. Today: "The portable level is not lowered to the SPC700: write its instructions", so the `snes_apu` registers and `snes_apu.bits` are not for portable code.
- NES and Game Boy as build targets (`cli.PLATFORMS` has `psx`, `snes`, `snes_apu` only).
- A three byte integer type, or byte access to wide registers: `wmadd` is named but portable code refuses it ("the portable level has no integer of 3 bytes").
- Interrupt handlers as named things on the PlayStation: it has no `Main` and no vectors.
- A cartridge header for a made Super NES image (title, map mode, sizes, checksum). Vectors are written, the header is not.

### How do I add a picture to my portable code?

Works today: a still picture in a Super NES program of its own, with a user script over `glorp.machine.tiles` and `glorp.machine.color` and loops over constant tables ([the page](how/picture.md)). Checked on the tests' processor trace with a model of the video ports, not on an emulator or hardware.

- An image converter in glorp (read an image file, cut tiles, remove repeats, build the map and palette, say what does not fit). There is no image file reading anywhere in `src/glorp/`.
- A way to bring an image file into a project from the map or source, so no generator script is needed.
- DMA from portable code: `address_of` of a constant array is refused (`address_of(TILES)`: "is an array, so it is no number"; `address_of(TILES[0])`: "takes a name and nothing else"), so a transfer cannot be pointed at a table.
- A header for a made image (see above). The page gives a script using `glorp.snes.header.write_checksum`; glorp then refuses that output folder, as the file has changed.
- A library for the screen setup (forced blank, video RAM and palette loads, register defaults), and something for drawing over a running game.
- PlayStation: an image encoder and display setup over `gp0`/`gp1`. Game Boy and NES: build targets at all.

### How do I automate identification of functions in a binary file?

Works today: a user script over `glorp.jumps.KnownCode` (65816: direct `jsr`/`jsl` from vectors, map functions and jump tables) or `direct_targets` (MIPS I: every `jal`) ([the page](how/find-functions.md)).

- A command, such as `glorp find`, that writes map entries. `KnownCode` and `direct_targets` are not documented as public for this.
- Function extents. Following says which instructions are known, not which function each is in; the script's lengths are guesses (next function found).
- Keeping widths: a function added to the map is followed from unknown widths, which joined with its callers' loses `m`/`x`, so each needs an `entry_state` (the script writes them). Without it, `decode` fails.
- Jump tables of two byte entries (refused; three bytes only), and finding tables without being told.
- Calls through registers or pointers (`jsr (abs,x)`, `jalr`), tail jumps, and code reached only by `jmp`/`jml`.
- A way to tell data that reads as `jal` from code on MIPS I.
- NES, Game Boy and SPC700: not tried. The first two are only reachable as a source image of another machine (`Project.source_code`), and the SPC700 has no header to start from.

### How do I add new compiler peephole optimizations?

Today: works for the 65816, by editing `src/glorp/isa/w65816/tidy.py`; nothing for MIPS I, translated code or `asm`. [The page](how/peephole.md) has the part that works.

- A MIPS I peephole pass (none exists; needs its own register and flag liveness, and must respect delay and load slots).
- MIPS I `effects`, which currently raises `NotImplementedError`, for that liveness.
- Only if passes should be added without editing glorp: a list or registry of passes that `tidied` runs.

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
