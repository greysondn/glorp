---
description: What the stack can and cannot be used for on the PlayStation.
---

# Work with the stack

MIPS has no stack instructions. The stack is memory that the register `sp` points into, growing downward.

## In portable code

You do not manage it. Locals, saved registers and the frame are glorp's work. `stack_push` and `stack_pull` are refused:

```text
glorp: error: keep.yaml, patches 1 (keep s0): MIPS I has no stack to push on or pull off: its stack is memory that a register points into, so it is reached as an array or a load and a store
```

There is no recursion either. [Why?](../../why/language-code.md#why-is-there-no-recursion)

## In asm

A function that is all `asm` uses `sp` as it likes. `keep.glorp` keeps `s0` while it uses it:

```glorp
def take_third():
    asm.addiu(reg.sp, reg.sp, -8)
    asm.sw(reg.s0, offset(0, reg.sp))
    asm.lui(reg.s0, 0x8002)
    asm.lw(reg.s0, offset(0x20, reg.s0))
    asm.sll(reg.zero, reg.zero, 0)
    asm.lw(reg.s0, offset(0, reg.sp))
    asm.jr(reg.ra)
    asm.addiu(reg.sp, reg.sp, 8)
```

`keep.yaml`, on [Lift a variable](lift-variable.md):

```yaml
include: [game.yaml]
bodies:
    -   file: keep.glorp
patches:
    -   name: keep s0
        what: main::take_third
        to: keep::take_third
```

```powershell
glorp apply keep.yaml -g GAME.EXE -o out
```

```text
applied: keep: keep s0 (usa), in free space graded certain
wrote out
```

Keep `sp` a multiple of 8, as the calling convention does. `asm` mixed among portable statements may not touch `sp`.
