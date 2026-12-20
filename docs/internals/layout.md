---
description: Addresses, placing code again and finding what reaches it.
---

# Decoding and layout

## The one address type

An address (`glorp.address.Address`) is three facts:

| Fact | Is | Examples |
|---|---|---|
| space | whose numbering the number is in | `psx`, `snes`, the name of a file |
| bank | what is switched or loaded in there, where the number does not say | an overlay's name, an image's name, `game:3` for a Game Boy ROM bank. Usually none |
| offset | the number as that space writes it | `0x80012340`, `0x808000` |

The offset is the number a disassembler shows. A bank already in the number, as on the SNES, stays in it. A main bus is named for its machine, and a file is a space of its own, so a position in a file is an address too. [Why not file offsets?](../why/addresses.md)

A range (`AddressRange`) has one space, one bank, a start and an exclusive end: one past the last address. A field or parameter named `end` always means that.

The middle of glorp passes addresses along without looking inside them. Each machine's `Platform` answers what depends on the machine:

- **Same place.** Addresses are equal when all three facts are. Whether two reach the same place depends on mirrors: `0x80012340`, `0xA0012340` and `0x00012340` are one place on the PlayStation. Numbers read from data files are folded to one spelling, so that overlap is about the place. A number in code is never changed.
- **Files and memory.** A PlayStation executable's header gives its mapping, an overlay's declaration gives the overlay's, and a cartridge's header gives its layout. An address with no place in any file (`.bss`) says so.
- **Pasted numbers.** On the PlayStation a number below 2 MB in a data file is an emulator's RAM offset and becomes its `0x80...` address.

A data file says `bank` where overlays or images load, and is refused if it does not. See [addresses in a file](../reference/files/projects.md#addresses-in-a-file) and [images](../reference/files/projects.md#images).

## Decoding state

On some processors the bytes alone do not say what an instruction is. On the 65816 the `m`, `x` and emulation flags, the data bank and the direct page change how it reads or what it reaches. Glorp carries each of these forward through the control-flow graph as a known value or unknown (`glorp.flow`):

- an instruction that sets one (`sep`, `rep`, a long jump) updates it;
- a branch passes it to both ends;
- where two paths join, a fact they disagree on becomes unknown;
- a call is taken to come back with `m`, `x`, `db` and `dp` as they were.

A fact that decoding needs and does not have is reported and not guessed. The map's `entry_state` annotation says it. The answer holds for every path at once, which a single emulated run cannot claim.

## Segments, layout and the assembler

`glorp.layout` takes a pool of functions, each at a start address, and encodes all of it or none. Every address is known before encoding starts, so nothing is patched afterwards. Addresses the game owns come from the map, and two functions that overlap are refused.

Layout walks the statements in order, carrying the decoding state: each instruction is asked its length in that state and may change it. The state follows the branches as well as the order. On MIPS I every instruction is four bytes. Placing code is the caller's choice, and layout does not pack functions into free space by itself.

`goto` and the portable branches start in their short form. One that cannot reach is made long (on the 65816 `brl`, or the opposite branch over a `jmp`), and the pass repeats until none changes. A long one never goes back, so the loop ends. An `asm` branch written by hand is never changed: out of reach, it is an error that names `brl`.

On MIPS a branch reaches 128 KiB each way and a jump anywhere that shares the top four bits of the address. Out of range is an error, and so is a target that is not word aligned.

## Known code

Where instructions vary in length, any byte of a game could start one. `glorp.jumps.KnownCode` follows the code from every place it is known to be entered, all at once: the map's functions, `inner_entry` and `no_return` entries, every jump table target, and the entries the machine's header gives (reset and interrupt vectors, a PS-X EXE's initial program counter). It works on the bytes as they now are, and every write builds it again.

When a function is replaced, each byte that could jump into the middle of it is one of three:

| Finding | When | Result |
|---|---|---|
| a jump | an instruction starts there in code that was reached or written | refused |
| inside an instruction | reached before any call, in a function that could all be followed | ignored |
| possible | anything else | refused, unless the patch says `accept_possible_jumps: true` |

Code after a return is not followed, as it may be data. Code after a call proves nothing, as the callee may take those bytes for a table. A function that runs off its end, jumps indirectly with no table, or cannot be decoded is unsure, and nothing in it counts as "inside".

## The coverage gate

A map can require that every access to a range of memory is accounted for (`glorp.coverage`, 65816 only):

- `watched` names a range;
- `accounted` marks an instruction whose access is handled, and a `site` change accounts for its own;
- `inline_data` says what is not code.

Known code is decoded in the state the graph reached it in. The rest is swept straight through, which also finds data that looks like code. A direct access or block move in a watched range with no account refuses the build, and so does an account with no access. Indirect accesses, and ones whose bank or direct page is not known, cannot be judged from bytes: they are counted in the message and do not cause a refusal.

## Jumps whose target is not in the instruction

A return by the processor's convention is not one of these. For the rest, glorp asks the map and does not guess:

| Operation | An indirect jump |
|---|---|
| reading and printing | is left as it is |
| rebuilding at the same address | is fine, as every target is where it was |
| moving a function | refuses the move. A call through a register is let through, as it comes back |
| replacing a body in place | refuses the edit unless each target of a `jump_table` the function owns holds the same instruction at the same place. With no table, the code has to be unchanged |

A function wholly in a made image may jump as it likes, as no code of the game's can land in it. Self-modifying code, argument bytes after a call and computed jumps that are not table lookups all need [annotations](../reference/files/annotations.md). What any other pointer enters is not seen unless the map says.

## Moving code on the 65816

Moving keeps every instruction's opcode and length (`glorp.isa.w65816.relocate`). Operands that name a place that moved are rewritten, and so are the game's callers and jump tables. A target the new place cannot reach is refused. A number that may be an address is refused unless the patch says `accept_possible_pointers: true`. See [Patches](../reference/files/patches.md).

## Where machine code lives

The tree and the passes import no machine. A machine's package imports the middle, never the reverse: the processors are under `glorp.isa`, the machines under `glorp.snes`, `glorp.psx`, `glorp.gbc` and `glorp.nes`, and what machines share is under `glorp.machine`.
