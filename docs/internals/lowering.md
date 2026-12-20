---
description: How portable code becomes MIPS I and 65816 instructions.
---

# Lowering

Lowering takes a checked portable body and makes a new machine-level tree, for layout to place and encode. It prints, with each statement's source as a comment, and parses back to the same bytes. MIPS I and the 65816 have compilers. No other processor does.

## Before either compiler

`glorp.portable.folding` works out what is already known. A number given to a local is put where the local is read, an `if` that is then settled is only the block that runs, and a local nothing reads is not given its number. It follows only locals: not memory, not what a call gives back, and not what a loop changes.

## MIPS I

- The convention is o32: four arguments in `a0` to `a3` and the rest on the stack, the result in `v0`, and `s0` to `s7`, `gp`, `sp`, `fp` and `ra` left as they were found.
- A caller extends narrow values, and neither side trusts that the other did.
- A local has one home for the whole body, a register while there are any and then the stack. There is no liveness, so lowered code is longer and slower than a person's.
- Delay slots get a no-op, and so does a load whose result would be read too soon.
- `asm` may be mixed with portable statements if it runs straight on and leaves `sp` and `ra` alone. A call in `asm` has its delay slot written straight after it.

## 65816

- **The convention has to be said,** for the body and for everything it calls: `jsr` where it returns by `rts`, `jsl` where by `rtl`, and `rti` for what a vector enters. There is no usual one.
- **Arguments are words in A, X and Y,** a 32 bit one as two with the low word first. More than three words is refused. A result is in A, its high word in X.
- **Everything else is as it was found:** A, X, Y, the flags, the data bank, the direct page and the stack pointer, whatever widths the code is entered in.
- **`@free_registers`** on a function lets it clobber A, X and Y. It takes its arguments straight from them, which saves about six bytes of pushes and pulls. It still keeps the flags, the data bank and the direct page. A function with arguments and a frame over ten bytes keeps the registers anyway.
- **A callee's widths have to be said** by an `entry_state` with `m` and `x`, unless it is lowered too. Where that says `db` or `dp`, lowering sets them for the call. A word is never passed through X or Y where `x` is 1.
- **Values live on the stack,** one or two words each, with no register allocation. A frame past the reach of stack-relative addressing (255 bytes) is an error. Nothing live is ever below the stack pointer.
- **Variables are reached by long address,** so no bank need be known. A computed address is reached by setting the data bank for that one access, so **an interrupt handler must not assume the data bank**.
- **32 bits are two accesses,** low first. An interrupt can fall between them.
- `address_of(name)` is a `UInt32`, as no portable type is three bytes.
- `stack_push(T, v)` and `stack_pull(T)` are `pha` and `pla`. A push is pulled in the block it is in.
- `asm` among portable statements is refused.

### What the 65816 compiler tidies

After lowering, `glorp.isa.w65816.tidy` reads a value from where it first was and not from a copy, drops what writes only what nothing reads, and joins needless width switches. It touches only registers, flags and the body's own frame, as other memory may be hardware.

Where two forms mean the same, `glorp.isa.w65816.forms` takes the one with the fewest bytes and then the fewest cycles. `x = x + y` on a byte or word variable, with `y` a number or a variable as wide, works directly in the width of `x`. A small step is `inc` or `dec`, so `x - 3` on a word is three `dec a`. A 32 bit value or a longer expression takes the general form.
