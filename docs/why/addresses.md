---
description: Logical addresses, one type for them and ranges of them.
---

# Addresses

## Ranges end one past the end

**Decided and built.** Every range, in code and in files, has an exclusive
end: one past the last address. Its length is `end - start`, two that meet
share a number, and one that reaches the top of a 16 bit space ends at
0x10000. Prose and notes may still say "0x2000 to 0x3FFF", as the hardware
manuals do. A field or parameter named `end` never means that.

## Addresses are logical, not file offsets

**Decided, and built** (`glorp.address` and the platforms). A cartridge is banked, so the number in
an instruction is a bus address and not a position in the file. A function's
identity is therefore its **logical address** (space, bank and offset, see
"The one address type"), never its
offset in one particular file. The offset is an accident of where the bytes
landed in this image.

- A small, separate **address space** object converts both ways: logical
  address to file offset (nothing when the address is RAM or a register), and
  file offset to logical address. One exists per cartridge layout (LoROM and
  HiROM first). It knows nothing about opcodes.
- The 65816 has long forms of jump and call that carry the bank, and short
  forms that use the current *program bank*. So the program bank is one of
  the facts carried by the decoding state above, and the data bank is the same
  for absolute data accesses. With them a direct jump or call is resolved by
  plain arithmetic.
- **Repointing is a rewrite of logical addresses.** Choose a new logical
  address for a function; the address space says where its bytes physically go;
  every direct reference to the old address is found and rewritten through
  encode. The same pair of conversions serves extracting a function, copying
  it and moving it, which is why they are one object and not three.
- RAM is another space of the same kind (work RAM and its mirrors).
  Knowing which RAM address a store hits is arithmetic. Knowing *what value*
  ends up there is not needed for repointing and is not attempted.
- On the Game Boy the current ROM bank is runtime state, set by a store to a
  register and not by an opcode. When that machine is done, finding those
  stores is the same job as the "store into ROM space" note in
  [Machines](../reference/machines/index.md#what-the-three-have-in-common).

**Repointing is the next thing to design.** Moving functions is under "Left
out on purpose" only because it was expensive and nothing needed it; it is
now the main intended feature of the recompile step, and the in-place rule for
`replace` stays as the first level only. Nothing about it is built: no
repoint architecture exists yet, and the earlier work spent its effort on the
instruction set. Design it from the logical-address model above.

### The one address type

**Decided (2026-12-15, the choice delegated). The type and its range are
built** (`glorp.address`), and on the PlayStation so are same place,
pasted numbers and file conversion (`glorp.psx.platform`, `glorp.image`).
**Not built:** which bank a bare number in code means. An address is three
facts and nothing else:

| Fact | Is | Examples |
|---|---|---|
| space | whose numbering the number is in | `psx`, `psx.vram`, `snes`, `GAME.EXE` |
| bank | what is switched or loaded in there, if the number does not say | an overlay's name, a Game Boy ROM bank. Usually none |
| offset | the number as that space writes it | `0x80012340`, `0x808000` |

- **The number is the one a person sees** in a disassembler. A bank that is
  already in the number (the SNES's) is not taken out of it. A machine's
  main bus is named for the machine, and a file is a space of its own, so a
  position in a file is an address too.
- **An overlay is a bank.** PS1 games load different code at one address,
  which is the same problem as a switched ROM bank and gets the same answer.
- **An image is a bank. Built (M5c, 2026-12-16; the design delegated, for
  `snesai`).** Two cartridges in one project (a source and a target) have
  the same bus addresses and different bytes, so each image a project names
  in `meta.images` is a bank, and its name is in every address in it. The
  layout is the image's: the machine is told it when the image is loaded,
  and its place rule asks for the bank, so `0x008000` is `0x808000` in a
  LoROM image and `0xC08000` in a HiROM one. A jump's target keeps the bank
  of the instruction, so code in an image stays in it. An address where an
  image loads has to name it, as an overlay's does. What code in an image
  reaches is in the image where the image loads it, and in no bank
  elsewhere (RAM). **Not built:** code that runs from a HiROM bank's mirror
  below 0xC0 is taken to run in the bank's 0xC0 spelling, so a `jsr` from
  there to the bank's lower half is read as ROM, where the processor would
  reach the system area. A made image is bytes of one fill, with no header,
  so it says its layout. **Built (M5c): HiROM**, in `loaded` and the place
  rule. ExHiROM and anything past 4 MB are still refused.
- **Equal and same place are two questions.** Addresses are equal when all
  three facts are. Whether two reach the same place is asked of the
  machine's address space object, which knows the mirrors: `0x80012340`,
  `0xA0012340` and `0x00012340` are one place on the PS1. Map lookup,
  overlap and "is this free" ask about the place. Encoding and printing keep
  the number as written, because the segment means something (cached or
  not, and whether a jump reaches).
- **A bare number in a file is accepted as pasted.** It is on the main bus
  unless its entry says otherwise. On the PS1 one below 2 MB is taken to be
  an emulator's RAM offset and becomes its usual `0x80...` address. This is
  for numbers in files only. A number in code is never changed.
- **Files and memory convert through what is loaded.** The executable's
  header gives its mapping and an overlay's declaration gives that
  overlay's. An address with no place in any file (`.bss`) says so.
- **A bare number in code is bound from where it is used.** Inside an
  overlay's own range it is that overlay. Outside every declared overlay it
  is what is always loaded. Anything else is left unbound and reported,
  even if only one overlay is known there, as others may not be known yet.
  It still encodes to the same number. Only moving it needs the answer.
- **Operands hold whole addresses.** A branch or jump is written with its
  target (a label, a name, or the full number), never with the offset or
  the 26 bits in the word.
- **A range** has one space and one bank, a start and an exclusive end, and
  does not cross a segment.

The middle passes addresses along without looking inside them. Each
processor's and machine's package supplies the questions above.
