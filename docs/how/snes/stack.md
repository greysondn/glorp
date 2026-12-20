---
description: Put values on the Super NES's stack and take them off from portable code.
---

# Work with the stack

`stack_push(type, value)` and `stack_pull(type)` use the processor's stack. The class `Stack`, from `snes.stack`, has the same as methods: `push_u8`, `push_u16`, `push_u32`, `pop_` and `drop_`.

You need glorp [installed](../install.md). Start from the [project of a new game](start-game.md#1-say-what-the-cartridge-is).

`program.glorp`:

```glorp
from snes.entry import SnesEntry
from snes.stack import Stack

score:UInt16 = 0
lives:UInt8 = 3
total:UInt16 = 0

def add_up():
    score = score + 1000

def keep_across_a_call():
    Stack.push_u16(score)
    score = 5
    add_up()
    total = score
    Stack.pop_u16(score)

def swap_bytes():
    low_one:UInt8 = 0x11
    high_one:UInt8 = 0x22
    stack_push(UInt8, low_one)
    stack_push(UInt8, high_one)
    low_one = stack_pull(UInt8)
    high_one = stack_pull(UInt8)
    lives = low_one

class Main(SnesEntry):
    @static
    def emulation_reset():
        start_variables()
        score = 1234
        keep_across_a_call()
        swap_bytes()

        label stop
        goto stop
```

```powershell
glorp apply project.yaml -o out
```

`keep_across_a_call` puts `score` back after using it for something else. In `swap_bytes`, what was pushed last is pulled first, so `lives` gets `0x22`.

## The one rule

A block pulls all that it pushes, and only that. This is refused:

```glorp
def leave_early(value:UInt8):
    stack_push(UInt8, value)
```

```text
glorp: error: program.leave_early: program.leave_early: A block pulls all that it pushes, and only that: a push and its pull are in one block
```

[Why?](../../why/language-data.md#why-must-a-block-pull-what-it-pushes)

A program with a `Main` has 512 bytes of stack, unless the `stack_size` setting says otherwise. Glorp does not check how deep your calls go.

In instructions, `asm.pha()`, `asm.pla()` and the rest are written as they are. See [The written form](../../reference/language/machine-level.md).
