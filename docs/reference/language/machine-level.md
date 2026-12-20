---
description: How the tree is written, machine level and all.
---

# The written form

Machine level, on MIPS I:

```python
def count_up():
    asm.lui(reg.t0, carried_high(game.counter))
    asm.lw(reg.t1, offset(low(game.counter), reg.t0))
    asm.sll(reg.zero, reg.zero, 0)
    asm.addiu(reg.t1, reg.t1, 1)
    asm.jr(reg.ra)
    asm.sw(reg.t1, offset(low(game.counter), reg.t0))
```

The `sll` is the load delay, and the last `sw` is in the delay slot of the
`jr`. Both are written where they execute, because nothing reorders for the
author and decoding never prints a pseudo-instruction.

On the 65816:

```python
def wait_for_pad():
    asm.sep(imm8(0x20))
    label wait
    asm.lda(absolute(hardware.hvbjoy))
    asm.and_(imm8(0x01))
    asm.bne(relative(wait))
    asm.rts()
```

**Built:** every one of the 65816's operands is a kind that names its mode:

| Kind | Is |
|---|---|
| `imm8`, `imm16` | an immediate, always with its width |
| `reg.a` | the accumulator, as in `asm.asl(reg.a)` |
| `direct`, `direct_x`, `direct_y` | in the direct page |
| `absolute`, `absolute_x`, `absolute_y` | in the data bank, or the program's for `jmp` and `jsr` |
| `long`, `long_x` | a whole address |
| `indirect`, `indexed_indirect`, `indirect_long` | what a jump reads its target from |
| `direct_indirect`, `direct_indirect_y`, `direct_indexed_indirect` | through a pointer in the direct page |
| `direct_indirect_long`, `direct_indirect_long_y` | through a three-byte one |
| `stack`, `stack_indirect_y` | from the stack pointer |
| `relative` | a branch, `brl` and `per` too |
| `block` | a block move's bank from, then to |

A written width is checked against `m` and `x` as they reach it and is never
picked. Where they are not known it is an error. A name under `absolute`
needs a known `db` that reaches it, and one under `direct` a known `dp`:
`low(name)` is how to say that you know. `asm.assume(m(1), x(0))` is no
bytes: it is how an `entry_state` inside a function looks in the text. One
that nothing above it reaches says where the code is entered, so what it
leads to, branches included, knows its facts. (Built.)

- **What the text does not say, the parser is given.** `asm` means the
  function's isa and a file's functions have a namespace. Both come from the
  function's entry in the data (where a missing isa means the machine's main
  processor), so parsing takes them as inputs. Printing and parsing round
  trip given the same entry.
- **Registers** are written `reg.sp`, as `$sp` is not Python.
- **Fields the processor ignores** are kept, and printed when they are not
  zero, as operands on the end named for the field: `rs(3)`. Otherwise
  decoding would lose bits.
- **Keywords.** `and`, `or` and `break` are mnemonics, and `asm.and(...)` is
  not Python. A mnemonic that is a keyword takes a trailing underscore.
- **Namespaces.** `main::do_stuff` is not Python either. Data keeps `::` and
  source writes `main.do_stuff`.
- **A decoded function** has its origin as one comment over it, and not one
  for each line. Its labels are named for where they were found
  (`at_80100014`), which is where a line can be found in a disassembler.
- **Labels** are statements, so unstructured flow can be written before
  blocks and loops are recovered. Recovery is never needed to rebuild.
- **The mode is always written.** Direct page and absolute can name the same
  byte and differ in length and timing, so it is never inferred from a value.
- **Widths** are in bits, on the end of the kind: `imm16(0x20)` is the kind
  `imm`, 16 bits. So a kind never ends in a digit.
- **An addend** is one number after the name: `game.table + 4`,
  `wait - 2`. Part words go round that and nothing else:
  `low(game.table + 4)`. They are never operand kinds.
- **A mirror** is the same place seen through another bank:
  `long(mirror(mailbox.pointer, 0x00))` writes `$7E1E30` as `$001E30`, as
  asar's `sta.l $001E30` does. It is of one name and its addend, a part
  goes round it, and the machine refuses a bank that does not show that
  place. A processor with no banks refuses it. (Decided 2026-12-16; the
  author left the spelling to the implementer. Built for the 65816.)
