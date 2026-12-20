---
description: Turning machine code back into text, and into portable statements.
---

# Raising

Raising is the road from a game's bytes back to readable source. It comes in steps, and each is useful without the next.

## Back to the Pythonic form

`glorp.decoder` turns a function in your copy into a tree. Every instruction is an `asm` call, with labels where the function jumps within itself and names where the map knows them. A named address is a lookup, which is right or absent. Nothing is guessed, so the result rebuilds and can be edited. It records the game's own code, so it stays on your machine.

Two instructions that build one address between them (`lui` and then `addiu`) stay two instructions.

Jumps and compares are then written as `goto` and `if`, and a loop of the shape layout makes of one is written as a loop:

```python
def f():
    label top
    reg.a = reg.a + 5
    if (reg.a >= imm8(5)):
        goto top
```

## Machine operations as sums

At the machine level, the processor's add, subtract and logic read as operators on its registers, such as `reg.a = reg.a + 5`, wherever layout would give back exactly the same instructions.

| Operator | 65816, 6502 | Game Boy | SPC700 |
|---|---|---|---|
| `+` | `clc`, `adc` | `add` | `clrc`, `adc` |
| `-` | `sec`, `sbc` | `sub` | `setc`, `sbc` |
| `&`, `\|`, `^` | `and`, `ora`, `eor` | `and`, `or`, `xor` | `and`, `or`, `eor` |
| `<<`, `>>` by one | `asl`, `lsr` | `sla`, `srl` | `asl`, `lsr` |

On MIPS I it is `reg.t0 = reg.t1 + reg.t2` or `reg.t0 = reg.t1 + 5`, with shifts of 0 to 31. A subtracted number is an `addiu` of its negative, and a number has to fit the instruction. Writes to `zero` and `sra` are not raised.

The 6502 and Game Boy are read only. An `adc` with no `clc` directly before it stays an `asm.adc`, as it takes whatever carry arrives. An immediate's width comes from the processor's state, so the text holds the number alone.

## Portable statements

`glorp decode --portable` writes a whole function as portable statements: `lda x`, `clc`, `adc #1`, `sta x` becomes `x = x + 1`. It is all of a function or none, because a portable body takes no `asm`. [Why?](../why/one-tree.md#why-is-a-function-raised-whole-or-not-at-all) The result means the same and does not rebuild the same bytes, as the compiler writes its own smallest form. See [the command](../reference/command.md).

### The accumulator machines

This is the 65816, 6502, Game Boy and SPC700. The 65816 is raised and lowered. The other three are read only. What is recognized is said once (`glorp.raising`), and each processor says what its instructions are:

- a load, any run of steps and a store, worked from the left as the accumulator did: `lda a`, `clc`, `adc b`, `sec`, `sbc c`, `and #m`, `asl`, `sta x` is `x = a + b - c & m << 1`, with parentheses where precedence differs from that order;
- `inc` and `dec` of memory or of the accumulator, and copies of a variable or number;
- `if`, `else`, `while` and `do while` made from a load, a compare, a branch and labels, where each label is used as its structure says and the structures nest;
- several tests in one condition: a jump over the block is an `and`, and a jump to the start of the block is an `or`.

Each variable has to be as wide as the accumulator is there, and `rts` or `rtl` has to be last. A variable the map declares as an instance of a struct has its fields named, such as `player.hp`.

**Arrays.** An access to a constant element of a map's one-dimensional array is written with its index, so `lda long(table+2)`, `sta x` is `x = table[2]`. The map says where the elements are.

**Multiply and divide, 65816 only.** The processor has neither, so hand-written code loops. The shift-and-add and shift-and-subtract loops of the textbooks, over named variables with the count in X and one turn for each bit, become `*`, `/` and `%` (`glorp.isa.w65816.loops`). The operands the loop shifts away are then written as 0. Division needs variables the map declares `format: uint`.

A function stays as instructions if it has any of these, among others:

- a jump out of the middle of a structure, a signed branch, or a `sep` or `rep` inside a block;
- a group of a formula held on the stack;
- an array index that is not a constant;
- a direct page operand on the SPC700, as what it reaches depends on a flag;
- a method: a function written for one fixed instance takes no `self`.

### MIPS I

MIPS I builds an address in a register, so glorp follows what each register holds: a number, a variable, or one operation of those, until it is stored. `lui`, `ori`, `lw`, `addiu`, `sw` is `x = x + 1`.

Only straight-line functions are raised: no branch or label. They end in `jr ra` and a no-op. Loads that extend the sign are left as instructions, and so is a load whose result the next instruction reads.
