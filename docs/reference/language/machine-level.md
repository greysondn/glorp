---
description: How the tree is written, machine level and all.
---

# The written form

A machine statement is exactly one instruction, label or run of data for one processor.

The text does not say which processor `asm` is, or what namespace a file is in. The function's entry in the map does. A missing `isa` there means the machine's main processor.

## Instructions

```mermaid
railroad-ebnf
title "Instruction"

instruction = "asm" "." name "(" [ operand ( "," operand )* [ "," ] ] ")" ;
```

The name is the mnemonic. One that is a Python keyword takes a trailing underscore: `asm.and_(...)`.

On MIPS I:

```glorp
def count_up():
    asm.lui(reg.t0, carried_high(game.counter))
    asm.lw(reg.t1, offset(low(game.counter), reg.t0))
    asm.sll(reg.zero, reg.zero, 0)
    asm.addiu(reg.t1, reg.t1, 1)
    asm.jr(reg.ra)
    asm.sw(reg.t1, offset(low(game.counter), reg.t0))
```

The `sll` fills the load delay, and the last `sw` is in the delay slot of the `jr`. Both are written where they run. Nothing is reordered, and decoding prints no pseudo-instructions.

## Operands

```mermaid
railroad-ebnf
title "Operand"

operand = term ( operator term )* ;
term = [ "~" | "-" ] ( "(" operand ")" | value ) ;
value = number | "reg" "." name
      | name "(" [ operand ( "," operand )* [ "," ] ] ")"
      | dotted_name ( "[" operand "]" ( "." name )* )* ;
operator = "+" | "-" | "*" | "/" | "%" | "|" | "^" | "&" | "<<" | ">>" ;
```

Arithmetic in an operand is worked out [when building](constants-modules.md#constant-arithmetic). Registers are written `reg.sp`, as `$sp` is not Python. A name of another namespace is `main.do_stuff`; data files write `main::do_stuff`.

A word with brackets after it is one of three things:

- a **part** of a name: `low`, `high`, `carried_high` or `bank`, as in `low(game.table + 4)`. A part goes around the whole sum.
- a **mirror**, the same place seen through another bank: `long(mirror(mailbox.pointer, 0x00))`. A processor with no banks refuses it.
- a **kind**, which says the addressing mode. A width in bits goes on the end, as in `imm16`.

### The 65816's kinds

| Kind | Is |
| --- | --- |
| `imm8`, `imm16` | an immediate, always with its width |
| `reg.a` | the accumulator, as in `asm.asl(reg.a)` |
| `direct`, `direct_x`, `direct_y` | in the direct page |
| `absolute`, `absolute_x`, `absolute_y` | in the data bank, or the program bank for `jmp` and `jsr` |
| `long`, `long_x` | a whole address |
| `indirect`, `indexed_indirect`, `indirect_long` | what a jump reads its target from |
| `direct_indirect`, `direct_indirect_y`, `direct_indexed_indirect` | through a pointer in the direct page |
| `direct_indirect_long`, `direct_indirect_long_y` | through a three-byte pointer |
| `stack`, `stack_indirect_y` | from the stack pointer |
| `relative` | a branch, `brl` and `per` |
| `block` | a block move's bank from, then to |

The mode is always written, and a written width is checked, never picked. [Why?](../../why/language-code.md#why-is-the-addressing-mode-always-written)

- A width must match the `m` and `x` flags as they reach it. Where they are not known, it is an error.
- A name under `absolute` needs a known data bank (`db`) that reaches it, and one under `direct` a known direct page (`dp`). `low(name)` says that you know.
- `asm.assume(m(1), x(0))` is no bytes. It states the flags from that point, like an `entry_state` in the map, and code that nothing above reaches knows what it says.

Fields a processor ignores are kept, and printed when not zero as extra operands named for the field, as `rs(3)`. [Why?](../../why/language-code.md#why-are-ignored-instruction-fields-printed)

## Register operations

The processor's add, subtract, and, or, exclusive or and shift may be written as a sum.

```mermaid
railroad-ebnf
title "Register operation"

register_operation = "reg" "." name "=" "reg" "." name
                     ( "+" | "-" | "&" | "|" | "^" | "<<" | ">>" ) operand ;
```

```glorp
def bump():
    reg.a = reg.a + 5
```

An add is built with the carry cleared first, and a subtract with it set.

## Labels, goto and branches

```glorp
def wait_for_pad():
    asm.sep(imm8(0x20))
    label wait
    asm.lda(absolute(hardware.hvbjoy))
    asm.and_(imm8(0x01))
    asm.bne(relative(wait))
    asm.rts()
```

A label is a bare name, and may be used before or after its `label` line. A label with the name of a global, an import, a parameter or a local hides it, with a warning. A string is not a label: write the name with no quotes. An inlined function may use a label of the function it is laid into, if nothing global has that name.

`goto`, `if` and `while` at this level are on [Branches and loops](statements.md#machine-branches).

## Data

```mermaid
railroad-ebnf
title "Data"

data = "data" "(" text "," number "," [ operand ( "," operand )* [ "," ] ] ")" ;
```

The text names the format, and the number is the length in bytes of the whole run.

```glorp
def blobs():
    data("uint", 4, game.table + 8)
    data("ascii", 7, "SNESAI", 0)
    data("bytes", 0x10, source(0x100, 0x110))
```

- In `ascii`, each string is its characters' bytes and each number one byte. A terminator is written, never added.
- `source(start, end)` is a range of the reader's own copy of the game, end excluded. Game data prints this way, never as its bytes. [Why?](../../why/legal-line.md)
- A part of an address may be data: on the 65816, `data("uint", 2, low(reset))` is the address within its bank.
- Whether the values fit the format and length is checked when encoding.

Data a person writes is usually an [array](arrays.md): `@constant()`, then the array, puts its bytes in the body, and its name is a label.

```glorp
def table_here():
    @constant()
    STEPS:UInt16[2] = [1, 2]
```

## Printing

What decoding prints reads back as the same tree, given the same entry in the map.

- Numbers print as written. One that never was written prints in decimal below ten either side of zero, and in hexadecimal otherwise.
- A decoded function has one comment over it saying where it came from.
- Its labels are named for where they were found, as `at_80100014`, so they can be found in a disassembler.