- **A label** is declared by the keyword `label` and a bare name, `label wait`,
  and is an identifier in its function: a bare name used anywhere in the
  function, before or after its `label`, is that label. (Decided
  2026-12-18.) A label that has the name of a global, an import, a
  parameter or a local hides it, which is a language warning. A string is
  only text, so one where a value is wanted is an error that says to
  write the name. An inlined function may use a label of the function it
  is inlined into, by its bare name, as long as nothing global is named
  the same.
- **`goto`** is a keyword and a statement, `goto wait`: an unconditional jump
  to a label of its own function, and to nothing else. (Decided and built
  2026-12-18.) Layout turns it into the processor's jump: the short relative
  one where the label is within reach, else the one that reaches anywhere in
  the function. Each goto starts short, one that cannot reach is made long,
  and the rest are looked at again, as that moved things; a long one never
  goes back. The 65816 gives `bra` or `brl`, the SPC700 `bra` or `jmp`, the
  SM83 `jr` or `jp`, the 6502 `jmp` (it has no relative jump) and MIPS I `j`,
  whose delay slot is the statement after it. The 6502 and SM83 are only read,
  so for them it is lifted but cannot be laid out.
- **Label and goto among portable statements** (built 2026-12-18). Both
  lower to each compiler's own jump, which reaches anywhere and is the same
  wherever the body is (`brl` on the 65816, a `beq` of zero with its slot
  filled on MIPS I), and a label the body names itself is kept from the
  names the lowering makes (`else_1`). A label is at the top of the body, not
  inside an `if` or `while`, because what is surely assigned on a jump into
  a block is not worked out: that is refused with a message saying so. A goto
  may be anywhere, so it can leave a block or a loop. What is surely
  assigned at a label is what is sure on every way in: falling into it and
  each goto to it. A goto back changes that, so the checker goes round until
  nothing changes. Data among portable statements is still refused.
- **Lifting a jump.** A step on a decoded function (`decoder.lift_jumps`, which
  the `decode` command runs), not part of decoding, as what translates a
  function wants its instructions as they are. It writes a `goto` in place of
  an instruction only where layout would give back exactly that instruction: so `bra` that
  reaches, and `brl` that must be long, are gotos; a `jmp` the 65816 could
  have done with `bra`, a `brl` that did not need to be long, and any
  conditional branch stay as they are. A function whose long jumps are long
  only because other long jumps push them out can build shorter than its
  original; that is the one case where a lifted function does not rebuild
  the same bytes.
- **A statement** that is not an instruction, `label`, `goto` or `data` is a
  call.
  A body with nothing in it is a lone `pass`.
- **Data** is `data("uint", 4, game.table + 8)` for what a lifted function
  prints (a person writes an array: see below) and
  `data("bytes", 0x10, source(0x100, 0x110))` for a range of their copy,
  its end exclusive. The length is bytes in the whole run. Whether values
  fit that format and length is the encoder's check. A part of an address
  is data too, meaning what it means in the function's processor's
  operands, for a value that wide: on the 65816 `data("uint", 2,
  low(reset))` is the address in its bank, as asar's `dw reset&$FFFF`.
  (Built.)
- **Text data** is a format named by its encoding: `data("ascii", 7,
  "SNESAI", 0)`. Each string is its characters' bytes and each number one
  byte. A terminator is written, never added. `ascii` is the only encoding
  so far.
- **A declared array is data too.** `@constant()` and then `NAME:UInt16[2] =
  [1, 2]` in a body are its bytes there, and `NAME` is a label. At a module's
  top level it is placed in free space when built code names it. (Built
  2026-12-19; see [Roadmap](../../project/roadmap.md).)
- **A source range is in its function's own space and bank.** One that is
  not says where, after the numbers: `source(0x100, 0x110, "gb", "5")`.
  (Decided. The parser takes only the two numbers so far.)
- **Bytes from a game are never printed into anything shared.** A data node
  from a game prints as a source range.
- **Numbers** print as they were written. One that never was written prints
  in decimal below ten either side of zero, and otherwise in hex.
