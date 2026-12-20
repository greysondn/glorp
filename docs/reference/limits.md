---
description: What is wrong, or refused, today.
---

# Limits and known bugs

A limit that glorp refuses by name costs you an error message. A bug costs you an evening, so those come first.

## Bugs

- `glorp identify` fails on a file over 64 KB, which is every Super NES ROM, and reports a smaller one as loading into sound RAM. It does not try the Game Boy or the NES.
- A project that lists two releases is refused on the PlayStation and the Super NES, even with `--release`.
- `glorp list` refuses a project with a NES or Game Boy image.
- Portable code that names a variable of a Game Boy image builds, and reads and writes the Super NES address with the same number. A Game Boy variable written without `bank` is taken as a Super NES address.
- A portable replacement in a translated NES program is built for native mode unless an `entry_state` says otherwise, with no warning.
- `glorp decode` drops a function's description and doc comment.
- On the PlayStation, a helper function can be put in the free space a replacement needs, and the patch is then refused as already written.
- A constant expression such as `UInt8((SIZE + 2) & 0xFF)` is refused when the part inside does not fit.
- A site's `to` cannot name a body.
- `do while` with a register comparison, such as `do while (reg.a < imm8(5)):`, drops the comparison and loops while `1`.
- `+` on two `Bool` or `Char` values builds, though they are not numbers.
- A static constant cannot be read through an instance (`lead.TOP`).
- `snes.ram` is wrong: the bytes of a segment are one shared byte, `SnesSystemRam()` raises `IndexError` and the mirrors are misplaced. Nothing else uses it. Do not build on it.
- A patched cartridge keeps the checksum it had, which is then wrong.
- A portable store to an address worked out at run time is not checked against guards, so it can write over code.
- A skipped patch can leave a caller giving the original function the new body's arguments. `args` in the map avoids it.
- On MIPS I, an address held as numbers (`lui` and `ori` or `addiu`, or a pointer in data) into the middle of a replaced function is not noticed.
- On HiROM, code run from a bank's mirror below `0xC0` is taken to run in the `0xC0` spelling, so a `jsr` to the lower half reads ROM where the processor reaches the system area.
- The decoder reads straight on past returns, so data there decodes as code. It rebuilds the same, but is not safe to edit.

- Adding a called function to the map without an `entry_state` loses the register widths its callers gave, and `glorp decode` then fails.

## Accepted and not used

- `action: copy` without `to` does nothing.
- `equivalent_to` is not read, even when it names nothing.
- The `workspaces`, `machine_specific`, `register` and `timing` annotations.

## Assumed

- Calls keep the register widths, the data bank and the direct page. A wrong map, or a callee that breaks this, misleads both the decoder and the jump check.
- An interrupt handler must not assume the data bank, and can land between the halves of a 32 bit access.
- The PlayStation's geometry engine (GTE) has a cautious timing rule that reports some code that is presumed right.

## Refused

- `decode --portable` on a function that relies on its caller's register widths.
- `address_of` of a constant array.
- A cartridge header for a made Super NES image: the vectors are written, the header is not.
- ExHiROM, and LoROM past 4 MB.
- Jump tables of 2 byte entries, as `jmp (table,x)` uses.
- Lowering for code entered in emulation mode.
- Machine code among portable statements, on the 65816.
- More than three words of arguments.
- Moving on MIPS I, and moving what jumps through a register.
- A body that calls what it replaces.
- Recursion, which is only seen through one project's portable calls.
- Another byte order, and unaligned variables.
- Conditions and guards that look at memory, which need a running game.

## The Game Boy, read

- `glorp decode` cannot read an image that is only a source, which a Game Boy or NES image is. Use `Analysis` from Python, as the tests do.
- Nothing finds functions. The map names each and its length.
- Code is not told from data except by annotations, and a call into a switched bank has no static target.

## The Game Boy, translated

- A program has to fit in one bank, and the upload of the sound driver cannot cross one.
- MBC2 and MBC1's mode 1 are not made.
- No timer counts and no serial byte is sent.
- Some sound registers and the Color's registers are not made. An access to one is a build error.
- A first or busy frame with the screen on does not fit in the vertical blank.
- With no sound driver, the sound interrupt stays on and sends nothing.

## NES on the Super NES

- No 8 by 16 sprites, reads of `PPUDATA`, writes to `OAMDATA` or DMC playback.
- A 32 KB program and the header's checksum are not handled.
- A map that names registers, not numbers, is not matched by the site rules.
